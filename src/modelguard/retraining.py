"""Point-in-time candidate selection and champion–challenger evaluation."""

import json
from dataclasses import dataclass
from time import perf_counter

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from modelguard.data import sha256
from modelguard.drift import quality
from modelguard.features import CONSERVATIVE
from modelguard.modeling import build_model, fit, latency, metrics, probabilities
from modelguard.monitor_store import encode

TRIGGERS = ("FEATURE_DRIFT_DETECTED", "PREDICTION_DRIFT_DETECTED", "PERFORMANCE_DEGRADATION")
APPROVED_SCENARIOS = ("natural", "delayed")


@dataclass(frozen=True)
class Selection:
    decision: str
    evidence: dict
    windows: dict | None = None


def eligible_rows(db, run, sequence):
    origin = db.execute("SELECT scenario, config FROM runs WHERE id=?", (run,)).fetchone()
    if not origin or origin["scenario"] not in APPROVED_SCENARIOS:
        return []
    if json.loads(origin["config"]).get("adaptive") is not True:
        return []
    rows = db.execute(
        """SELECT p.record,p.source_row,p.cohort,p.features,l.target,l.arrival
        FROM predictions p JOIN labels l USING(run,record)
        JOIN batches b ON b.run=p.run AND b.sequence=p.cohort
        WHERE p.run=? AND l.arrival<=? AND p.cohort<=?
        AND l.arrival>=p.cohort+json_extract(
            (SELECT config FROM runs WHERE id=p.run), '$.config.simulation.delay')
        AND json_extract(b.payload,'$.quality') IN ('stable','warning')
        ORDER BY p.source_row,p.record""",
        (run, sequence, sequence),
    )
    unique = {}
    for row in rows:
        record = dict(row)
        record["features"] = json.loads(record["features"])
        if not quality(record["features"], CONSERVATIVE) and record["target"] in (0, 1):
            unique.setdefault(record["source_row"], record)
    return list(unique.values())


def window_manifest(rows):
    return {
        "rows": len(rows),
        "positive": sum(row["target"] for row in rows),
        "negative": sum(not row["target"] for row in rows),
        "source_range": [rows[0]["source_row"], rows[-1]["source_row"]],
        "source_rows": [row["source_row"] for row in rows],
        "max_arrival": max(row["arrival"] for row in rows),
        "sha256": sha256(encode(rows).encode()),
    }


def assess(db, run, sequence, config, manual=False):
    policy = config["policy"]
    latest = db.execute(
        "SELECT payload FROM batches WHERE run=? AND sequence=?", (run, sequence)
    ).fetchone()
    if latest is None:
        return Selection("UNKNOWN_BATCH", {})
    alarms = [
        dict(row)
        for row in db.execute(
            """SELECT sequence,kind,subject,payload FROM events
        WHERE run=? AND sequence BETWEEN ? AND ? AND kind IN (?,?,?)
        ORDER BY sequence,kind,subject""",
            (run, sequence - policy["alert_lookback"] + 1, sequence, *TRIGGERS),
        )
    ]
    evidence = {"alerts": alarms, "manual": manual}
    if json.loads(latest["payload"])["quality"] == "failure":
        return Selection("DATA_QUALITY_FAILURE", evidence)
    if not manual and not alarms:
        return Selection("NO_QUALIFYING_ALERT", evidence)
    if db.execute(
        "SELECT 1 FROM retraining_jobs WHERE run=? AND sequence=?", (run, sequence)
    ).fetchone():
        return Selection("DUPLICATE_REQUEST", evidence)
    attempt_count, last = db.execute(
        "SELECT count(*),max(sequence) FROM retraining_jobs WHERE run=?", (run,)
    ).fetchone()
    running = db.execute(
        "SELECT count(*) FROM retraining_jobs WHERE status IN ('TRAINING','VALIDATING')"
    ).fetchone()[0]
    if running >= policy["max_concurrent_jobs"]:
        return Selection("TRAINING_ALREADY_RUNNING", evidence)
    if (
        attempt_count >= policy["max_attempts"]
        or not 0 < config["threads"] <= policy["max_threads"]
    ):
        return Selection("RESOURCE_LIMIT_REACHED", evidence)
    if last is not None and sequence - last < policy["cooldown"]:
        return Selection("COOLDOWN_ACTIVE", evidence)
    rows = eligible_rows(db, run, sequence)
    total = db.execute(
        """SELECT count(*) FROM predictions p JOIN batches b ON b.run=p.run
        AND b.sequence=p.cohort JOIN runs r ON r.id=p.run
        WHERE p.run=? AND p.cohort+json_extract(r.config,'$.config.simulation.delay')<=?
        AND json_extract(b.payload,'$.quality') IN ('stable','warning')""",
        (run, sequence),
    ).fetchone()[0]
    coverage = len(rows) / total if total else 0
    evidence.update(labels=len(rows), eligible_predictions=total, coverage=coverage)
    if len(rows) < policy["min_labels"] or coverage < policy["min_coverage"]:
        return Selection("INSUFFICIENT_LABELS", evidence)
    calibration, evaluation = policy["calibration_rows"], policy["evaluation_rows"]
    fit_end = len(rows) - calibration - evaluation
    if fit_end < policy["min_training_rows"]:
        return Selection("INSUFFICIENT_EVALUATION_DATA", evidence)
    windows = {
        "train": rows[max(0, fit_end - policy["max_training_rows"]) : fit_end],
        "calibration": rows[fit_end:-evaluation],
        "evaluation": rows[-evaluation:],
    }
    evidence["windows"] = {name: window_manifest(window) for name, window in windows.items()}
    if any(
        min(window["positive"], window["negative"]) < policy["min_class"]
        for window in evidence["windows"].values()
    ):
        return Selection("INSUFFICIENT_CLASS_SUPPORT", evidence)
    return Selection("ELIGIBLE", evidence, windows)


