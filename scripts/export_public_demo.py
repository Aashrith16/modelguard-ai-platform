"""Export allowlisted aggregates from an isolated development dashboard."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

SCENARIOS = ("stable", "natural", "gradual", "sudden", "categorical", "quality", "delayed")
METRICS = ("f1", "average_precision", "balanced_accuracy", "precision", "recall")
FEATURE_STATS = (
    "status",
    "psi",
    "js",
    "ks",
    "p_adjusted",
    "reference_counts",
    "incoming_counts",
    "edges",
    "reference",
    "incoming",
    "reference_n",
    "incoming_n",
)


def pick(row, *keys):
    return {key: row[key] for key in keys if key in row}


def export(base):
    def get(path, **params):
        with urlopen(f"{base}/api{path}?{urlencode(params)}", timeout=90) as response:
            return json.load(response)

    def page(path):
        return get(path, limit=25)["items"]

    def safe_event(row):
        return pick(row, "run", "sequence", "kind", "created") | {"subject": ""}

    all_runs = get("/simulation/runs", limit=200)
    overview = get("/overview")
    selected = {
        run["scenario"]: run
        for run in reversed(all_runs)
        if run["status"] == "completed" and run["batches"] > 0
    }
    measured_id = overview["measurement"]["run"] if overview.get("measurement") else None
    measured = next((row for row in all_runs if row["id"] == measured_id), None)
    approved = [selected[name] for name in SCENARIOS if name in selected]
    if measured and measured["id"] not in {row["id"] for row in approved}:
        approved.append(measured)

    def capture(run):
        def batch(sequence):
            row = get("/drift/features", run=run["id"], batch=sequence)
            fields = {
                key: pick(stats, *FEATURE_STATS)
                for key, stats in row["payload"]["drift"]["features"].items()
            }
            payload = pick(
                row["payload"],
                "reference_id",
                "model_version",
                "valid",
                "received",
                "rejected",
                "prediction_failures",
                "quality",
                "latency_ms",
            )
            payload["drift"] = {"status": row["payload"]["drift"]["status"], "features": fields}
            report = get("/drift/diagnostics", run=run["id"], batch=sequence)
            diagnostic = pick(report, "scenario", "reference", "model_version")
            performance = report["performance"]
            diagnostic["performance"] = {
                "status": performance["status"],
                "metrics": pick(performance.get("metrics") or {}, *METRICS),
            }
            diagnostic["features"] = [
                pick(
                    feature,
                    "feature",
                    "summary",
                    "action",
                    "importance_rank",
                    "thresholds",
                    "contributions",
                    "distributions",
                )
                for feature in report["features"]
            ]
            return pick(row, "sequence", "scenario") | {"payload": payload}, diagnostic

        history = [
            pick(row, "sequence", "arrival", "payload")
            | {"measurement": pick(row["measurement"], *METRICS) if row["measurement"] else None}
            for row in get("/monitoring/history", run=run["id"], limit=200)
        ]
        with ThreadPoolExecutor(max_workers=4) as pool:
            entries = list(pool.map(batch, [row["sequence"] for row in history]))
        return {
            "run": run,
            "history": history,
            "batches": [row for row, _ in entries],
            "diagnostics": [row for _, row in entries],
            "events": [
                safe_event(row) for row in get("/events", run=run["id"], limit=200)["items"]
            ],
        }

    models = []
    for model in get("/models"):
        safe = pick(
            model,
            "version",
            "active",
            "status",
            "run_id",
            "created",
            "algorithm",
            "threshold",
            "features",
            "rejection_reasons",
        )
        safe["validation"] = pick(model["validation"], *METRICS)
        safe["rollback_eligible"] = False
        safe["lineage"] = {
            name: pick(window, "rows", "start", "stop", "source_range", "sha256")
            for name, window in model.get("lineage", {}).items()
            if isinstance(window, dict)
        }
        models.append(safe)

    jobs = []
    for job in get("/retraining/jobs"):
        payload = job["payload"]
        row = pick(
            payload,
            "algorithm",
            "duration_seconds",
            "champion_version",
            "candidate_version",
            "windows",
        )
        row["windows"] = {
            name: pick(window, "rows") for name, window in row.get("windows", {}).items()
        }
        if comparison := payload.get("comparison"):
            row["comparison"] = {
                "champion": pick(comparison["champion"], *METRICS),
                "candidate": pick(comparison["candidate"], *METRICS),
                "baselines": {
                    k: pick(v, *METRICS)
                    for k, v in comparison["baselines"].items()
                    if isinstance(v, dict)
                },
                **pick(comparison, "gates", "differences"),
            }
        jobs.append(pick(job, "id", "run", "sequence", "status") | {"payload": row})

    sessions = []
    for session in get("/shadow/sessions"):
        result = session["result"]
        safe = pick(
            result or {},
            "predictions",
            "labels",
            "overall_coverage",
            "agreement",
            "disagreement",
            "shadow_overhead_ms",
            "gates",
        )
        for role in ("champion", "shadow"):
            if result and role in result and isinstance(result[role], dict):
                safe[role] = pick(result[role], *METRICS)
        sessions.append(
            pick(session, "id", "candidate", "champion", "status")
            | {"result": safe if result else None}
        )

    globals_ = {}
    examples = []
    explain = json.loads(Path("reports/generated/day04_1/explainability.json").read_text())
    for entry in explain:
        global_ = entry["global"]
        globals_[global_["version"]] = pick(
            global_, "version", "method", "scale", "observations", "background", "ranking"
        )
        for local in entry["local"]:
            examples.append(
                pick(
                    local,
                    "version",
                    "method",
                    "scale",
                    "score",
                    "class",
                    "threshold",
                    "base",
                    "duration_ms",
                )
                | {
                    "contributions": [
                        pick(item, "feature", "contribution") for item in local["contributions"]
                    ],
                }
            )

    measurement = overview.get("measurement")
    if measurement:
        measurement = pick(measurement, "run", "cohort") | {
            "payload": {"cohort_metrics": pick(measurement["payload"]["cohort_metrics"], *METRICS)}
        }
    aggregate = pick(overview, "prediction_count", "latest_job")
    aggregate.update(
        active=next(model for model in models if model["active"]),
        measurement=measurement,
        lifecycle=[
            pick(r, "id", "action", "previous", "target", "status", "created", "reason")
            for r in overview["lifecycle"]
        ],
    )
    risk = get("/uncertainty/metrics")
    eligibility = {}
    for run in approved:
        evidence = get(
            "/retraining/eligibility", run=run["id"], sequence=run["batches"], manual="true"
        )
        eligibility[run["id"]] = {
            "decision": evidence["decision"],
            "evidence": pick(evidence["evidence"], "labels", "coverage", "eligible_predictions"),
        }
    return {
        "schema": 1,
        "source": "Recorded Windows development registry and replay",
        "models": models,
        "overview": aggregate,
        "events": [safe_event(row) for row in page("/events")],
        "runs": [capture(run) for run in approved],
        "jobs": jobs,
        "sessions": sessions,
        "eligibility": eligibility,
        "globals": globals_,
        "examples": examples,
        "benchmarks": get("/experiments/comparison"),
        "risk": pick(risk or {}, "version", "margin", "risk_coverage", "calibration"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18012")
    args = parser.parse_args()
    url = urlsplit(args.base)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or url.path or url.query:
        parser.error("Provide a local development API address")
    data = export(args.base)
    target = Path("frontend/src/demo/evidence.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        "Exported",
        len(data["runs"]),
        "development runs and",
        len(data["examples"]),
        "redacted SHAP explanations",
    )


if __name__ == "__main__":
    main()
