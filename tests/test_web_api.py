"""Day 5 local service integration against isolated monitoring state."""

import json
import sqlite3
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from modelguard import registry
from modelguard.api import create_app
from modelguard.web_service import DashboardService


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    root = tmp_path_factory.mktemp("day05")
    source = Path("artifacts/day03/monitoring.db")
    tracking = Path("artifacts/day02/tracking.db")
    if not source.exists() or not tracking.exists():
        pytest.skip("Local training and monitoring artifacts are needed for API integration")
    with sqlite3.connect(source) as original, sqlite3.connect(root / "monitor.db") as copied:
        original.backup(copied)
    isolated = root / "tracking"
    isolated.mkdir()
    with sqlite3.connect(tracking) as original, sqlite3.connect(isolated / "tracking.db") as copied:
        original.backup(copied)
    service = DashboardService()
    service.db_path = root / "monitor.db"
    service.tracking_path = isolated
    with TestClient(create_app(service)) as client:
        yield client


def sample():
    return json.loads(Path("configs/sample_record.json").read_text(encoding="utf-8"))


def test_health_overview_and_registry(api):
    assert api.get("/health").json() == {"status": "ok"}
    assert api.get("/docs").status_code == 200
    schema = api.get("/openapi.json").json()
    assert "/api/predict" in schema["paths"]
    assert api.get("/api/system/health").json()["services"]["Active artifact"] == "loaded"
    summary = api.get("/api/overview").json()
    assert summary["prediction_count"] > 0 and summary["active"]["active"]
    context = api.get("/api/models/context").json()
    assert context["alias_version"] == context["serving_version"] == "1"
    assert "tracking_path" not in context
    historical = api.get("/api/experiments/comparison").json()
    assert historical["improved_cohorts"] == 2 and historical["post_switch_cohorts"] == 13
    assert historical["pooled"]["static"]["f1"] == pytest.approx(0.2180, abs=0.00005)
    assert historical["final_evaluation"]["frozen_rows"] == 4119
    assert historical["final_evaluation"]["matched_rows"] == 4114
    versions = api.get("/api/models").json()
    assert {"1", "2", "3"} <= {r["version"] for r in versions}
    assert api.get("/api/models/1/metrics").json()["metrics"]["f1"] >= 0
    assert api.get("/api/models/999").status_code == 404
    assert (
        api.post("/api/models/3/rollback", json={"confirm": True, "reason": "fixture"}).status_code
        == 409
    )
    assert api.post("/api/models/2/rollback", json={"reason": "fixture"}).status_code == 422
    assert (
        api.post("/api/models/2/rollback", json={"confirm": True, "reason": " "}).status_code == 422
    )


def test_local_service_degradation_and_recovery(api, monkeypatch, tmp_path):
    service = api.app.state.service
    with monkeypatch.context() as fault:
        fault.setattr(service, "tracking_path", tmp_path / "missing-registry")
        result = api.get("/api/system/health").json()
        assert result["services"]["MLflow tracking"] == "unavailable"
        assert result["status"] == "degraded"
        assert api.get("/health").status_code == 200
    with monkeypatch.context() as fault:
        fault.setattr(service, "db_path", tmp_path)
        result = api.get("/api/system/health").json()
        assert result["services"]["SQLite"] == "unavailable"

    def unavailable(*_args):
        raise OSError("isolated artifact failure")

    with monkeypatch.context() as fault:
        fault.setattr(service, "model_cache", None)
        fault.setattr(registry, "load_version", unavailable)
        assert api.get("/api/models/1").json()["artifact_status"] == "unavailable"
        assert api.post("/api/predict", json=sample()).status_code == 503
    with monkeypatch.context() as fault:
        fault.setattr(service, "explain", unavailable)
        response = api.post("/api/explanations/local", json={"version": 1, "record": sample()})
        assert response.status_code == 503
        assert "isolated artifact failure" not in response.text
    assert api.post("/api/predict", json=sample()).status_code == 200