def as_arrays(rows):
    return (
        pd.DataFrame([row["features"] for row in rows], columns=CONSERVATIVE),
        np.array([row["target"] for row in rows]),
    )


def promotion_gates(champion, candidate, baseline, timings, config):
    gate = config["gates"]
    c, h = candidate, champion
    ap = c["average_precision"]
    prevalence = c["positive_prevalence"]
    support = config["policy"]["min_class"]
    return {
        "sample_size": c["samples"] >= config["policy"]["evaluation_rows"],
        "class_support": min(
            c["confusion_matrix"][0][0] + c["confusion_matrix"][0][1],
            c["confusion_matrix"][1][0] + c["confusion_matrix"][1][1],
        )
        >= support,
        "average_precision_gain": ap is not None
        and h["average_precision"] is not None
        and ap - h["average_precision"] >= gate["ap_gain"],
        "ranking_floor": ap is not None and ap - prevalence >= gate["ap_over_prevalence"],
        "balanced_accuracy": c["balanced_accuracy"] is not None
        and h["balanced_accuracy"] is not None
        and c["balanced_accuracy"] >= gate["min_balanced_accuracy"]
        and c["balanced_accuracy"] - h["balanced_accuracy"] >= gate["balanced_gain"],
        "f1_baselines": c["f1"] is not None and c["f1"] >= max(h["f1"], baseline["f1"]),
        "precision": c["precision"] is not None
        and c["precision"] >= prevalence + gate["precision_over_prevalence"],
        "recall": c["recall"] is not None and c["recall"] >= gate["min_recall"],
        "nondegenerate": gate["min_positive_rate"]
        <= c["positive_prediction_rate"]
        <= gate["max_positive_rate"],
        "latency": timings["single"]["p95_ms"] <= gate["max_single_p95_ms"],
    }


def train_candidate(champion, windows, config):
    algorithm = config["algorithm"]
    train, y_train = as_arrays(windows["train"])
    calibration, y_calibration = as_arrays(windows["calibration"])
    evaluation, y = as_arrays(windows["evaluation"])
    timing = {"batch_size": 256, "latency_repeats": 10}
    with threadpool_limits(limits=config["threads"]):
        model = build_model(algorithm, CONSERVATIVE, config[algorithm], config, y_train)
        started = perf_counter()
        fit(model, train, y_train)
        duration = perf_counter() - started
        scores = probabilities(model, calibration)
        options = [metrics(y_calibration, scores, t) for t in config["policy"]["trial_thresholds"]]
        chosen = max(
            options,
            key=lambda row: (
                row["balanced_accuracy"],
                row["f1"],
                -(abs(row["positive_prediction_rate"] - y_calibration.mean())),
            ),
        )
        threshold = chosen["threshold"]
        candidate = metrics(y, probabilities(model, evaluation), threshold)
        active = metrics(y, probabilities(champion.model, evaluation), champion.threshold)
        timings = latency(model, evaluation, timing)
        champion_timings = latency(champion.model, evaluation, timing)
    baselines = {
        "majority": metrics(y, np.full(len(y), int(y.mean() >= 0.5)), 0.5),
        "always_positive": metrics(y, np.ones(len(y)), 0.5),
        "random_ranking_average_precision": float(y.mean()),
    }
    gates = promotion_gates(active, candidate, baselines["always_positive"], timings, config)
    comparison = {
        "algorithm": algorithm,
        "training_seconds": duration,
        "calibration_metrics": chosen,
        "champion": active,
        "candidate": candidate,
        "baselines": baselines,
        "latency": timings,
        "champion_latency": champion_timings,
        "gates": gates,
        "differences": {
            key: candidate[key] - active[key]
            for key in ("f1", "balanced_accuracy", "average_precision", "roc_auc", "brier")
            if candidate[key] is not None and active[key] is not None
        },
    }
    return model, threshold, comparison, evaluation
