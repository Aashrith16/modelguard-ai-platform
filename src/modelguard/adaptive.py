"""Local adaptive replay and model lifecycle commands."""

import argparse
import json
import sqlite3
import tomllib
from contextlib import ExitStack
from importlib.metadata import version as package_version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

import joblib
import mlflow
import mlflow.sklearn
import numpy as np

from modelguard.adaptive_store import initialize, operation_lock, save_decision, set_job
from modelguard.data import sha256
from modelguard.diagnostics import write_json
from modelguard.drift import numerical_reference
from modelguard.features import model_input, monitoring_data
from modelguard.lifecycle import Lifecycle
from modelguard.modeling import probabilities
from modelguard.monitor_store import database, encode, now, read_summary
from modelguard.monitoring import frozen_model, load_reference, run_simulation
from modelguard.registry import experiment, tracking
from modelguard.retraining import assess, train_candidate
from modelguard.shadow import (
    evaluate_shadow,
    initialize_shadow,
    lineage_boundary,
    shadow_batch,
    start_shadow,
)
from modelguard.training import git_revision


def new_reference(original, model, train, comparison, candidate_run):
    scores = probabilities(model.model, model_input(train, model.columns))
    result = {key: value for key, value in original.items() if key != "id"}
    result.update(
        model={
            **original["model"],
            "version": str(model.version),
            "run_id": candidate_run,
            "threshold": model.threshold,
        },
        prediction=numerical_reference(scores, original["reference"]["bins"]),
        positive_rate=float((scores >= model.threshold).mean()),
        validation_baseline=comparison["candidate"],
        original_reference=original["id"],
    )
    return {"id": sha256(encode(result).encode()), **result}


def verify_model(model, examples):
    scores = probabilities(model.model, model_input(examples, model.columns))
    if len(scores) == 0 or not 0 < model.threshold <= 1:
        raise ValueError("Candidate failed representative inference verification")
    return scores


def attempt(
    db,
    lifecycle,
    model,
    profile,
    original,
    train,
    track_root,
    config,
    run,
    sequence,
    *,
    manual=False,
):
    """Serialize local fitting and recover jobs whose process stopped before completion."""
    with ExitStack() as locks:
        try:
            locks.enter_context(operation_lock(lifecycle.lock.with_suffix(".training.db")))
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                raise
            save_decision(
                db,
                run,
                sequence,
                "manual" if manual else "automatic",
                "TRAINING_ALREADY_RUNNING",
                {},
            )
            return model, profile
        lifecycle.recover()
        incomplete = db.execute(
            "SELECT * FROM retraining_jobs WHERE status IN ('TRAINING','VALIDATING')"
        ).fetchall()
        for job in incomplete:
            promotion = db.execute(
                """SELECT id FROM lifecycle_operations
                WHERE run=? AND sequence=? AND action='PROMOTION' AND status='APPLIED'""",
                (job["run"], job["sequence"]),
            ).fetchone()
            recovered = json.loads(job["payload"])
            if promotion:
                recovered["operation"] = promotion["id"]
            else:
                recovered["error"] = "Interrupted before a completed promotion"
            set_job(db, job["id"], "CHAMPION" if promotion else "FAILED", recovered)
        if lifecycle.state()["version"] != str(model.version):
            model, profile = lifecycle.active()
        return _attempt(
            db,
            lifecycle,
            model,
            profile,
            original,
            train,
            track_root,
            config,
            run,
            sequence,
            manual=manual,
        )


