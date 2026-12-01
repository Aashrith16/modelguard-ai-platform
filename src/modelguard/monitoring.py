"""Run local monitoring against a frozen MLflow model and reference."""

import argparse
import json
import tomllib
from collections import Counter
from pathlib import Path
from time import perf_counter, sleep
from uuid import uuid4

import numpy as np
import pandas as pd

from modelguard.data import NUMERICAL, sha256
from modelguard.diagnostics import write_json
from modelguard.drift import classify, numerical_reference, quality, summaries
from modelguard.features import model_input, monitoring_data
from modelguard.modeling import metrics, probabilities
from modelguard.monitor_store import (
    database,
    encode,
    event,
    labeled,
    now,
    read_summary,
    release_label,
)
from modelguard.registry import load_version, tracking
from modelguard.replay import SCENARIOS, SYNTHETIC, batches


def frozen_model(settings, tracking_root):
    client = tracking(tracking_root)
    version = client.get_model_version(settings["name"], str(settings["version"]))
    if version.run_id != settings["run_id"]:
        raise ValueError("Registry run differs from the frozen model")
    metadata = json.loads(version.tags["modelguard.metadata"])
    if metadata["threshold"] != settings["threshold"]:
        raise ValueError("Registry threshold differs from the frozen threshold")
    return load_version(settings["name"], version.version, metadata), metadata


def reference_profile(model, frame, lineage, metadata, config):
    frame = model_input(frame, model.columns)
    scores = probabilities(model.model, frame)
    bins = config["reference"]["bins"]
    features = {}
    for name in model.columns:
        series = frame[name]
        item = (
            {"type": "numerical", **numerical_reference(series, bins)}
            if name in NUMERICAL
            else {"type": "categorical", "counts": series.value_counts().to_dict()}
        )
        item.update(missing=int(series.isna().sum()), unknown=int(series.eq("unknown").sum()))
        features[name] = item
    profile = {
        "lineage": lineage,
        "model": config["model"],
        "reference": config["reference"],
        "features": features,
        "prediction": numerical_reference(scores, bins),
        "positive_rate": float((scores >= model.threshold).mean()),
        "validation_baseline": metadata["validation"],
    }
    return {"id": sha256(encode(profile).encode()), **profile}


def load_reference(path, config):
    profile = json.loads(path.read_text(encoding="utf-8"))
    uid = profile.pop("id")
    if sha256(encode(profile).encode()) != uid:
        raise ValueError("Reference checksum mismatch")
    if profile["model"] != config["model"] or profile["reference"] != config["reference"]:
        raise ValueError("Reference configuration differs from the frozen settings")
    return {"id": uid, **profile}


class AlertState:
    def __init__(self, consecutive):
        self.minimum = consecutive
        self.streaks = {}

    def update(self, observations):
        self.streaks = {
            key: self.streaks.get(key, 0) + 1 for key, active in observations.items() if active
        }
        return {key for key, count in self.streaks.items() if count == self.minimum}


def evaluate_labels(db, run, cohort, arrival, policy, baseline, alerts):
    cohort_rows = labeled(db, run, cohort, cohort, arrival)
    total = db.execute(
        "SELECT count(*) FROM predictions WHERE run=? AND cohort=?", (run, cohort)
    ).fetchone()[0]
    window = labeled(db, run, max(1, cohort - policy["rolling_batches"] + 1), cohort, arrival)

    def calculate(rows):
        if len(rows) < policy["min_labels"]:
            return None
        y = np.array([row["target"] for row in rows])
        scores = np.array([row["score"] for row in rows])
        thresholds = {row["threshold"] for row in rows}
        threshold = (
            thresholds.pop()
            if len(thresholds) == 1
            else np.array([row["threshold"] for row in rows])
        )
        return metrics(y, scores, threshold)

    cohort_metrics = calculate(cohort_rows)
    rolling = calculate(window)
    payload = {
        "cohort": cohort,
        "arrival": arrival,
        "labels": len(cohort_rows),
        "predictions": total,
        "coverage": len(cohort_rows) / total if total else None,
        "cohort_metrics": cohort_metrics,
        "rolling_metrics": rolling,
        "rolling_label_count": len(window),
    }
    db.execute(
        "INSERT INTO performance VALUES (?, ?, ?, ?)", (run, cohort, arrival, encode(payload))
    )
    kind = "PERFORMANCE_EVALUATED" if cohort_metrics else "INSUFFICIENT_LABELS"
    event(db, run, arrival, kind, payload, str(cohort))
    current = rolling["balanced_accuracy"] if rolling else None
    degraded = current is not None and (
        baseline["balanced_accuracy"] - current >= policy["balanced_accuracy_drop"]
    )
    if alerts.update({"rolling": degraded}):
        event(db, run, arrival, "PERFORMANCE_DEGRADATION", payload, "rolling")
    return payload


