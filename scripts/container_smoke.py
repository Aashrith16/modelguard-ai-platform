"""Exercise and measure the same-origin container API on bounded inputs."""

import argparse
import json
import statistics
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen


def call(base, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    with urlopen(
        Request(base + path, data=data, headers={"Content-Type": "application/json"}), timeout=60
    ) as response:
        return json.load(response)


def measure(callback, count=12):
    callback()
    times = []
    result = None
    for _ in range(count):
        start = perf_counter()
        result = callback()
        times.append((perf_counter() - start) * 1000)
    ordered = sorted(times)
    return result, {
        "median_ms": statistics.median(times),
        "p95_ms": ordered[(95 * count - 1) // 100],
        "samples": count,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    sample = json.loads(Path("configs/sample_record.json").read_text(encoding="utf-8"))
    assert call(args.api, "/health")["status"] == "ok"
    assert "/api/predict" in call(args.api, "/openapi.json")["paths"]
    with urlopen(args.api + "/docs", timeout=15) as response:
        assert response.status == 200
    overview, api = measure(lambda: call(args.base, "/api/overview"))
    active = overview["active"]
    prediction, single = measure(lambda: call(args.base, "/api/predict", sample))
    batch, bulk = measure(lambda: call(args.base, "/api/predict/batch", {"records": [sample] * 16}))
    assert len(batch) == 16
    assert all(abs(row["positive_score"] - prediction["positive_score"]) < 1e-9 for row in batch)
    assert prediction["model_version"] == active["version"]
    explanation, shap = measure(
        lambda: call(
            args.base,
            "/api/explanations/local",
            {"version": int(active["version"]), "record": sample},
        ),
        count=4,
    )
    assert explanation["additivity_residual"] < 1e-4
    uncertain = call(args.base, "/api/uncertainty/evaluate", sample)
    assert uncertain["original_class"] == prediction["predicted_class"]
    natural = call(args.base, "/api/simulation/runs?scenario=natural")[0]
    history = call(args.base, f"/api/monitoring/history?run={natural['id']}")
    assert any(row["measurement"] and row["arrival"] > row["sequence"] for row in history)
    gradual = call(args.base, "/api/simulation/runs?scenario=gradual")[0]
    drift = call(args.base, f"/api/drift/diagnostics?run={gradual['id']}&batch=21")
    assert any(row["feature"] == "age" for row in drift["features"])
    health = call(args.base, "/api/system/health")
    state = {
        "version": active["version"],
        "run": active["run_id"],
        "threshold": active["threshold"],
        "prediction_count": overview["prediction_count"],
        "score": prediction["positive_score"],
        "class": prediction["predicted_class"],
        "natural_run": natural["id"],
        "gradual_run": gradual["id"],
        "registry_versions": call(args.base, "/api/models"),
        "recent_events": call(args.base, f"/api/events?run={natural['id']}&limit=3")["items"],
        "retraining_jobs": call(args.base, "/api/retraining/jobs"),
        "shadow_sessions": call(args.base, "/api/shadow/sessions"),
    }
    if args.previous:
        assert state == json.loads(args.previous.read_text(encoding="utf-8"))["state"]
    result = {
        "state": state,
        "timing": {
            "overview": api,
            "single": single,
            "batch16": bulk,
            "shap_http": shap,
            "shap_compute_ms": explanation["duration_ms"],
        },
        "health": health,
        "restart_equivalent": bool(args.previous),
    }
    serialized = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()