def _attempt(
    db,
    lifecycle,
    model,
    profile,
    original,
    train,
    track_root,
    config,
    run,
    sequence,
    *,
    manual=False,
):
    mode = "manual" if manual else "automatic"
    started = perf_counter()
    with db:
        db.execute("BEGIN IMMEDIATE")
        selection = assess(db, run, sequence, config, manual=manual)
        if selection.decision == "ELIGIBLE":
            job = uuid4().hex
            evidence = {
                **selection.evidence,
                "seed": config["seed"],
                "run": run,
                "sequence": sequence,
                "fit_policy": "rolling",
                "feature_contract": list(model.columns),
                "champion_version": str(model.version),
            }
            db.execute(
                "INSERT INTO retraining_jobs VALUES (?,?,?,?,?,?)",
                (job, run, sequence, "TRAINING", encode(evidence), now()),
            )
        db.execute(
            "INSERT OR IGNORE INTO retraining_decisions VALUES (?,?,?,?,?,?)",
            (run, sequence, mode, selection.decision, encode(selection.evidence), now()),
        )
    if selection.decision != "ELIGIBLE":
        return model, profile

    payload = {**evidence, "algorithm": config["algorithm"]}
    try:
        payload["git_revision"] = git_revision()
        exp = experiment(lifecycle.client, track_root, config["experiment"])
        with mlflow.start_run(experiment_id=exp, run_name=job) as logged:
            payload["mlflow_run_id"] = logged.info.run_id
            mlflow.log_params(
                {
                    "job": job,
                    "sequence": sequence,
                    "simulation": run,
                    "algorithm": config["algorithm"],
                    "seed": config["seed"],
                    **config[config["algorithm"]],
                }
            )
            mlflow.set_tag("mlflow.source.git.commit", payload["git_revision"])
            mlflow.log_dict(evidence, "lineage.json")
            fitted, threshold, comparison, evaluation = train_candidate(
                model, selection.windows, config
            )
            payload.update(comparison=comparison, threshold=threshold)
            set_job(db, job, "VALIDATING", payload)
            with TemporaryDirectory() as temporary:
                file = Path(temporary) / "candidate.joblib"
                joblib.dump(fitted, file, compress=3)
                comparison["candidate_artifact_bytes"] = Path(file).stat().st_size
                baseline_file = Path(temporary) / "champion.joblib"
                joblib.dump(model.model, baseline_file, compress=3)
                comparison["champion_artifact_bytes"] = Path(baseline_file).stat().st_size
            metadata = {
                "algorithm": config["algorithm"],
                "features": list(model.columns),
                "threshold": threshold,
                "validation": comparison["candidate"],
                "lineage": {
                    name: {k: v for k, v in window.items() if k != "source_rows"}
                    for name, window in evidence["windows"].items()
                },
                "job": job,
                "simulation": run,
                "shadow_mode": config.get("shadow_mode", "required"),
            }
            info = mlflow.sklearn.log_model(
                fitted,
                name="pipeline",
                serialization_format="cloudpickle",
                code_paths=[str(Path(__file__).resolve().parent)],
                metadata={"features": list(model.columns), "threshold": threshold},
                pip_requirements=[
                    f"{package}=={package_version(package)}"
                    for package in (
                        "mlflow",
                        "cloudpickle",
                        "scikit-learn",
                        "numpy",
                        "scipy",
                        "pandas",
                        "xgboost",
                        "joblib",
                    )
                ],
            )
            version = mlflow.register_model(info.model_uri, lifecycle.name)
            payload["candidate_version"] = str(version.version)
            for key, value in {
                "lifecycle": "CANDIDATE",
                "modelguard.metadata": encode(metadata),
            }.items():
                lifecycle.client.set_model_version_tag(lifecycle.name, version.version, key, value)
            candidate = lifecycle.load(version.version)
            examples = evaluation.iloc[:16]
            np.testing.assert_allclose(
                verify_model(candidate, examples),
                probabilities(fitted, examples),
                rtol=1e-7,
                atol=1e-9,
            )
            comparison["gates"].update(
                load_and_inference=True,
                feature_contract=candidate.columns == model.columns,
                point_in_time_lineage=True,
            )
            mlflow.log_dict(comparison, "comparison.json")
            mlflow.log_metrics(
                {
                    f"candidate_{key}": value
                    for key, value in comparison["candidate"].items()
                    if isinstance(value, int | float)
                }
            )
            approval = all(comparison["gates"].values())
            state = "APPROVED" if approval else "REJECTED"
            if approval and metadata["shadow_mode"] == "required":
                state = "SHADOW_PENDING"
            lifecycle.client.set_model_version_tag(
                lifecycle.name, version.version, "lifecycle", state
            )
        if not approval:
            payload["reason"] = [key for key, value in comparison["gates"].items() if not value]
            payload["duration_seconds"] = perf_counter() - started
            set_job(db, job, "REJECTED", payload)
            return model, profile
        if config.get("shadow_mode", "required") == "required":
            payload["duration_seconds"] = perf_counter() - started
            set_job(db, job, "SHADOW_PENDING", payload)
            return model, profile
        updated = new_reference(original, candidate, train, comparison, version.run_id)
        operation = lifecycle.transition(
            "PROMOTION",
            version.version,
            "All challenger gates passed",
            lambda loaded: verify_model(loaded, examples),
            expected=model.version,
            profile=updated,
            run=run,
            sequence=sequence,
        )
        payload.update(operation=operation["id"], duration_seconds=perf_counter() - started)
        set_job(db, job, "CHAMPION", payload)
        return candidate, updated
    except Exception as exc:
        payload.update(
            error=f"{type(exc).__name__}: {exc}", duration_seconds=perf_counter() - started
        )
        set_job(db, job, "FAILED", payload)
        lifecycle.recover()
        current = lifecycle.state()["version"]
        if current != lifecycle.alias():
            raise RuntimeError("Serving state and alias differ after job failure") from exc
        if current != str(model.version):
            return lifecycle.active()
        return model, profile