def summarize_batch(db, run, sequence, items, modified, model, profile, policy, alerts):
    rejected, unseen, valid, seen = Counter(), Counter(), [], set()
    for record_id, source, row, label in items:
        reasons = quality(row, model.columns)
        if record_id in seen:
            reasons.append("duplicate_record_id")
        seen.add(record_id)
        if reasons:
            rejected.update(reasons)
        else:
            valid.append((record_id, source, row, label))
            for name, value in row.items():
                ref = profile["features"][name]
                if ref["type"] == "categorical" and value not in ref["counts"]:
                    unseen[name] += 1
    frame = pd.DataFrame([row for _, _, row, _ in valid], columns=model.columns)
    started = perf_counter()
    failure = None
    try:
        scores = probabilities(model.model, frame) if valid else np.array([])
    except ValueError as exc:
        scores = np.array([])
        failure = str(exc)
    latency_ms = (perf_counter() - started) * 1000
    drift = (
        classify(frame, scores, profile, policy)
        if failure is None
        else {"status": "prediction_failed", "features": {}, "prediction": None}
    )
    classes = (scores >= model.threshold).astype(int)
    rejected_count = len(items) - len(valid)
    rejection_rate = rejected_count / len(items)
    quality_status = (
        "failure"
        if rejection_rate >= policy["quality_failure"]
        else ("warning" if rejected_count or unseen else "stable")
    )
    if len(scores):
        score_summary = {
            **summaries(scores),
            "positive_rate": float(classes.mean()),
            "class_counts": {"0": int(len(classes) - classes.sum()), "1": int(classes.sum())},
        }
    else:
        score_summary = None
    payload = {
        "model_version": str(model.version),
        "reference_id": profile["id"],
        "received": len(items),
        "valid": len(valid),
        "rejected": rejected_count,
        "quality": quality_status,
        "rejection_rate": rejection_rate,
        "reasons": dict(rejected),
        "unseen": dict(unseen),
        "modified": modified,
        "prediction": score_summary,
        "latency_ms": latency_ms if valid else None,
        "prediction_failures": len(valid) - len(scores),
        "prediction_error": failure,
        "drift": drift,
    }
    event(db, run, sequence, "BATCH_RECEIVED", {"records": len(items)})
    db.execute("INSERT INTO batches VALUES (?, ?, ?)", (run, sequence, encode(payload)))
    event(db, run, sequence, "BATCH_PROCESSED", {"predictions": len(scores)})
    if quality_status != "stable":
        event(
            db,
            run,
            sequence,
            f"DATA_QUALITY_{quality_status.upper()}",
            {"reasons": dict(rejected), "unseen": dict(unseen), "rate": rejection_rate},
        )
    observations = {key: value["status"] == "drift" for key, value in drift["features"].items()}
    observations["@prediction"] = bool(
        drift["prediction"] and drift["prediction"]["status"] == "drift"
    )
    for key in alerts.update(observations):
        if key == "@prediction":
            event(db, run, sequence, "PREDICTION_DRIFT_DETECTED", drift["prediction"])
        else:
            event(db, run, sequence, "FEATURE_DRIFT_DETECTED", drift["features"][key], key)
    warnings = {key: item for key, item in drift["features"].items() if item["status"] == "warning"}
    if warnings:
        event(db, run, sequence, "FEATURE_DRIFT_WARNING", warnings)
    pending = []
    if failure is None:
        for (record_id, source, row, label), score, cls in zip(valid, scores, classes, strict=True):
            db.execute(
                "INSERT INTO predictions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run,
                    record_id,
                    sequence,
                    source,
                    float(score),
                    int(cls),
                    model.threshold,
                    encode(row),
                ),
            )
            if label is not None:
                pending.append((record_id, label))
    return payload, pending


