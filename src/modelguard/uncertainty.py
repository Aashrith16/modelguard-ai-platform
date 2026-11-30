"""Opt-in selective decisions and chronological calibration diagnostics."""

from dataclasses import dataclass
from numbers import Real

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss

from modelguard.modeling import metrics


@dataclass(frozen=True)
class SelectivePolicy:
    identifier: str
    margin: float

    def evaluate(self, score, threshold, version, *, shadow_class=None, distribution_warning=False):
        if (
            not isinstance(score, Real)
            or not isinstance(threshold, Real)
            or not np.isfinite(score)
            or not 0 <= score <= 1
            or not 0 < threshold <= 1
        ):
            raise ValueError("Score and decision threshold must be valid")
        if not 0 <= self.margin <= 1:
            raise ValueError("Selective margin must be between zero and one")
        original = int(score >= threshold)
        distance = abs(score - threshold)
        ambiguous = distance < self.margin
        p = np.clip(score, 1e-15, 1 - 1e-15)
        return {
            "version": str(version),
            "raw_score": float(score),
            "threshold": threshold,
            "original_class": original,
            "distance": distance,
            "entropy_nats": float(-p * np.log(p) - (1 - p) * np.log1p(-p)),
            "disagreement": None if shadow_class is None else original != shadow_class,
            "distribution_warning": distribution_warning,
            "decision": "ABSTAIN" if ambiguous else "POSITIVE" if original else "NEGATIVE",
            "reason": "within_threshold_margin" if ambiguous else None,
            "calibrated_probability": None,
            "calibration_status": "raw_experimental_score",
            "policy": self.identifier,
        }


def reliability(y, scores, bins):
    indices = np.minimum((scores * bins).astype(int), bins - 1)
    curve = []
    for index in range(bins):
        mask = indices == index
        if mask.any():
            curve.append(
                {
                    "bin": index,
                    "count": int(mask.sum()),
                    "mean_score": float(scores[mask].mean()),
                    "event_rate": float(y[mask].mean()),
                }
            )
    ece = sum(row["count"] * abs(row["mean_score"] - row["event_rate"]) for row in curve) / len(y)
    return {
        "samples": len(y),
        "brier": float(brier_score_loss(y, scores)),
        "log_loss": float(log_loss(y, scores, labels=[0, 1])),
        "ece": float(ece),
        "curve": curve,
    }


def selective_metrics(y, scores, threshold, accepted):
    count = int(accepted.sum())
    pred = scores >= threshold
    positive = y == 1
    accepted_metrics = metrics(y[accepted], scores[accepted], threshold) if count else None
    return {
        "total": len(y),
        "accepted": count,
        "abstained": len(y) - count,
        "coverage": count / len(y),
        "abstention_rate": 1 - count / len(y),
        "risk": float((pred[accepted] != y[accepted]).mean()) if count else None,
        "class_coverage": {
            str(k): float(accepted[y == k].mean()) if (y == k).any() else None for k in (0, 1)
        },
        "whole_population_recall": float((pred & positive & accepted).sum() / positive.sum())
        if positive.any()
        else None,
        "accepted_metrics": accepted_metrics,
    }


def evaluate_uncertainty(y, scores, threshold, settings):
    boundary = int(len(y) * settings["calibration_fraction"])
    if not 0 < boundary < len(y) or np.unique(y[:boundary]).size < 2:
        raise ValueError("Chronological calibration requires two classes and later evaluation rows")
    eval_y, eval_scores = y[boundary:], scores[boundary:]
    sigmoid = LogisticRegression().fit(scores[:boundary, None], y[:boundary])
    isotonic = IsotonicRegression(out_of_bounds="clip").fit(scores[:boundary], y[:boundary])
    estimates = {
        "raw": eval_scores,
        "sigmoid": sigmoid.predict_proba(eval_scores[:, None])[:, 1],
        "isotonic": isotonic.predict(eval_scores),
    }
    rng = np.random.default_rng(settings["seed"])
    order = rng.permutation(len(eval_y))
    curve = []
    for margin in sorted(set(settings["widths"]) | {settings["margin"]}):
        accepted = abs(eval_scores - threshold) >= margin
        random = np.zeros(len(eval_y), dtype=bool)
        random[order[: accepted.sum()]] = True
        curve.append(
            {
                "margin": margin,
                "selective": selective_metrics(eval_y, eval_scores, threshold, accepted),
                "random": selective_metrics(eval_y, eval_scores, threshold, random),
            }
        )
    return {
        "calibration_rows": [0, boundary],
        "evaluation_rows": [boundary, len(y)],
        "calibration": {
            key: reliability(eval_y, estimate, settings["bins"])
            for key, estimate in estimates.items()
        },
        "risk_coverage": curve,
        "policy": settings["id"],
        "margin": settings["margin"],
        "threshold": threshold,
    }