class ProspectiveGate:
    def __init__(self, db, lifecycle, train, original, settings):
        self.db, self.lifecycle, self.train = db, lifecycle, train
        self.original, self.settings = original, settings
        self.session = self.model = self.job = None
        initialize_shadow(db)

    def observe(self, run, sequence, champion):
        if self.session is None:
            job = self.db.execute(
                """SELECT id,payload FROM retraining_jobs WHERE run=? AND sequence<?
                AND status='SHADOW_PENDING' ORDER BY sequence LIMIT 1""",
                (run, sequence),
            ).fetchone()
            if job is None:
                return
            self.job = dict(job)
            payload = json.loads(job["payload"])
            version = payload["candidate_version"]
            try:
                if str(champion.version) != payload["champion_version"]:
                    raise ValueError("Champion changed before shadow deployment")
                self.model = self.lifecycle.load(version)
                boundary = lineage_boundary(self.lifecycle.client, self.lifecycle.name, version)
                self.session = start_shadow(
                    self.db,
                    run,
                    version,
                    champion.version,
                    boundary,
                    sequence,
                    self.settings,
                    mode="required",
                )
            except Exception as exc:
                set_job(self.db, job["id"], "SHADOW_FAILED", {**payload, "shadow_error": str(exc)})
                self.job = None
                return
        shadow_batch(self.db, self.session, self.model, sequence)

    def decide(self, run, sequence, champion, profile):
        if self.session is None:
            return None
        session = evaluate_shadow(self.db, self.session, sequence)
        if session["status"] == "SHADOW_ACTIVE":
            return champion, profile
        payload = {**json.loads(self.job["payload"]), "shadow": session}
        status = session["status"]
        if status == "SHADOW_PASSED":
            try:
                if not all(payload["comparison"]["gates"].values()):
                    raise ValueError("The original candidate gates are required")
                entity = self.lifecycle.client.get_model_version(
                    self.lifecycle.name, str(self.model.version)
                )
                updated = new_reference(
                    self.original, self.model, self.train, payload["comparison"], entity.run_id
                )
                self.lifecycle.client.set_model_version_tag(
                    self.lifecycle.name, entity.version, "lifecycle", "APPROVED"
                )
                operation = self.lifecycle.transition(
                    "PROMOTION",
                    self.model.version,
                    "Original and prospective gates passed",
                    lambda fit: verify_model(fit, self.train.iloc[:16]),
                    expected=champion.version,
                    profile=updated,
                    run=run,
                    sequence=sequence,
                )
                payload["operation"] = operation["id"]
                status, champion, profile = "CHAMPION", self.model, updated
            except Exception as exc:
                status = "FAILED"
                payload["shadow_error"] = str(exc)
                self.lifecycle.recover()
                champion, profile = self.lifecycle.active()
        set_job(self.db, self.job["id"], status, payload)
        self.session = self.model = self.job = None
        return champion, profile

    def finish(self, run, sequence):
        if self.session is not None:
            session = evaluate_shadow(self.db, self.session, sequence, finish=True)
            payload = {**json.loads(self.job["payload"]), "shadow": session}
            status = session["status"]
            set_job(
                self.db,
                self.job["id"],
                "SHADOW_DEFERRED" if status == "SHADOW_PASSED" else status,
                payload,
            )
        with self.db:
            self.db.execute(
                "UPDATE retraining_jobs SET status='SHADOW_DEFERRED' WHERE run=? "
                "AND status='SHADOW_PENDING'",
                (run,),
            )