def run_simulation(
    db,
    model,
    profile,
    frame,
    lineage,
    scenario,
    config,
    stop=None,
    *,
    adapt=None,
    observe=None,
    finish=None,
    label_source=None,
):
    started = perf_counter()
    run = uuid4().hex
    original_reference = profile["id"]
    settings, policy = config["simulation"], config["policy"]
    delay = settings["delay"]
    alerts, perf_alerts = AlertState(policy["sustained"]), AlertState(policy["sustained"])
    db.execute("INSERT OR IGNORE INTO profiles VALUES (?, ?)", (profile["id"], encode(profile)))
    db.execute(
        "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
        (
            run,
            profile["id"],
            str(model.version),
            scenario,
            "running",
            now(),
            encode({"config": config, "lineage": lineage, "adaptive": adapt is not None}),
        ),
    )
    db.commit()
    pending, results, performance, baselines = {}, [], [], {}
    released = 0

    def arrive(cohort, arrival):
        nonlocal released
        records = pending.pop(cohort, [])
        if label_source is not None:
            predictions = db.execute(
                "SELECT record FROM predictions WHERE run=? AND cohort=? ORDER BY record",
                (run, cohort),
            ).fetchall()
            records = [(row["record"], int(label_source(row["record"]))) for row in predictions]
        count = sum(release_label(db, run, key, arrival, label, delay) for key, label in records)
        released += count
        if count:
            event(db, run, arrival, "LABELS_RECEIVED", {"count": count, "cohort": cohort})
        performance.append(
            evaluate_labels(db, run, cohort, arrival, policy, baselines[cohort], perf_alerts)
        )

    status = "completed"
    try:
        for sequence, items, modified in batches(
            frame,
            model.columns,
            lineage,
            scenario,
            settings,
            external_labels=label_source is not None,
        ):
            if stop is not None and stop():
                status = "stopped"
                break
            with db:
                batch, labels = summarize_batch(
                    db, run, sequence, items, modified, model, profile, policy, alerts
                )
                results.append(batch)
                pending[sequence] = labels
                baselines[sequence] = profile["validation_baseline"]
            if observe is not None:
                observe(run, sequence, model)
            # The inference transaction commits before any labels are eligible.
            if sequence > delay:
                with db:
                    arrive(sequence - delay, sequence)
            if adapt is not None:
                next_model, next_profile = adapt(run, sequence, model, profile)
                if next_model.version != model.version:
                    alerts.streaks.pop("@prediction", None)
                    perf_alerts.streaks.clear()
                model, profile = next_model, next_profile
            if settings["pause_seconds"]:
                sleep(settings["pause_seconds"])
    except KeyboardInterrupt:
        status = "stopped"
    except Exception:
        with db:
            db.execute("UPDATE runs SET status='failed' WHERE id=?", (run,))
        raise
    if status == "completed" and settings["flush_labels"]:
        for cohort in sorted(pending):
            with db:
                arrive(cohort, cohort + delay)
    if finish is not None:
        finish(run, len(results))

    with db:
        counts = Counter(
            row["kind"] for row in db.execute("SELECT kind FROM events WHERE run=?", (run,))
        )
        detections = db.execute(
            "SELECT sequence, subject FROM events WHERE run=? AND kind='FEATURE_DRIFT_DETECTED'",
            (run,),
        ).fetchall()
        predicted = db.execute("SELECT count(*) FROM predictions WHERE run=?", (run,)).fetchone()[0]
        expected = {"gradual": "age", "sudden": "age", "categorical": "job"}.get(scenario)
        onset = settings["onset_batch"]
        first = min(
            (
                row["sequence"]
                for row in detections
                if row["subject"] == expected and row["sequence"] >= onset
            ),
            default=None,
        )
        latencies = [row["latency_ms"] for row in results if row["latency_ms"] is not None]
        peaks = {}
        for row in results:
            for name, feature in row["drift"]["features"].items():
                value = feature.get("psi", feature.get("js"))
                peaks[name] = max(peaks.get(name, 0), value)
        prediction_peaks = [
            row["drift"]["prediction"]["psi"] for row in results if row["drift"]["prediction"]
        ]
        summary = {
            "scenario": scenario,
            "synthetic": scenario in SYNTHETIC,
            "model": str(model.version),
            "reference": original_reference,
            "final_reference": profile["id"],
            "lineage": lineage,
            "settings": settings,
            "batches": len(results),
            "total_batches": (len(frame) + settings["batch_size"] - 1) // settings["batch_size"],
            "received": sum(row["received"] for row in results),
            "valid": sum(row["valid"] for row in results),
            "rejected": sum(row["rejected"] for row in results),
            "prediction_failures": sum(row["prediction_failures"] for row in results),
            "predictions": predicted,
            "labels": released,
            "pending": sum(map(len, pending.values())),
            "coverage": released / predicted if predicted else None,
            "event_counts": dict(counts),
            "drifted": sorted({row["subject"] for row in detections}),
            "feature_peaks": peaks,
            "score_psi_peak": max(prediction_peaks, default=None),
            "detection_delay": first - onset if first is not None else None,
            "pre_onset_target_alerts": (
                sum(row["subject"] == expected and row["sequence"] < onset for row in detections)
                if expected
                else None
            ),
            "performance": [row for row in performance if row["rolling_metrics"]],
            "median_batch_prediction_ms": float(np.median(latencies)) if latencies else None,
            "p95_batch_prediction_ms": float(np.percentile(latencies, 95)) if latencies else None,
            "duration_seconds": perf_counter() - started,
        }
        db.execute("UPDATE runs SET status=?, summary=? WHERE id=?", (status, encode(summary), run))
        event(
            db,
            run,
            len(results) + delay + 1,
            f"SIMULATION_{status.upper()}",
            {"batches": len(results), "pending": summary["pending"]},
        )
    return {"run_id": run, "status": status, **summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("reference", "run", "summary", "report"))
    parser.add_argument("--scenario", choices=SCENARIOS, default="natural")
    parser.add_argument("--config", type=Path, default=Path("configs/monitoring.toml"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--tracking", type=Path, default=Path("artifacts/day02"))
    parser.add_argument("--db", type=Path, default=Path("artifacts/day03/monitoring.db"))
    parser.add_argument("--output", type=Path, default=Path("reports/generated/day03"))
    parser.add_argument("--run-id")
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--delay", type=int)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    ref_path = args.output / "reference.json"
    with args.config.open("rb") as stream:
        config = tomllib.load(stream)
    if args.command in {"summary", "report"}:
        with database(args.db) as db:
            if args.command == "summary":
                print(encode(read_summary(db, args.run_id)))
            else:
                rows = read_summary(db, args.run_id)
                write_json(args.output / "monitoring-report.json", rows)
                print(
                    encode(
                        {"runs": len(rows), "report": str(args.output / "monitoring-report.json")}
                    )
                )
        return
    model, metadata = frozen_model(config["model"], args.tracking)
    if args.command == "reference":
        train, lineage = monitoring_data(args.data, "train")
        profile = reference_profile(model, train, lineage, metadata, config)
        write_json(ref_path, profile)
        print(encode({"profile": profile["id"], "positive_rate": profile["positive_rate"]}))
        return
    profile = load_reference(ref_path, config)
    if args.batch_size is not None:
        config["simulation"]["batch_size"] = args.batch_size
    if args.scenario == "delayed":
        config["simulation"]["delay"] += 2
        config["simulation"]["label_availability"] *= 0.8
        config["simulation"]["flush_labels"] = False
    if args.delay is not None:
        config["simulation"]["delay"] = args.delay
    if config["simulation"]["delay"] < 0 or config["simulation"]["batch_size"] <= 0:
        parser.error("Delay must be nonnegative and batch size must be positive")
    partition = "train" if args.scenario == "stable" else "replay"
    frame, lineage = monitoring_data(args.data, partition)
    with database(args.db) as db:
        result = run_simulation(db, model, profile, frame, lineage, args.scenario, config)
    print(encode({key: value for key, value in result.items() if key != "performance"}))


if __name__ == "__main__":
    main()
