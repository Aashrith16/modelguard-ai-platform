"""Journaled MLflow alias changes and model-specific monitoring references."""

import json
from uuid import uuid4

from modelguard.adaptive_store import operation_lock
from modelguard.monitor_store import encode, now
from modelguard.registry import ALIAS, load_version


class Lifecycle:
    def __init__(self, db, client, name, lock):
        self.db, self.client, self.name, self.lock = db, client, name, lock

    def alias(self):
        return str(self.client.get_model_version_by_alias(self.name, ALIAS).version)

    def load(self, version):
        entity = self.client.get_model_version(self.name, str(version))
        metadata = json.loads(entity.tags["modelguard.metadata"])
        return load_version(self.name, entity.version, metadata)

    def state(self):
        row = self.db.execute(
            "SELECT version,reference FROM adaptive_state WHERE registry=?", (self.name,)
        ).fetchone()
        if row is None:
            raise ValueError("Lifecycle state is not initialized")
        return dict(row)

    def bootstrap(self, model, profile):
        with operation_lock(self.lock):
            self._recover()
            row = self.db.execute(
                "SELECT 1 FROM adaptive_state WHERE registry=?", (self.name,)
            ).fetchone()
            if row is None:
                if self.alias() != str(model.version):
                    raise ValueError("Initial alias differs from the bootstrap champion")
                with self.db:
                    self.db.execute(
                        "INSERT OR IGNORE INTO profiles VALUES (?,?)",
                        (profile["id"], encode(profile)),
                    )
                    self.db.execute(
                        "INSERT INTO adaptive_state VALUES (?,?,?)",
                        (self.name, str(model.version), profile["id"]),
                    )
                    self.db.execute(
                        "INSERT INTO approved_versions VALUES (?,?,?)",
                        (self.name, str(model.version), profile["id"]),
                    )
            elif self.alias() != self.state()["version"]:
                raise RuntimeError("Registry alias differs from journaled serving state")

    def active(self):
        state = self.state()
        if self.alias() != state["version"]:
            raise RuntimeError("Registry alias and serving state require reconciliation")
        profile = self.db.execute(
            "SELECT payload FROM profiles WHERE id=?", (state["reference"],)
        ).fetchone()
        return self.load(state["version"]), json.loads(profile["payload"])

    def _finish(self, op):
        self.client.set_model_version_tag(self.name, op["target"], "lifecycle", "CHAMPION")
        if op["target"] != op["previous"]:
            self.client.set_model_version_tag(self.name, op["previous"], "lifecycle", "ARCHIVED")
        with self.db:
            self.db.execute(
                "UPDATE adaptive_state SET version=?,reference=? WHERE registry=?",
                (op["target"], op["reference"], self.name),
            )
            self.db.execute(
                "INSERT OR IGNORE INTO approved_versions VALUES (?,?,?)",
                (self.name, op["target"], op["reference"]),
            )
            self.db.execute(
                "UPDATE lifecycle_operations SET status='APPLIED' WHERE id=?", (op["id"],)
            )

    def _fail(self, op, reason):
        with self.db:
            self.db.execute(
                "UPDATE lifecycle_operations SET status='FAILED',error=? WHERE id=?",
                (reason, op["id"]),
            )

    def _recover(self):
        op = self.db.execute(
            "SELECT * FROM lifecycle_operations WHERE registry=? AND status='PENDING'",
            (self.name,),
        ).fetchone()
        if op is None:
            return
        observed = self.alias()
        if observed == op["target"]:
            try:
                self.load(op["target"])
            except Exception:
                self.load(op["previous"])
                self.client.set_registered_model_alias(self.name, ALIAS, op["previous"])
                self._fail(op, "Restored prior alias because candidate could not be loaded")
            else:
                self._finish(op)
        elif observed == op["previous"]:
            self._fail(op, "Interrupted before alias change")
        else:
            raise RuntimeError("Unrecognized alias during recovery; operation left pending")

    def recover(self):
        with operation_lock(self.lock):
            self._recover()

    def transition(
        self, action, target, reason, verify, *, expected, profile=None, run=None, sequence=None
    ):
        target, expected = str(target), str(expected)
        if action not in {"PROMOTION", "ROLLBACK"} or not reason.strip():
            raise ValueError("Lifecycle transition requires a supported action and reason")
        with operation_lock(self.lock):
            self._recover()
            state = self.state()
            if self.alias() != expected or state["version"] != expected or target == expected:
                raise ValueError("Active model differs from the expected transition")
            if action == "ROLLBACK":
                row = self.db.execute(
                    "SELECT reference FROM approved_versions WHERE registry=? AND version=?",
                    (self.name, target),
                ).fetchone()
                if row is None:
                    raise ValueError("Rollback target was never approved")
                ref_id = row["reference"]
            else:
                entity = self.client.get_model_version(self.name, target)
                metadata = json.loads(entity.tags["modelguard.metadata"])
                if metadata.get("shadow_mode") == "required":
                    passed = self.db.execute(
                        """SELECT 1 FROM shadow_sessions WHERE run=? AND candidate=?
                        AND champion=? AND mode='required' AND status='SHADOW_PASSED'""",
                        (run, target, expected),
                    ).fetchone()
                    if passed is None:
                        raise ValueError("Candidate requires a passed prospective shadow session")
                if entity.tags.get("lifecycle") != "APPROVED" or profile is None:
                    raise ValueError("Promotion requires an approved candidate and reference")
                ref_id = profile["id"]
            if profile is not None:
                if str(profile["model"]["version"]) != target:
                    raise ValueError("Reference model version differs from target")
                with self.db:
                    self.db.execute(
                        "INSERT OR IGNORE INTO profiles VALUES (?,?)", (ref_id, encode(profile))
                    )
            op = {"id": uuid4().hex, "target": target, "previous": expected, "reference": ref_id}
            with self.db:
                self.db.execute(
                    "INSERT INTO lifecycle_operations VALUES (?,?,?,?,?,?,?,?,?,NULL,?,?)",
                    (
                        op["id"],
                        self.name,
                        action,
                        expected,
                        target,
                        ref_id,
                        "PENDING",
                        reason,
                        now(),
                        run,
                        sequence,
                    ),
                )
            try:
                model = self.load(target)
                verify(model)
                self.client.set_registered_model_alias(self.name, ALIAS, target)
                self._finish(op)
            except Exception as exc:
                # A failed request may have changed the alias before returning.
                observed = self.alias()
                if observed == target:
                    self.load(expected)
                    self.client.set_registered_model_alias(self.name, ALIAS, expected)
                    self.client.set_model_version_tag(self.name, expected, "lifecycle", "CHAMPION")
                    self.client.set_model_version_tag(
                        self.name,
                        target,
                        "lifecycle",
                        "APPROVED" if action == "PROMOTION" else "ARCHIVED",
                    )
                elif observed != expected:
                    raise RuntimeError("Unexpected alias; reconciliation is required") from exc
                self._fail(op, str(exc))
                raise
            return op
