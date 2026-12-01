"""Execute the committed Day 7 protocol against a protected local dataset."""

import argparse
import csv
import io
import json
import sqlite3
import subprocess
import tomllib
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from modelguard.adaptive import ProspectiveGate, attempt
from modelguard.adaptive_store import initialize
from modelguard.data import partition_path, sha256
from modelguard.features import CONSERVATIVE, monitoring_data
from modelguard.lifecycle import Lifecycle
from modelguard.modeling import metrics, probabilities
from modelguard.monitor_store import database, encode, now
from modelguard.monitoring import frozen_model, load_reference, run_simulation
from modelguard.shadow import initialize_shadow

LOCK = Path("configs/final_evaluation.json")
PROTOCOL = Path("docs/FINAL_EVALUATION_PROTOCOL.md")
DATA = Path("data")
REGISTRY = Path("artifacts/day02")
REFERENCE = Path("reports/generated/day03/reference.json")


def git(*args):
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={Path.cwd().as_posix()}", *args], text=True
    ).strip()


def write_json(path, value):
    path.write_text(encode(value) + "\n", encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def freeze_check(commit):
    if commit != git("rev-parse", commit):
        raise ValueError("Provide the full protocol commit hash")
    git("merge-base", "--is-ancestor", commit, "HEAD")
    if git(
        "diff",
        "--name-only",
        commit,
        "--",
        str(PROTOCOL),
        "configs",
        "src",
        "scripts",
        "runtime-requirements.txt",
        "development-requirements.txt",
        "pyproject.toml",
    ):
        raise ValueError("Evaluation code or configuration differs from the frozen commit")
    git("cat-file", "-e", f"{commit}:{LOCK.as_posix()}")
    git("cat-file", "-e", f"{commit}:{PROTOCOL.as_posix()}")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    for filename, expected in lock["sha256"].items():
        if sha256(Path(filename).read_bytes()) != expected:
            raise ValueError(f"Frozen artifact differs: {filename}")
    return lock


def config(name):
    with Path(f"configs/{name}.toml").open("rb") as stream:
        return tomllib.load(stream)


def copy_registry(destination):
    destination.mkdir()
    with (
        sqlite3.connect(
            (REGISTRY / "tracking.db").resolve().as_uri() + "?mode=ro", uri=True
        ) as src,
        sqlite3.connect(destination / "tracking.db") as copy,
    ):
        src.backup(copy)


def load_holdout(lock, log):
    metadata = json.loads((DATA / "manifests/partitions.json").read_text(encoding="utf-8"))
    partition = metadata["partitions"]["final_holdout"]
    raw = partition_path(DATA, "final_holdout", final_evaluation=True).read_bytes()
    digest = sha256(raw)
    if digest != lock["holdout_sha256"] or digest != partition["sha256"]:
        raise ValueError("Holdout checksum mismatch")
    frame = pd.read_csv(
        io.BytesIO(raw), sep=";", usecols=[*CONSERVATIVE, "y"], keep_default_na=False
    )
    target = frame.pop("y")
    if len(frame) != partition["rows"] or target.value_counts().to_dict() != partition["targets"]:
        raise ValueError("Holdout count or target integrity mismatch")
    log("verified_holdout", sha256=digest, rows=len(frame))
    return (
        frame.loc[:, list(CONSERVATIVE)],
        target.eq("yes").to_numpy(dtype=int),
        {
            "partition": "final_holdout",
            "source": metadata["source"],
            **partition,
        },
    )


def simulate(path, champion, profile, data, lineage, label_source, monitor, adaptive=None):
    with database(path) as db:
        initialize(db)
        initialize_shadow(db)
        hooks = {}
        if adaptive:
            life, train, retrain, shadow = adaptive
            lifecycle = Lifecycle(
                db, life, monitor["model"]["name"], path.with_suffix(".lifecycle-lock.db")
            )
            lifecycle.bootstrap(champion, profile)
            gate = ProspectiveGate(db, lifecycle, train, profile, shadow)

            def decide(run, sequence, model, reference):
                return gate.decide(run, sequence, model, reference) or attempt(
                    db,
                    lifecycle,
                    model,
                    reference,
                    profile,
                    train,
                    path.parent / "tracking",
                    retrain,
                    run,
                    sequence,
                )

            hooks = {"adapt": decide, "observe": gate.observe, "finish": gate.finish}
        result = run_simulation(
            db,
            champion,
            profile,
            data,
            lineage,
            "natural",
            monitor,
            label_source=label_source,
            **hooks,
        )
        rows = pd.read_sql_query(
            """SELECT p.record,p.source_row,p.cohort,p.score,p.class,p.threshold,
                      l.target,l.arrival,json_extract(b.payload,'$.model_version') AS version
               FROM predictions p JOIN labels l USING(run,record)
               JOIN batches b ON b.run=p.run AND b.sequence=p.cohort
               WHERE p.run=? ORDER BY p.record""",
            db,
            params=(result["run_id"],),
        )
        drift = [
            dict(row)
            for row in db.execute(
                "SELECT sequence,kind,subject FROM events WHERE kind LIKE '%DRIFT_DETECTED' "
                "ORDER BY sequence,kind,subject"
            )
        ]
        jobs = []
        for row in db.execute(
            "SELECT sequence,status,payload FROM retraining_jobs ORDER BY sequence"
        ):
            payload = json.loads(row["payload"])
            if any(w["max_arrival"] > row["sequence"] for w in payload.get("lineage", {}).values()):
                raise ValueError("Candidate lineage includes unreleased labels")
            jobs.append(
                {
                    "sequence": row["sequence"],
                    "status": row["status"],
                    "candidate_version": payload.get("candidate_version"),
                    "duration_seconds": payload.get("duration_seconds"),
                    "gates": payload.get("comparison", {}).get("gates"),
                }
            )
        lifecycle = {
            "jobs": jobs,
            "job_statuses": dict(Counter(job["status"] for job in jobs)),
            "decisions": dict(
                Counter(row[0] for row in db.execute("SELECT decision FROM retraining_decisions"))
            ),
            "shadow": [
                dict(r)
                for r in db.execute(
                    "SELECT candidate,start,status FROM shadow_sessions ORDER BY start"
                )
            ],
            "operations": [
                dict(r)
                for r in db.execute(
                    "SELECT sequence,action,previous,target,status FROM lifecycle_operations "
                    "ORDER BY sequence"
                )
            ],
            "final_version": str(lifecycle.active()[0].version)
            if adaptive
            else str(champion.version),
        }
    if (
        result["status"] != "completed"
        or result["received"] != len(data)
        or result["prediction_failures"]
        or len(rows) != len(data) - result["rejected"]
        or result["predictions"] != len(rows)
    ):
        raise ValueError("Incomplete matched evaluation population")
    if not (rows.arrival == rows.cohort + monitor["simulation"]["delay"]).all():
        raise ValueError("Unexpected label release schedule")
    return result, rows, drift, lifecycle


def paired_metrics(window, static, adaptive):
    if not len(static):
        return {"window": window, "samples": 0}
    result = {"window": window, "samples": len(static), "label_coverage": 1.0}
    for side, rows in (("static", static), ("adaptive", adaptive)):
        for name, value in metrics(rows.target, rows.score, rows.threshold).items():
            if name not in {"samples", "threshold", "confusion_matrix"}:
                result[f"{side}_{name}"] = value
    for key in ("f1", "average_precision"):
        first, second = result[f"static_{key}"], result[f"adaptive_{key}"]
        delta = second - first if first is not None and second is not None else None
        result[f"{key}_difference"] = delta
        result[f"{key}_relative_change"] = delta / first if delta is not None and first else None
    return result


def frozen_metrics(champion, version2, frame, labels, latency_samples):
    results, scores = [], {}
    for model in (champion, version2):
        score = probabilities(model.model, frame)
        model.predict(frame.iloc[0].to_dict())
        samples = [
            model.predict(frame.iloc[index].to_dict())["latency_ms"]
            for index in np.linspace(0, len(frame) - 1, latency_samples, dtype=int)
        ]
        name = f"Version {model.version}"
        scores[name] = score
        results.append(
            {
                "model": name,
                **metrics(labels, score, model.threshold),
                "median_latency_ms": float(np.median(samples)),
                "p95_latency_ms": float(np.percentile(samples, 95)),
            }
        )
    for name, value in (("Development majority negative", 0.0), ("Always positive", 1.0)):
        score = np.full(len(frame), value)
        results.append(
            {
                "model": name,
                **metrics(labels, score, 0.5),
                "median_latency_ms": None,
                "p95_latency_ms": None,
            }
        )
    return results, scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol-commit", required=True)
    parser.add_argument("--authorize-final-holdout", action="store_true", required=True)
    parser.add_argument("--state", type=Path, default=Path("artifacts/day07/final"))
    parser.add_argument("--output", type=Path, default=Path("reports/generated/day07"))
    args = parser.parse_args()
    lock = freeze_check(args.protocol_commit)
    args.state.mkdir(parents=True)
    args.output.mkdir(parents=True)

    def log(event, **details):
        with (args.state / "access.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(encode({"time_utc": now(), "event": event, **details}) + "\n")

    tracking_path = args.state / "tracking"
    copy_registry(tracking_path)
    monitor, retrain, enhancement = map(config, ("monitoring", "retraining", "enhancements"))
    retrain["experiment"] = lock["adaptive_experiment"]
    train, _ = monitoring_data(DATA, "train")
    champion, _ = frozen_model(monitor["model"], tracking_path)
    profile = load_reference(REFERENCE, monitor)
    from modelguard.registry import tracking

    client = tracking(tracking_path)
    alias = client.get_model_version_by_alias(monitor["model"]["name"], "champion")
    version2_config = {**monitor["model"], **lock["version2"]}
    version2, metadata = frozen_model(version2_config, tracking_path)
    artifact1 = client.get_model_version(monitor["model"]["name"], "1")
    artifact2 = client.get_model_version(monitor["model"]["name"], "2")
    if (
        str(alias.version) != "1"
        or (artifact1.source, artifact2.source) != tuple(lock["model_uris"])
        or profile["id"] != lock["reference_id"]
        or any(w["source_range"][1] >= lock["holdout_start"] for w in metadata["lineage"].values())
        or client.get_experiment_by_name(retrain["experiment"]) is not None
    ):
        raise ValueError("Starting model, reference, or approved development lineage differs")
    log("authorized_read", protocol_commit=args.protocol_commit)
    frame, target, lineage = load_holdout(lock, log)
    with threadpool_limits(limits=retrain["threads"]):
        static, a, drift_static, _ = simulate(
            args.state / "static.db", champion, profile, frame, lineage, target.__getitem__, monitor
        )
        adaptive, b, drift_adaptive, lifecycle = simulate(
            args.state / "adaptive.db",
            champion,
            profile,
            frame,
            lineage,
            target.__getitem__,
            monitor,
            (client, train, retrain, enhancement["shadow"]),
        )
        log("prequential_complete", static=static["run_id"], adaptive=adaptive["run_id"])
        frozen, model_scores = frozen_metrics(
            champion, version2, frame, target, lock["latency_samples"]
        )
    if not a[["record", "source_row", "cohort", "target", "arrival"]].equals(
        b[["record", "source_row", "cohort", "target", "arrival"]]
    ):
        raise ValueError("Matched record identities or ground truth differ")
    if not np.allclose(a.score, model_scores["Version 1"][a.record], rtol=0, atol=1e-12):
        raise ValueError("The static replay diverged from the frozen model")
    switched = b.version.astype(str) != str(champion.version)
    pooled = paired_metrics("pooled", a, b)
    windows = [pooled, paired_metrics("initial", a[~switched], b[~switched])]
    if switched.any():
        windows.append(paired_metrics("post_switch", a[switched], b[switched]))
    cohorts = [
        paired_metrics(str(cohort), a[a.cohort == cohort], b[b.cohort == cohort])
        for cohort in a.cohort.unique()
    ]
    counts = Counter(
        "undefined"
        if (delta := row["f1_difference"]) is None
        else "improved"
        if delta > 0
        else "deteriorated"
        if delta < 0
        else "unchanged"
        for row in cohorts
    )
    benchmark = {
        "protocol_commit": args.protocol_commit,
        "rows": len(frame),
        "matched_rows": len(a),
        "quality_rejected_per_system": {
            "static": static["rejected"],
            "adaptive": adaptive["rejected"],
        },
        "sha256": lineage["sha256"],
        "frozen": frozen,
        "random_ranking_average_precision": float(target.mean()),
        "windows": windows,
        "cohorts": cohorts,
        "cohort_f1_outcomes": dict(counts),
        "versions_by_cohort": {
            str(i): str(v) for i, v in b.groupby("cohort").version.first().items()
        },
        "prediction_latency": {
            name: {
                k: result[k]
                for k in (
                    "median_batch_prediction_ms",
                    "p95_batch_prediction_ms",
                    "duration_seconds",
                )
            }
            for name, result in (("static", static), ("adaptive", adaptive))
        },
        "drift": {"static": drift_static, "adaptive": drift_adaptive},
        "lifecycle": lifecycle,
    }
    write_json(args.output / "final_evaluation.json", benchmark)
    write_json(
        args.output / "final_metrics_summary.json",
        {
            k: benchmark[k]
            for k in (
                "protocol_commit",
                "rows",
                "frozen",
                "windows",
                "cohort_f1_outcomes",
                "prediction_latency",
                "random_ranking_average_precision",
            )
        },
    )
    write_json(args.output / "lifecycle_summary.json", lifecycle)
    write_json(
        args.output / "prediction_comparison_summary.json",
        {
            "matched": len(a),
            "received": len(frame),
            "prediction_coverage": len(a) / len(frame),
            "quality_rejected_per_system": benchmark["quality_rejected_per_system"],
            "different_classes": int((a["class"] != b["class"]).sum()),
            "different_scores": int((~np.isclose(a.score, b.score, atol=1e-12, rtol=0)).sum()),
            "versions_by_cohort": benchmark["versions_by_cohort"],
            "label_timing_verified": True,
            "label_coverage": 1.0,
        },
    )
    write_csv(args.output / "frozen_model_comparison.csv", frozen)
    write_csv(args.output / "adaptive_comparison.csv", windows)
    write_csv(args.output / "cohort_metrics.csv", cohorts)
    from final_evaluation_charts import charts

    charts(args.output, benchmark, target, model_scores, b.target, b.score)
    log("completed", rows=len(a), final_version=lifecycle["final_version"])
    print(encode({"rows": len(a), "windows": windows, "lifecycle": lifecycle}))


if __name__ == "__main__":
    main()
