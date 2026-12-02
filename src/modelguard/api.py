"""FastAPI entry point for the local ModelGuard dashboard."""

import json
import logging
import os
import platform
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic, perf_counter
from typing import Annotated, Any, Literal

import pandas as pd
import psutil
from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mlflow.exceptions import MlflowException
from pydantic import BaseModel, ConfigDict, Field

from modelguard.adaptive import attempt, verify_model
from modelguard.adaptive_store import set_job
from modelguard.drift import quality
from modelguard.drift_diagnostics import diagnose
from modelguard.features import monitoring_data
from modelguard.modeling import probabilities
from modelguard.monitoring import frozen_model
from modelguard.retraining import assess
from modelguard.shadow import cancel_shadow, get_shadow, lineage_boundary
from modelguard.web_service import DashboardService

logger = logging.getLogger(__name__)
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Scenario = Literal["natural", "stable", "gradual", "sudden", "categorical", "quality", "delayed"]
SCENARIOS = ("natural", "stable", "gradual", "sudden", "categorical", "quality", "delayed")


class Features(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    age: int = Field(ge=18, le=120)
    job: str = Field(min_length=1, max_length=100)
    marital: str = Field(min_length=1, max_length=100)
    education: str = Field(min_length=1, max_length=100)
    default: str = Field(min_length=1, max_length=100)
    housing: str = Field(min_length=1, max_length=100)
    loan: str = Field(min_length=1, max_length=100)
    pdays: int = Field(ge=0, le=100000)
    previous: int = Field(ge=0, le=100000)
    poutcome: str = Field(min_length=1, max_length=100)


class Prediction(BaseModel):
    model_version: str
    predicted_class: int
    positive_score: float
    threshold: float
    latency_ms: float


class BatchRequest(BaseModel):
    records: list[Features] = Field(min_length=1, max_length=200)


class Replay(BaseModel):
    scenario: Scenario = "natural"
    batch_size: int = Field(500, ge=100, le=2000)
    pause: float = Field(0.35, ge=0, le=5)
    adaptive: bool = False


class ShadowRequest(BaseModel):
    version: int = Field(ge=1)


class LocalExplanation(BaseModel):
    version: int = Field(ge=1)
    record: Features


class Rollback(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)
    confirm: Literal[True]


class Retrain(BaseModel):
    run: str = Field(min_length=1, max_length=64)
    sequence: int = Field(ge=1)


class Page(BaseModel):
    items: list[dict[str, Any]]
    limit: int
    offset: int


class PredictionPage(Page):
    total: int


def records(cursor):
    return [
        {
            k: json.loads(v)
            if k in {"payload", "features", "result", "config", "measurement"} and v is not None
            else v
            for k, v in dict(r).items()
        }
        for r in cursor
    ]


def latest(db, run=None, batch=None):
    row = db.execute(
        """SELECT b.*,r.scenario FROM batches b JOIN runs r ON r.id=b.run
        WHERE (? IS NULL OR b.run=?) AND (? IS NULL OR b.sequence=?)
        ORDER BY r.started DESC,b.sequence DESC LIMIT 1""",
        (run, run, batch, batch),
    ).fetchone()
    return records([row])[0] if row else None


def create_app(service=None):
    svc = service or DashboardService()

    @asynccontextmanager
    async def lifespan(_app):
        yield
        svc.stop.set()
        svc.pool.shutdown(wait=True, cancel_futures=True)

    app = FastAPI(title="ModelGuard AI", version="0.5.0", lifespan=lifespan)
    app.state.service = svc
    origins = [
        url.strip()
        for url in os.getenv(
            "MODELGUARD_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"
        ).split(",")
        if url.strip() and url.strip() != "*"
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    api = APIRouter(prefix="/api")

    @app.middleware("http")
    async def timing(request, call_next):
        origin = request.headers.get("origin")
        if request.method == "POST" and origin is not None and origin not in origins:
            return JSONResponse({"detail": "Origin is not permitted"}, status_code=403)
        start = perf_counter()
        response = await call_next(request)
        svc.api_ms = (perf_counter() - start) * 1000
        response.headers["Server-Timing"] = f"app;dur={svc.api_ms:.2f}"
        return response

    @app.exception_handler(MlflowException)
    async def mlflow_error(_request: Request, exc: MlflowException):
        status = 404 if exc.error_code == "RESOURCE_DOES_NOT_EXIST" else 503
        return JSONResponse({"detail": "Registry lookup unavailable"}, status_code=status)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    @app.exception_handler(RuntimeError)
    async def operation_error(_request, exc):
        logger.error("Local service operation failed: %s", type(exc).__name__)
        return JSONResponse({"detail": "Local service could not complete the request"}, 503)

    @app.exception_handler(ValueError)
    async def invalid_value(_request, _exc):
        return JSONResponse(
            {"detail": "Input or operation is incompatible with current state"}, 422
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/system/health")
    def system():
        checks = {"FastAPI": "healthy"}
        prediction_ms = None
        try:
            with svc.db() as db:
                db.execute("SELECT 1").fetchone()
                recent = latest(db)
                if recent:
                    prediction_ms = recent["payload"].get("latency_ms")
            checks.update(SQLite="healthy", Monitoring="available", Retraining="available")
        except sqlite3.Error:
            checks.update(SQLite="unavailable", Monitoring="unavailable", Retraining="unavailable")
        try:
            svc.client().search_experiments(max_results=1)
            checks["MLflow tracking"] = "healthy"
            svc.client().get_model_version_by_alias(svc.name, "champion")
            checks["Registry"] = "healthy"
            svc.model()
            checks["Active artifact"] = "loaded"
        except (MlflowException, HTTPException, RuntimeError, ValueError, OSError):
            for key in ("MLflow tracking", "Registry", "Active artifact"):
                checks.setdefault(key, "unavailable")
        from importlib.util import find_spec

        checks["SHAP"] = "installed" if find_spec("shap") else "unavailable"
        runtime = svc.status()
        checks["Worker"] = runtime["status"]
        return {
            "services": checks,
            "operation": runtime,
            "status": "degraded"
            if any(value == "unavailable" for key, value in checks.items() if key != "Worker")
            else "healthy",
            "uptime_seconds": monotonic() - svc.started,
            "api_ms": svc.api_ms,
            "prediction_batch_ms": prediction_ms,
            "active_jobs": int(runtime["status"] in {"queued", "running"}),
            "memory_bytes": psutil.Process().memory_info().rss,
            "cpu": platform.processor(),
            "logical_cpus": psutil.cpu_count(),
            "database_bytes": svc.db_path.stat().st_size if svc.db_path.exists() else None,
        }

    @api.get("/overview")
    def overview():
        with svc.db() as db:
            run = db.execute(
                "SELECT id,scenario,started,status FROM runs ORDER BY started DESC LIMIT 1"
            ).fetchone()
            count = db.execute("SELECT count(*) FROM predictions").fetchone()[0]
            measured = db.execute(
                """SELECT p.run,p.cohort,p.payload FROM performance p JOIN runs r ON p.run=r.id
                WHERE json_extract(p.payload,'$.cohort_metrics.f1') IS NOT NULL
                ORDER BY r.started DESC,p.cohort DESC LIMIT 1"""
            ).fetchone()
            lifecycle = records(
                db.execute("SELECT * FROM lifecycle_operations ORDER BY created DESC LIMIT 6")
            )
            stages = records(
                db.execute(
                    "SELECT id,status,sequence,created FROM retraining_jobs "
                    "ORDER BY created DESC LIMIT 1"
                )
            )
        return {
            "active": model_detail(None),
            "latest_run": dict(run) if run else None,
            "measurement": records([measured])[0] if measured else None,
            "prediction_count": count,
            "operation": svc.status(),
            "lifecycle": lifecycle,
            "latest_job": stages[0] if stages else None,
            "health": system()["status"],
        }

    @api.get("/events", response_model=Page)
    def events(run: str | None = None, limit: Limit = 20, offset: Offset = 0):
        with svc.db() as db:
            items = records(
                db.execute(
                    """SELECT run,sequence,kind,subject,created,payload FROM events
                WHERE (? IS NULL OR run=?) ORDER BY created DESC LIMIT ? OFFSET ?""",
                    (run, run, limit, offset),
                )
            )
        return {"items": items, "limit": limit, "offset": offset}

    @api.post("/predict", response_model=Prediction)
    def predict(record: Features):
        result = svc.model().predict(record.model_dump())
        return {**result, "model_version": str(result["model_version"])}

    @api.post("/predict/batch", response_model=list[Prediction])
    def batch_predict(request: BatchRequest):
        model = svc.model()
        frame = pd.DataFrame([x.model_dump() for x in request.records])
        start = perf_counter()
        scores = probabilities(model.model, frame)
        elapsed = (perf_counter() - start) * 1000
        return [
            {
                "model_version": str(model.version),
                "predicted_class": int(s >= model.threshold),
                "positive_score": float(s),
                "threshold": model.threshold,
                "latency_ms": elapsed,
            }
            for s in scores
        ]

    @api.get("/predictions", response_model=PredictionPage)
    def predictions(
        run: str,
        batch: int | None = None,
        version: str | None = None,
        limit: Limit = 10,
        offset: Offset = 0,
    ):
        filters = """FROM predictions p JOIN batches b ON p.run=b.run AND p.cohort=b.sequence
            JOIN runs r ON r.id=p.run WHERE p.run=? AND (? IS NULL OR p.cohort=?)
            AND (? IS NULL OR coalesce(json_extract(b.payload,'$.model_version'),
                r.model_version)=?)"""
        params = (run, batch, batch, version, version)
        with svc.db() as db:
            db.execute("BEGIN")
            total = db.execute(f"SELECT count(*) {filters}", params).fetchone()[0]
            items = records(
                db.execute(
                    f"""SELECT p.*,
                (SELECT target FROM labels WHERE run=p.run AND record=p.record) AS target,
                (SELECT arrival FROM labels WHERE run=p.run AND record=p.record) AS arrival,
                coalesce(json_extract(b.payload,'$.model_version'),r.model_version) AS version,
                json_extract(b.payload,'$.latency_ms') AS latency_ms
                {filters} ORDER BY p.record DESC LIMIT ? OFFSET ?""",
                    (*params, limit, offset),
                )
            )
        return {"items": items, "limit": limit, "offset": offset, "total": total}

    @api.get("/monitoring/metrics")
    def monitoring(run: str | None = None):
        with svc.db() as db:
            return latest(db, run)

    @api.get("/monitoring/history")
    def history(run: str, limit: Limit = 100):
        with svc.db() as db:
            return records(
                db.execute(
                    """SELECT b.sequence,json_object(
                    'model_version',json_extract(b.payload,'$.model_version'),
                    'reference_id',json_extract(b.payload,'$.reference_id')) AS payload,
                json_extract(p.payload,'$.cohort_metrics') AS measurement,
                p.arrival FROM batches b LEFT JOIN performance p
                ON p.run=b.run AND p.cohort=b.sequence WHERE b.run=? ORDER BY b.sequence LIMIT ?""",
                    (run, limit),
                )
            )

    @api.get("/simulation/scenarios")
    def scenarios():
        return SCENARIOS

    @api.get("/simulation/runs")
    def runs(limit: Limit = 50, scenario: Scenario | None = None):
        with svc.db() as db:
            return records(
                db.execute(
                    """SELECT r.id,r.scenario,r.status,r.started,r.model_version,
                (SELECT count(*) FROM batches b WHERE b.run=r.id) AS batches
                FROM runs r WHERE (? IS NULL OR r.scenario=?)
                ORDER BY started DESC LIMIT ?""",
                    (scenario, scenario, limit),
                )
            )

    @api.get("/simulation/status")
    def simulation_status():
        result = svc.status()
        with svc.db() as db:
            run = db.execute(
                "SELECT id,scenario,status,config FROM runs "
                "WHERE status='running' ORDER BY started DESC LIMIT 1"
            ).fetchone()
            if run and result["status"] == "running" and result.get("kind") in {"replay", "shadow"}:
                config = json.loads(run["config"])
                count = db.execute("SELECT count(*) FROM batches WHERE run=?", (run["id"],))
                size = config["config"]["simulation"]["batch_size"]
                expected = (config["lineage"]["rows"] + size - 1) // size
                result["progress"] = {
                    "run": run["id"],
                    "batches": count.fetchone()[0],
                    "expected": expected,
                    "scenario": run["scenario"],
                }
        return result

    @api.post("/simulation/start", status_code=202)
    def start(request: Replay):
        return svc.submit("replay", lambda: svc.replay(request))

    @api.post("/simulation/stop", status_code=202)
    def stop():
        return svc.cancel()

    @api.get("/drift/status")
    @api.get("/drift/features")
    def drift(run: str | None = None, batch: int | None = None):
        with svc.db() as db:
            return latest(db, run, batch)

    @api.get("/drift/history")
    def drift_history(run: str, feature: str, limit: Limit = 100):
        with svc.db() as db:
            rows = records(
                db.execute(
                    "SELECT sequence,payload FROM batches WHERE run=? ORDER BY sequence LIMIT ?",
                    (run, limit),
                )
            )
        return [
            {
                "sequence": r["sequence"],
                **{k: stats[k] for k in ("status", "psi", "js") if k in stats},
            }
            for r in rows
            if (stats := r["payload"]["drift"]["features"].get(feature))
        ]

    @api.get("/drift/diagnostics")
    def diagnostics(run: str, batch: int, as_of: int | None = None):
        with svc.db() as db:
            selected = latest(db, run, batch)
            if not selected:
                raise HTTPException(404, "Monitoring batch not found")
            found = db.execute("SELECT max(sequence) FROM batches WHERE run=?", (run,)).fetchone()
            if as_of is None:
                # Terminal reports may include the simulator's documented label flush.
                state = db.execute("SELECT status FROM runs WHERE id=?", (run,)).fetchone()[0]
                arrival = db.execute("SELECT max(arrival) FROM labels WHERE run=?", (run,))
                as_of = (
                    max(found[0], arrival.fetchone()[0] or 0) if state == "completed" else found[0]
                )
            version = selected["payload"].get("model_version", "1")
            globals_ = svc.report("day04_1", "explainability") or []
            importance = next(
                (r["global"] for r in globals_ if r["global"]["version"] == str(version)), None
            )
            return diagnose(db, run, batch, as_of=as_of, importance=importance)

    @api.get("/drift/distributions/{feature}")
    def distributions(feature: str, run: str, batch: int):
        detail = drift(run, batch)
        result = detail["payload"]["drift"]["features"].get(feature) if detail else None
        if not result:
            raise HTTPException(404, "Feature distribution unavailable for this batch")
        return result

    def model_row(entity, active, approved, rejected, shadow_outcomes):
        meta = json.loads(entity.tags["modelguard.metadata"])
        return {
            "version": str(entity.version),
            "active": active == str(entity.version),
            "status": shadow_outcomes.get(str(entity.version), entity.tags.get("lifecycle")),
            "run_id": entity.run_id,
            "created": entity.creation_timestamp,
            "rollback_eligible": str(entity.version) in approved and active != str(entity.version),
            "rejection_reasons": rejected.get(str(entity.version)),
            **meta,
        }

    @api.get("/models")
    def models():
        client = svc.client()
        active = str(client.get_model_version_by_alias(svc.name, "champion").version)
        with svc.db() as db:
            shadow_outcomes = dict(
                db.execute(
                    """SELECT json_extract(payload,'$.candidate_version'), status
                    FROM retraining_jobs WHERE status IN ('SHADOW_FAILED','SHADOW_DEFERRED')
                    AND json_extract(payload,'$.candidate_version') IS NOT NULL
                    ORDER BY created"""
                ).fetchall()
            )
            approved = {
                r[0]
                for r in db.execute(
                    "SELECT version FROM approved_versions WHERE registry=?", (svc.name,)
                )
            }
            rejected = {
                row[0]: json.loads(row[1]) if row[1] and row[1].startswith("[") else row[1]
                for row in db.execute(
                    """SELECT json_extract(payload,'$.candidate_version'),
                    json_extract(payload,'$.reason') FROM retraining_jobs
                    WHERE status='REJECTED' ORDER BY created DESC LIMIT 100"""
                )
            }
        return sorted(
            [
                model_row(r, active, approved, rejected, shadow_outcomes)
                for r in client.search_model_versions(f"name='{svc.name}'", max_results=100)
            ],
            key=lambda row: int(row["version"]),
        )

    @api.get("/models/active")
    def active_model():
        return model_detail(None)

    @api.get("/models/context")
    def model_context():
        runtime = os.getenv("MODELGUARD_RUNTIME", platform.system())
        alias = str(svc.client().get_model_version_by_alias(svc.name, "champion").version)
        serving = str(svc.model().version)
        with svc.db() as db:
            row = db.execute(
                "SELECT version FROM adaptive_state WHERE registry=?", (svc.name,)
            ).fetchone()
        return {
            "environment": runtime,
            "registry": svc.name,
            "alias_version": alias,
            "serving_version": serving,
            "lifecycle_version": row["version"] if row else None,
        }

    @api.get("/models/{version}")
    def registered_model(version: int):
        detail = model_detail(version)
        try:
            svc.model(version)
            detail["artifact_status"] = "loaded"
        except (MlflowException, OSError, ValueError, RuntimeError):
            detail["artifact_status"] = "unavailable"
        return detail

    def model_detail(version):
        result = next(
            (
                r
                for r in models()
                if (r["active"] if version is None else r["version"] == str(version))
            ),
            None,
        )
        if not result:
            raise HTTPException(404, "Model version not found")
        return result

    @api.get("/models/{version}/metrics")
    def model_metrics(version: int):
        selected = model_detail(version)
        return {
            "version": selected["version"],
            "metrics": selected["validation"],
            "lineage": selected["lineage"],
        }

    @api.post("/models/{version}/rollback", status_code=202)
    def rollback(version: int, request: Rollback):
        if not model_detail(version)["rollback_eligible"]:
            raise HTTPException(409, "Version is not an eligible rollback target")

        def action():
            train, _ = monitoring_data(svc.data, "train")
            with svc.db() as db:
                life = svc.life(db)
                active, _ = life.active()
                operation = life.transition(
                    "ROLLBACK",
                    version,
                    request.reason,
                    lambda model: verify_model(model, train.iloc[:16]),
                    expected=active.version,
                )
                return operation

        return svc.submit("rollback", action)

    @api.get("/retraining/eligibility")
    def eligibility(run: str, sequence: int, manual: bool = False):
        with svc.db() as db:
            result = assess(db, run, sequence, svc.retraining, manual=manual)
        return {"decision": result.decision, "evidence": result.evidence}

    @api.get("/retraining/jobs")
    @api.get("/retraining/comparisons")
    def jobs(run: str | None = None, limit: Limit = 25):
        with svc.db() as db:
            return records(
                db.execute(
                    """SELECT * FROM retraining_jobs WHERE (? IS NULL OR run=?)
                ORDER BY created DESC LIMIT ?""",
                    (run, run, limit),
                )
            )

    @api.get("/retraining/jobs/{job_id}")
    def job(job_id: str):
        with svc.db() as db:
            found = db.execute("SELECT * FROM retraining_jobs WHERE id=?", (job_id,)).fetchone()
        if not found:
            raise HTTPException(404, "Training job not found")
        return records([found])[0]

    @api.post("/retraining/trigger", status_code=202)
    def retrain(request: Retrain):
        decision = eligibility(request.run, request.sequence, manual=True)
        with svc.db() as db:
            latest_sequence = db.execute(
                "SELECT max(sequence) FROM batches WHERE run=?", (request.run,)
            ).fetchone()[0]
        if decision["decision"] != "ELIGIBLE" or latest_sequence != request.sequence:
            raise HTTPException(409, "Only the latest eligible adaptive batch may train")

        def action():
            train, _ = monitoring_data(svc.data, "train")
            with svc.db() as db:
                life = svc.life(db)
                initial, _ = frozen_model(svc.monitoring["model"], svc.tracking_path)
                original = svc.original()
                life.bootstrap(initial, original)
                model, profile = life.active()
                attempt(
                    db,
                    life,
                    model,
                    profile,
                    original,
                    train,
                    svc.tracking_path,
                    svc.retraining,
                    request.run,
                    request.sequence,
                    manual=True,
                )
                found = db.execute(
                    "SELECT * FROM retraining_jobs WHERE run=? AND sequence=?",
                    (request.run, request.sequence),
                ).fetchone()
                if not found:
                    return {"status": "deferred"}
                result = records([found])[0]
                if result["status"] == "SHADOW_PENDING":
                    result["payload"]["reason"] = "No future batches in this completed run"
                    set_job(db, result["id"], "SHADOW_DEFERRED", result["payload"])
                    result["status"] = "SHADOW_DEFERRED"
                return {"status": result["status"].lower(), "job": result}

        return svc.submit("retraining", action)

    @api.get("/shadow/sessions")
    def sessions(limit: Limit = 25):
        with svc.db() as db:
            return records(
                db.execute("SELECT * FROM shadow_sessions ORDER BY created DESC LIMIT ?", (limit,))
            )

    @api.get("/shadow/status")
    @api.get("/shadow/metrics")
    def shadow_status(session: str):
        with svc.db() as db:
            return get_shadow(db, session)

    @api.post("/shadow/start", status_code=202)
    def shadow_start(request: ShadowRequest):
        candidate = model_detail(request.version)
        if candidate["active"] or candidate["status"] != "ARCHIVED":
            raise HTTPException(409, "Only an archived compatible model can run diagnostically")
        lineage_boundary(svc.client(), svc.name, request.version)
        svc.model(request.version)
        return svc.submit("shadow", lambda: svc.replay(Replay(), candidate=request.version))

    @api.post("/shadow/cancel", status_code=202)
    def shadow_stop(session: str | None = None):
        runtime = simulation_status()
        if runtime.get("kind") != "shadow" or runtime["status"] not in {"queued", "running"}:
            raise HTTPException(409, "No diagnostic shadow operation is running")
        if session is not None:
            with svc.db() as db:
                item = get_shadow(db, session)
                if item["run"] != runtime.get("progress", {}).get("run"):
                    raise HTTPException(409, "Session does not belong to the active shadow run")
                seq = latest(db, item["run"])
                cancel_shadow(
                    db,
                    session,
                    seq["sequence"] if seq else item["start"],
                    "Operator requested cancellation",
                )
        return svc.cancel()

    @api.get("/explanations/models")
    def explainer_models():
        return [
            {"version": row["version"], "algorithm": row["algorithm"], "features": row["features"]}
            for row in models()
            if row["algorithm"] in {"logistic", "forest", "xgboost"}
        ]

    @api.post("/explanations/local")
    def explain(request: LocalExplanation):
        return svc.explain(svc.model(request.version), request.record.model_dump())

    @api.get("/explanations/global")
    def global_importance(version: int):
        for report in svc.report("day04_1", "explainability") or []:
            if report["global"]["version"] == str(version):
                return report["global"]
        return None

    @api.get("/uncertainty/policy")
    def uncertainty_policy():
        return {**svc.enhancements["uncertainty"], "status": "experimental_opt_in"}

    @api.get("/uncertainty/metrics")
    @api.get("/uncertainty/risk-coverage")
    @api.get("/uncertainty/calibration")
    def uncertainty():
        return svc.report("day04_1", "uncertainty")

    @api.post("/uncertainty/evaluate")
    def evaluate(record: Features):
        model = svc.model()
        row = record.model_dump()
        if quality(row, model.columns):
            raise HTTPException(422, "Record does not match the active feature contract")
        result = model.predict(row)
        return svc.policy().evaluate(result["positive_score"], model.threshold, model.version)

    @api.get("/experiments")
    def experiments():
        return [
            {"id": e.experiment_id, "name": e.name, "status": e.lifecycle_stage}
            for e in svc.client().search_experiments(max_results=40)
        ]

    @api.get("/experiments/comparison")
    def comparison():
        source = Path("configs/benchmark_aggregates.json")
        return json.loads(source.read_text(encoding="utf-8"))

    app.include_router(api)
    return app


app = create_app()