def test_inference_validation_explanations_and_uncertainty(api):
    record = sample()
    predicted = api.post("/api/predict", json=record)
    assert predicted.status_code == 200, predicted.text
    score = predicted.json()["positive_score"]
    batch = api.post("/api/predict/batch", json={"records": [record, record]}).json()
    assert [v["positive_score"] for v in batch] == pytest.approx([score, score])
    assert api.post("/api/predict", json={**record, "duration": 100}).status_code == 422
    assert api.post("/api/explanations/local", json={"version": 1, "record": {}}).status_code == 422
    local = api.post("/api/explanations/local", json={"version": 1, "record": record})
    assert local.status_code == 200, local.text
    details = local.json()
    assert details["additivity_residual"] < 1e-4 and len(details["contributions"]) == 10
    assert api.get("/api/explanations/global?version=1").json()["ranking"]
    selective = api.post("/api/uncertainty/evaluate", json=record).json()
    assert selective["raw_score"] == score
    assert selective["original_class"] == predicted.json()["predicted_class"]
    assert api.get("/api/uncertainty/calibration").json()["calibration"]["raw"]["samples"] > 0


def test_monitoring_pagination_drift_and_history(api):
    run = api.get("/api/simulation/runs?scenario=gradual").json()[0]["id"]
    first = api.get("/api/predictions", params={"run": run, "limit": 2}).json()
    assert first["limit"] == 2 and len(first["items"]) == 2
    default = api.get("/api/predictions", params={"run": run}).json()
    assert default["limit"] == 10 and len(default["items"]) == 10
    assert default["total"] == first["total"] > 10
    second = api.get("/api/predictions", params={"run": run, "limit": 2, "offset": 2}).json()
    assert {x["record"] for x in first["items"]}.isdisjoint(x["record"] for x in second["items"])
    assert api.get("/api/predictions", params={"run": run, "version": "999"}).json()["items"] == []
    history = api.get("/api/drift/history", params={"run": run, "feature": "age"}).json()
    affected = next(row for row in history if row["status"] == "drift")
    params = {"run": run, "batch": affected["sequence"]}
    distribution = api.get("/api/drift/distributions/age", params=params).json()
    assert len(distribution["reference_counts"]) == len(distribution["incoming_counts"])
    diagnostics = api.get("/api/drift/diagnostics", params=params).json()
    assert any(r["feature"] == "age" for r in diagnostics["features"])
    assert diagnostics["performance"]["status"] == "unverified"
    assert api.get("/api/events?limit=999").status_code == 422


def test_retraining_and_shadow_read_and_reject(api):
    saved = api.get("/api/retraining/jobs").json()
    assert any(len(r["payload"]["comparison"]["gates"]) == 13 for r in saved)
    stages = api.get("/api/shadow/sessions").json()
    assert stages
    assert api.get("/api/shadow/metrics", params={"session": stages[0]["id"]}).status_code == 200
    assert api.post("/api/shadow/start", json={"version": 3}).status_code == 409
    bad = {"run": "missing", "sequence": 1}
    assert api.get("/api/retraining/eligibility", params=bad).json()["decision"] == "UNKNOWN_BATCH"
    assert api.post("/api/retraining/trigger", json=bad).status_code == 409


def wait_for_operation(api):
    deadline = monotonic() + 25
    while monotonic() < deadline:
        state = api.get("/api/simulation/status").json()
        if state["status"] not in {"queued", "running"}:
            return state
        sleep(0.1)
    pytest.fail("The local operation did not finish")


def test_replay_worker_stop_conflict_and_holdout(api):
    assert api.post("/api/simulation/start", json={"scenario": "final_holdout"}).status_code == 422
    assert api.post("/api/simulation/start", json={"batch_size": 1}).status_code == 422
    body = {"scenario": "stable", "batch_size": 500, "pause": 0.2}
    assert api.post("/api/simulation/start", json=body).status_code == 202
    assert api.post("/api/simulation/start", json=body).status_code == 409
    assert api.post("/api/simulation/stop", json={}).status_code == 202
    state = wait_for_operation(api)
    assert state["status"] == "stopped", state
    assert (
        api.post("/api/simulation/stop", headers={"Origin": "https://example.com"}).status_code
        == 403
    )


def test_confirmed_rollback_and_shadow_cancel_in_isolated_state(api):
    assert api.post("/api/shadow/start", json={"version": 2}).status_code == 202
    assert api.post("/api/shadow/cancel", json={}).status_code == 202
    assert wait_for_operation(api)["status"] == "stopped"
    assert api.get("/api/models/active").json()["version"] == "1"
    req = {"reason": "Verify API rollback in a copied tracking database", "confirm": True}
    assert api.post("/api/models/2/rollback", json=req).status_code == 202
    assert wait_for_operation(api)["status"] == "completed"
    assert api.get("/api/models/active").json()["version"] == "2"
    assert api.post("/api/models/1/rollback", json=req).status_code == 202
    assert wait_for_operation(api)["status"] == "completed"
    assert api.get("/api/models/active").json()["version"] == "1"
