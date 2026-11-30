"""Fixed-reference distribution tests and quality rules."""

from collections import Counter
from numbers import Integral, Real

import numpy as np
from scipy.spatial.distance import jensenshannon
from scipy.stats import ks_2samp

from modelguard.data import NUMERICAL

DOMAINS = {"age": (18, 120), "pdays": (0, None), "previous": (0, None)}
SMOOTHING = 0.5


def boundaries(values, bins):
    sample = np.asarray(values)
    edges = np.unique(np.quantile(sample, np.linspace(0, 1, bins + 1)))
    if len(edges) == 1:
        value = float(edges[0])
        return [value, float(np.nextafter(value, np.inf))]
    return edges[1:-1].tolist()


def histogram(values, edges):
    return np.histogram(values, bins=[-np.inf, *edges, np.inf])[0].tolist()


def psi(reference, incoming):
    def proportions(values):
        smoothed = np.asarray(values, dtype=float) + SMOOTHING
        return smoothed / smoothed.sum()

    p, q = proportions(reference), proportions(incoming)
    return float(np.sum((q - p) * np.log(q / p)))


def summaries(values):
    array = np.asarray(values, dtype=float)
    return {
        "count": len(array),
        "mean": float(array.mean()),
        "median": float(np.median(array)),
        "min": float(array.min()),
        "max": float(array.max()),
        "quantiles": np.quantile(array, [0.05, 0.25, 0.5, 0.75, 0.95]).tolist(),
    }


def numerical_reference(values, bins):
    edges = boundaries(values, bins)
    return {
        "edges": edges,
        "counts": histogram(values, edges),
        "stats": summaries(values),
        "values": np.asarray(values).tolist(),
    }


def numerical(ref, incoming):
    counts = histogram(incoming, ref["edges"])
    test = ks_2samp(ref["values"], incoming, method="asymp")
    return {
        "psi": psi(ref["counts"], counts),
        "ks": float(test.statistic),
        "p": float(test.pvalue),
        "reference_counts": ref["counts"],
        "incoming_counts": counts,
        "edges": ref["edges"],
        "reference": ref["stats"],
        "incoming": summaries(incoming),
    }


def categorical(reference, incoming):
    counts = dict(Counter(incoming))
    keys = sorted(reference.keys() | counts.keys())
    p, q = ([source.get(key, 0) for key in keys] for source in (reference, counts))
    return {
        "js": float(jensenshannon(p, q, base=2) ** 2),
        "reference": reference,
        "incoming": counts,
        "reference_n": sum(p),
        "incoming_n": sum(q),
        "unseen": sorted(counts.keys() - reference.keys()),
    }


def adjust_pvalues(outcomes):
    ordered = sorted(outcomes, key=lambda key: outcomes[key]["p"])
    adjusted = 1.0
    for index in range(len(ordered) - 1, -1, -1):
        result = outcomes[ordered[index]]
        adjusted = min(adjusted, result["p"] * len(ordered) / (index + 1))
        result["p_adjusted"] = adjusted


def classify(frame, scores, reference, policy):
    if len(frame) < policy["min_batch"]:
        return {"status": "insufficient_data", "features": {}, "prediction": None}
    results = {}
    numeric = {}
    for name, spec in reference["features"].items():
        if spec["type"] == "numerical":
            numeric[name] = numerical(spec, frame[name].to_numpy())
            results[name] = numeric[name]
        else:
            results[name] = categorical(spec["counts"], frame[name])
    adjust_pvalues(numeric)
    for name, result in results.items():
        if name in numeric:
            significant = result["psi"] >= policy["psi_drift"] or (
                result["ks"] >= policy["ks_effect"] and result["p_adjusted"] <= policy["ks_alpha"]
            )
            warning = result["psi"] >= policy["psi_warning"]
        else:
            significant = result["js"] >= policy["js_drift"]
            warning = result["js"] >= policy["js_warning"]
        result["status"] = "drift" if significant else "warning" if warning else "stable"
    prediction = numerical(reference["prediction"], scores)
    prediction["status"] = "drift" if prediction["psi"] >= policy["score_psi_drift"] else "stable"
    return {"status": "evaluated", "features": results, "prediction": prediction}


def quality(record, columns):
    if not isinstance(record, dict):
        return ["malformed_record"]
    problems = [f"missing:{key}" for key in sorted(set(columns) - record.keys())]
    problems.extend(f"unexpected:{key}" for key in sorted(record.keys() - set(columns)))
    for name in set(columns) & record.keys():
        value = record[name]
        if name in NUMERICAL:
            if not isinstance(value, Real) or isinstance(value, bool) or not np.isfinite(value):
                problems.append(f"invalid_number:{name}")
                continue
            if not isinstance(value, Integral) and not float(value).is_integer():
                problems.append(f"nonintegral:{name}")
            low, high = DOMAINS[name]
            if value < low or (high is not None and value > high):
                problems.append(f"outside_domain:{name}")
        elif not isinstance(value, str) or not value.strip():
            problems.append(f"invalid_category:{name}")
    return sorted(problems)
