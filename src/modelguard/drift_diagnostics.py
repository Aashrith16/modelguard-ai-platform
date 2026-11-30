"""Reproduce evidence behind persisted monitoring alerts without causal inference."""

import json
from hashlib import sha256

import numpy as np

from modelguard.drift import SMOOTHING


def numerical_contributions(result):
    ref, inc = (
        np.array(result[name], dtype=float) for name in ("reference_counts", "incoming_counts")
    )
    p, q = (
        (counts + SMOOTHING) / (counts.sum() + SMOOTHING * len(counts)) for counts in (ref, inc)
    )
    edges = [None, *result["edges"], None]
    return sorted(
        [
            {
                "bin": [edges[i], edges[i + 1]],
                "reference_n": int(ref[i]),
                "incoming_n": int(inc[i]),
                "change_pp": float((inc[i] / inc.sum() - ref[i] / ref.sum()) * 100),
                "psi": float((q[i] - p[i]) * np.log(q[i] / p[i])),
            }
            for i in range(len(p))
        ],
        key=lambda part: -part["psi"],
    )


def categorical_contributions(result):
    ref, inc = result["reference"], result["incoming"]
    changes = []
    for key in sorted(ref.keys() | inc.keys()):
        r, n = ref.get(key, 0), inc.get(key, 0)
        p, q = r / result["reference_n"], n / result["incoming_n"]
        mid = (p + q) / 2
        js = ((p * np.log2(p / mid) if p else 0) + (q * np.log2(q / mid) if q else 0)) / 2
        changes.append(
            {
                "category": key,
                "reference_n": r,
                "incoming_n": n,
                "change_n": n - r,
                "change_pp": (q - p) * 100,
                "js": float(js),
                "unseen": r == 0,
                "absent": n == 0,
            }
        )
    return sorted(changes, key=lambda part: -part["js"])


def diagnose(db, run, batch, *, as_of=None, importance=None):
    row = db.execute(
        """SELECT b.payload,r.model_version,r.reference,r.scenario,r.config
        FROM batches b JOIN runs r ON r.id=b.run WHERE b.run=? AND b.sequence=?""",
        (run, batch),
    ).fetchone()
    if row is None:
        raise ValueError("Unknown monitoring run and batch")
    if as_of is None:
        as_of = batch
    if as_of < batch:
        raise ValueError("The batch has not occurred at the requested sequence")
    batch_data, config = json.loads(row["payload"]), json.loads(row["config"])
    version = batch_data.get("model_version", row["model_version"])
    ref_id = batch_data.get("reference_id", row["reference"])
    profile_row = db.execute("SELECT payload FROM profiles WHERE id=?", (ref_id,)).fetchone()
    profile = json.loads(profile_row["payload"])
    policy = config["config"]["policy"]
    importance_report = importance or {}
    model_ranks = (
        {
            item["feature"]: index
            for index, item in enumerate(importance_report.get("ranking", []), 1)
        }
        if str(importance_report.get("version")) == str(version)
        else {}
    )
    performance_row = db.execute(
        "SELECT payload FROM performance WHERE run=? AND cohort=? AND arrival<=?",
        (run, batch, as_of),
    ).fetchone()
    perf = json.loads(performance_row["payload"]) if performance_row else None
    eligible = perf is not None and perf["cohort_metrics"] is not None
    baseline = profile["validation_baseline"]
    perf_context = {
        "status": "eligible" if eligible else "unverified",
        "cohort": batch,
        "metrics": perf["cohort_metrics"] if eligible else None,
        "coverage": perf["coverage"] if perf else None,
        "comparison": "model reference evaluation",
        "baseline": baseline,
    }
    if eligible:
        perf_context["differences"] = {
            key: perf["cohort_metrics"][key] - baseline[key]
            for key in ("f1", "balanced_accuracy", "average_precision", "positive_prevalence")
            if perf["cohort_metrics"].get(key) is not None and baseline.get(key) is not None
        }
    stored = [
        json.loads(item[0])
        for item in db.execute(
            "SELECT features FROM predictions WHERE run=? AND cohort=?",
            (run, batch),
        )
    ]
    diagnostics = []
    drift = batch_data["drift"]["features"]
    for name, stats in drift.items():
        severity = stats["status"]
        if severity == "stable":
            continue
        numerical = "psi" in stats
        spec = profile["features"][name]
        if numerical:
            details = numerical_contributions(stats)
            reference, incoming = stats["reference"], stats["incoming"]
            summary_stats = {
                "reference": reference,
                "incoming": incoming,
                "reference_std": float(np.std(spec["values"])),
                "incoming_std": float(np.std([item[name] for item in stored])) if stored else None,
                "mean_change": incoming["mean"] - reference["mean"],
                "median_change": incoming["median"] - reference["median"],
                "quantile_changes": [
                    b - a
                    for a, b in zip(reference["quantiles"], incoming["quantiles"], strict=True)
                ],
                "beyond_reference": [
                    incoming["min"] < reference["min"],
                    incoming["max"] > reference["max"],
                ],
            }
            n_ref, n_inc = reference["count"], incoming["count"]
            thresholds = {
                k: policy[k] for k in ("psi_warning", "psi_drift", "ks_alpha", "ks_effect")
            }
            statistic, value = "PSI", stats["psi"]
            effect = {"ks": stats["ks"], "p": stats["p"], "adjusted": stats["p_adjusted"]}
            changed = f"bin {details[0]['bin']}"
            action = "Inspect source collection and the fixed-bin changes."
        else:
            details = categorical_contributions(stats)
            summary_stats = {"reference": stats["reference"], "incoming": stats["incoming"]}
            n_ref, n_inc = stats["reference_n"], stats["incoming_n"]
            thresholds = {k: policy[k] for k in ("js_warning", "js_drift")}
            statistic, value = "Jensen-Shannon divergence", stats["js"]
            effect = {"divergence": value}
            changed = f"category {details[0]['category']}"
            action = "Review new, missing and changing category values upstream."
        rank = model_ranks.get(name)
        context = f" Model importance rank is {rank}." if rank else ""
        timing = (
            " Check cohort metrics alongside prevalence."
            if eligible
            else (" Performance impact remains unverified at this sequence.")
        )
        diagnostics.append(
            {
                "feature": name,
                "type": "numerical" if numerical else "categorical",
                "severity": severity,
                "reference_n": n_ref,
                "incoming_n": n_inc,
                "statistic": statistic,
                "value": value,
                "thresholds": thresholds,
                "effect": effect,
                "contributions": details,
                "distributions": summary_stats,
                "importance_rank": rank,
                "summary": f"{name} had {severity} with {statistic} {value:.4f}. "
                f"The largest contributor was {changed} "
                f"({details[0]['change_pp']:+.2f} percentage points).{context}{timing}",
                "action": action,
            }
        )
    events = [
        dict(r)
        for r in db.execute(
            """SELECT kind,subject,sequence FROM events WHERE run=? AND sequence=?
        AND kind LIKE 'FEATURE_DRIFT_%' ORDER BY kind,subject""",
            (run, batch),
        )
    ]
    identity = f"{run}:{batch}:{as_of}:{ref_id}:{sorted(model_ranks.items())}"
    return {
        "id": sha256(identity.encode()).hexdigest(),
        "run": run,
        "batch": batch,
        "as_of": as_of,
        "model_version": str(version),
        "reference": ref_id,
        "scenario": row["scenario"],
        "related_alerts": events,
        "performance": perf_context,
        "quality": batch_data["quality"],
        "features": diagnostics,
    }
