"""Bounded access to local ModelGuard services and single-process operations."""

import json
import logging
import os
import tomllib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from threadpoolctl import threadpool_limits

from modelguard.adaptive import ProspectiveGate, attempt
from modelguard.adaptive_store import initialize
from modelguard.explainability import ModelExplainer
from modelguard.features import monitoring_data
from modelguard.lifecycle import Lifecycle
from modelguard.monitor_store import database
from modelguard.monitoring import frozen_model, load_reference, run_simulation
from modelguard.registry import tracking
from modelguard.shadow import (
    evaluate_shadow,
    get_shadow,
    initialize_shadow,
    lineage_boundary,
    shadow_batch,
    start_shadow,
)
from modelguard.uncertainty import SelectivePolicy

logger = logging.getLogger(__name__)


class DashboardService:
    def __init__(self):
        self.db_path = Path(os.getenv("MODELGUARD_DB", "artifacts/day03/monitoring.db"))
        self.tracking_path = Path(os.getenv("MODELGUARD_TRACKING", "artifacts/day02"))
        self.data = Path(os.getenv("MODELGUARD_DATA", "data"))
        self.reports = Path(os.getenv("MODELGUARD_REPORTS", "reports/generated"))
        self.monitoring = self.config("monitoring")
        self.retraining = self.config("retraining")
        self.enhancements = self.config("enhancements")
        self.name = self.monitoring["model"]["name"]
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.lock = Lock()
        self.registry_lock = Lock()
        self.registry_client = None
        self.stop = Event()
        self.operation = None
        self.model_cache = None
        self.explain_lock = Lock()
        self.explainer_cache = {}
        self.started = monotonic()
        self.api_ms = None

    @staticmethod
    def config(name):
        config = tomllib.loads(Path(f"configs/{name}.toml").read_text(encoding="utf-8"))
        if name == "monitoring" and (override := os.getenv("MODELGUARD_BASELINE")):
            config["model"] = json.loads(Path(override).read_text(encoding="utf-8"))
        return config

    @contextmanager
    def db(self):
        with database(self.db_path) as db:
            initialize(db)
            initialize_shadow(db)
            yield db

    def life(self, db):
        return Lifecycle(
            db, self.client(), self.name, self.db_path.with_suffix(".lifecycle-lock.db")
        )

    def client(self):
        with self.registry_lock:
            if not (self.tracking_path / "tracking.db").is_file():
                raise HTTPException(503, "Local MLflow tracking is unavailable")
            if self.registry_client is None:
                self.registry_client = tracking(self.tracking_path)
            return self.registry_client

    def model(self, version=None):
        client = self.client()
        registered = (
            client.get_model_version(self.name, str(version))
            if version is not None
            else client.get_model_version_by_alias(self.name, "champion")
        )
        with self.registry_lock:
            key = (registered.version, registered.run_id, registered.tags["modelguard.metadata"])
            if self.model_cache and self.model_cache[0] == key:
                return self.model_cache[1]
            from modelguard.registry import load_version

            loaded = load_version(self.name, registered.version, json.loads(key[2]))
            self.model_cache = (key, loaded)
            return loaded

    def submit(self, kind, action):
        with self.lock:
            if self.operation and self.operation["status"] in {"queued", "running"}:
                raise HTTPException(409, "Another operation is in progress")
            self.stop.clear()
            operation = {"id": uuid4().hex, "kind": kind, "status": "queued"}
            self.operation = operation

            def execute():
                with self.lock:
                    operation["status"] = "running"
                try:
                    with threadpool_limits(limits=2):
                        result = action()
                except Exception:
                    logger.exception("Local %s operation failed", kind)
                    with self.lock:
                        operation.update(
                            status="failed", error=f"{kind} failed. Check server logs."
                        )
                else:
                    with self.lock:
                        operation.update(status=result.get("status", "completed"), result=result)

            self.pool.submit(execute)
            return dict(operation)

    def status(self):
        with self.lock:
            return dict(self.operation) if self.operation else {"status": "idle"}

    def cancel(self):
        with self.lock:
            if not self.operation or self.operation["status"] not in {"queued", "running"}:
                raise HTTPException(409, "No operation is running")
            if self.operation["kind"] not in {"replay", "shadow"}:
                raise HTTPException(409, "This operation cannot be interrupted safely")
            self.stop.set()
            return {"status": "stop_requested", "id": self.operation["id"]}

    def report(self, day, name):
        path = self.reports / day / f"{name}.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def original(self):
        return load_reference(self.reports / "day03/reference.json", self.monitoring)

    def replay(self, request, candidate=None):
        config = self.config("monitoring")
        config["simulation"].update(batch_size=request.batch_size, pause_seconds=request.pause)
        if request.scenario == "delayed":
            config["simulation"].update(delay=4, label_availability=0.8, flush_labels=False)
        train, train_lineage = monitoring_data(self.data, "train")
        frame, lineage = (
            (train, train_lineage)
            if request.scenario == "stable"
            else monitoring_data(self.data, "replay")
        )
        original = self.original()
        with self.db() as db:
            life = self.life(db)
            initial, _ = frozen_model(config["model"], self.tracking_path)
            life.bootstrap(initial, original)
            champion, reference = life.active()
            gate = callback = observer = finish = None
            if request.adaptive:
                gate = ProspectiveGate(db, life, train, original, self.enhancements["shadow"])

                def callback(run, sequence, model, profile):
                    return gate.decide(run, sequence, model, profile) or attempt(
                        db,
                        life,
                        model,
                        profile,
                        original,
                        train,
                        self.tracking_path,
                        self.retraining,
                        run,
                        sequence,
                    )

                observer, finish = gate.observe, gate.finish
            elif candidate is not None:
                challenger = life.load(candidate)
                boundary = lineage_boundary(life.client, self.name, candidate)
                item = life.client.get_model_version(self.name, str(candidate))
                metadata = json.loads(item.tags["modelguard.metadata"])
                ready = max(x["max_arrival"] for x in metadata["lineage"].values())
                # Diagnostic replay uses the original logical batch size for source readiness.
                historical = db.execute(
                    "SELECT config FROM runs WHERE id=?", (metadata["simulation"],)
                ).fetchone()
                if historical is None:
                    raise ValueError("Candidate simulation configuration is missing")
                fitted_size = json.loads(historical["config"])["config"]["simulation"]["batch_size"]
                ready_row = lineage["start"] + ready * fitted_size - 1
                boundary = max(boundary, ready_row)
                first = (boundary + 1 - lineage["start"]) // request.batch_size + 1
                session = None

                def observer(run, sequence, model):
                    nonlocal session
                    if sequence < first:
                        return
                    if session is None:
                        session = start_shadow(
                            db,
                            run,
                            candidate,
                            model.version,
                            boundary,
                            sequence,
                            self.enhancements["shadow"],
                            mode="diagnostic",
                        )
                    shadow_batch(db, session, challenger, sequence)

                def finish(run, sequence):
                    if session:
                        evaluate_shadow(db, session, sequence, finish=True)

            result = run_simulation(
                db,
                champion,
                reference,
                frame,
                lineage,
                request.scenario,
                config,
                stop=self.stop.is_set,
                adapt=callback,
                observe=observer,
                finish=finish,
            )
            if candidate is not None and session:
                result["shadow"] = get_shadow(db, session)
            return {k: v for k, v in result.items() if k != "performance"}

    def policy(self):
        settings = self.enhancements["uncertainty"]
        return SelectivePolicy(settings["id"], settings["margin"])

    def explain(self, model, record, frame=None):
        with self.explain_lock:
            entity = self.client().get_model_version(self.name, str(model.version))
            key = (str(model.version), entity.source, entity.run_id)
            if key not in self.explainer_cache:
                train, _ = monitoring_data(self.data, "train")
                if len(self.explainer_cache) >= 3:
                    self.explainer_cache.clear()
                self.explainer_cache[key] = ModelExplainer(
                    model,
                    train,
                    self.enhancements["explain"],
                    entity.source,
                )
            explainer = self.explainer_cache[key]
            return explainer.local(record) if frame is None else explainer.global_importance(frame)