def inspect_rows(db, kind, run=None):
    tables = {
        "jobs": "retraining_jobs",
        "decisions": "retraining_decisions",
        "history": "lifecycle_operations",
        "approved": "approved_versions",
        "active": "adaptive_state",
    }
    table = tables[kind]
    if run and kind not in {"jobs", "decisions", "history"}:
        raise ValueError("The selected lifecycle view cannot be filtered by run")
    rows = db.execute(
        f"SELECT * FROM {table}" + (" WHERE run=?" if run else "") + " ORDER BY rowid",
        (run,) if run else (),
    )
    return [
        {key: json.loads(value) if key == "payload" else value for key, value in dict(row).items()}
        for row in rows
    ]


def compare_runs(db, static, adaptive):
    def runs(run):
        row = db.execute(
            "SELECT config,scenario,model_version,status FROM runs WHERE id=?", (run,)
        ).fetchone()
        if row is None or row["status"] != "completed":
            raise ValueError("Comparison requires two completed simulation runs")
        return row

    a, b = runs(static), runs(adaptive)
    left, right = (json.loads(row["config"]) for row in (a, b))
    if (
        left.get("adaptive")
        or not right.get("adaptive")
        or a["scenario"] != b["scenario"]
        or a["model_version"] != b["model_version"]
        or left["lineage"] != right["lineage"]
        or left["config"]["simulation"] != right["config"]["simulation"]
    ):
        raise ValueError("Comparison requires equivalent input sequence and label policy")
    cohorts = db.execute(
        """SELECT s.cohort, s.payload AS static, a.payload AS adaptive,
        sb.payload AS static_batch, ab.payload AS adaptive_batch
        FROM performance s JOIN performance a ON a.cohort=s.cohort
        JOIN batches sb ON sb.run=s.run AND sb.sequence=s.cohort
        JOIN batches ab ON ab.run=a.run AND ab.sequence=a.cohort
        WHERE s.run=? AND a.run=? ORDER BY s.cohort""",
        (static, adaptive),
    )
    return [
        {
            "cohort": row["cohort"],
            **{
                side: {
                    "metrics": json.loads(row[side])["cohort_metrics"],
                    "version": json.loads(row[f"{side}_batch"])["model_version"],
                    "latency_ms": json.loads(row[f"{side}_batch"])["latency_ms"],
                }
                for side in ("static", "adaptive")
            },
        }
        for row in cohorts
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "adaptive",
            "static",
            "eligibility",
            "manual",
            "jobs",
            "decisions",
            "history",
            "approved",
            "active",
            "status",
            "rollback",
            "compare",
            "versions",
        ),
    )
    parser.add_argument(
        "--scenario",
        choices=("natural", "stable", "gradual", "quality", "delayed"),
        default="natural",
    )
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--db", type=Path, default=Path("artifacts/day03/monitoring.db"))
    parser.add_argument("--tracking", type=Path, default=Path("artifacts/day02"))
    parser.add_argument("--config", type=Path, default=Path("configs/retraining.toml"))
    parser.add_argument("--monitoring", type=Path, default=Path("configs/monitoring.toml"))
    parser.add_argument(
        "--reference", type=Path, default=Path("reports/generated/day03/reference.json")
    )
    parser.add_argument("--run")
    parser.add_argument("--static-run")
    parser.add_argument("--sequence", type=int)
    parser.add_argument("--version")
    parser.add_argument("--job")
    parser.add_argument("--reason")
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="Reproduce Day 4 gates without prospective shadow evaluation",
    )
    parser.add_argument("--enhancements", type=Path, default=Path("configs/enhancements.toml"))
    args = parser.parse_args()
    with args.config.open("rb") as stream:
        config = tomllib.load(stream)
    if args.legacy:
        with Path("configs/retraining_legacy.toml").open("rb") as stream:
            config.update(tomllib.load(stream))
    if config.get("shadow_mode", "required") not in {"legacy", "required"}:
        parser.error("Unknown shadow mode")
    with args.monitoring.open("rb") as stream:
        monitoring = tomllib.load(stream)
    if args.scenario == "delayed":
        monitoring["simulation"].update(delay=4, label_availability=0.8, flush_labels=False)
    with database(args.db) as db:
        initialize(db)
        if args.command in {"jobs", "decisions", "history", "approved", "active"}:
            result = inspect_rows(db, args.command, args.run)
            if args.job:
                result = [row for row in result if row.get("id") == args.job]
        elif args.command == "status":
            result = read_summary(db, args.run)
        elif args.command == "compare":
            result = compare_runs(db, args.static_run, args.run)
        elif args.command == "eligibility":
            found = assess(db, args.run, args.sequence, config)
            result = {"decision": found.decision, **found.evidence}
            if args.run and args.sequence is not None:
                known = db.execute("SELECT 1 FROM runs WHERE id=?", (args.run,)).fetchone()
                if known:
                    save_decision(
                        db, args.run, args.sequence, "inspection", found.decision, found.evidence
                    )
        else:
            initial, _ = frozen_model(monitoring["model"], args.tracking)
            original = load_reference(args.reference, monitoring)
            client = tracking(args.tracking)
            lifecycle = Lifecycle(
                db, client, monitoring["model"]["name"], args.db.with_suffix(".lifecycle-lock.db")
            )
            lifecycle.bootstrap(initial, original)
            if args.command == "versions":
                result = [
                    dict(version=str(item.version), tags=item.tags, run=item.run_id)
                    for item in client.search_model_versions(f"name='{lifecycle.name}'")
                ]
            else:
                train, lineage = monitoring_data(args.data, "train")
                if lineage["sha256"] != original["lineage"]["sha256"]:
                    raise ValueError("Training reference has changed")
                model, profile = lifecycle.active()
                if args.command == "rollback":
                    if not args.version or not args.reason:
                        parser.error("Rollback requires --version and --reason")
                    result = lifecycle.transition(
                        "ROLLBACK",
                        args.version,
                        args.reason,
                        lambda loaded: verify_model(loaded, train.iloc[:16]),
                        expected=model.version,
                    )
                elif args.command == "manual":
                    maximum = db.execute(
                        "SELECT max(sequence) FROM batches WHERE run=?", (args.run,)
                    ).fetchone()[0]
                    if maximum is None or maximum != args.sequence:
                        parser.error(
                            "Manual requests use the last persisted batch of an adaptive run"
                        )
                    attempt(
                        db,
                        lifecycle,
                        model,
                        profile,
                        original,
                        train,
                        args.tracking,
                        config,
                        args.run,
                        args.sequence,
                        manual=True,
                    )
                    with db:
                        db.execute(
                            "UPDATE retraining_jobs SET status='SHADOW_DEFERRED' "
                            "WHERE run=? AND sequence=? AND status='SHADOW_PENDING'",
                            (args.run, args.sequence),
                        )
                    result = inspect_rows(db, "decisions", args.run)[-1]
                else:
                    source = "train" if args.scenario == "stable" else "replay"
                    frame, lineage = (
                        (train, lineage)
                        if source == "train"
                        else monitoring_data(args.data, source)
                    )
                    callback = gate = None
                    if args.command == "adaptive":
                        if config.get("shadow_mode", "required") == "required":
                            with args.enhancements.open("rb") as stream:
                                shadow_settings = tomllib.load(stream)["shadow"]
                            gate = ProspectiveGate(db, lifecycle, train, original, shadow_settings)

                        def callback(run, sequence, active, reference):
                            if gate is not None:
                                decision = gate.decide(run, sequence, active, reference)
                                if decision is not None:
                                    return decision
                            return attempt(
                                db,
                                lifecycle,
                                active,
                                reference,
                                original,
                                train,
                                args.tracking,
                                config,
                                run,
                                sequence,
                            )
                    else:
                        model, profile = initial, original
                    summary = run_simulation(
                        db,
                        model,
                        profile,
                        frame,
                        lineage,
                        args.scenario,
                        monitoring,
                        adapt=callback,
                        observe=gate.observe if gate else None,
                        finish=gate.finish if gate else None,
                    )
                    result = {key: value for key, value in summary.items() if key != "performance"}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        write_json(args.report, result)
    print(encode(result))


if __name__ == "__main__":
    main()
