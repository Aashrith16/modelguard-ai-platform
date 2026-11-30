"""Investigate the registered baseline using eligible development data only."""

import json
import tomllib
from pathlib import Path

import numpy as np
from matplotlib import pyplot as plt
from sklearn.metrics import PrecisionRecallDisplay

from modelguard.diagnostics import save, write_json
from modelguard.drift import histogram, numerical_reference, psi
from modelguard.features import development_data, model_input
from modelguard.modeling import build_model, fit, metrics, probabilities, temporal_folds
from modelguard.monitoring import frozen_model


def main():
    output = Path("reports/generated/day03")
    output.mkdir(parents=True, exist_ok=True)
    with Path("configs/monitoring.toml").open("rb") as stream:
        config = tomllib.load(stream)
    with Path("configs/training.toml").open("rb") as stream:
        training = tomllib.load(stream)
    comparison = json.loads(
        Path("reports/generated/day02/comparison.json").read_text(encoding="utf-8")
    )
    model, _ = frozen_model(config["model"], Path("artifacts/day02"))
    train, _ = development_data(Path("data"), "train")
    validation, _ = development_data(Path("data"), "validation")
    x_train, x_val = (model_input(frame, model.columns) for frame in (train, validation))
    y_train, y = (frame["y"].eq("yes").to_numpy(dtype=int) for frame in (train, validation))
    train_scores, scores = (probabilities(model.model, frame) for frame in (x_train, x_val))
    winner = next(row for row in comparison["runs"] if row["run_id"] == config["model"]["run_id"])
    params = winner["tuning"]["params"]

    def unweighted(x, targets):
        candidate = build_model("logistic", model.columns, params, training, targets)
        candidate.set_params(estimator__class_weight=None)
        fit(candidate, x, targets)
        return candidate

    folds = temporal_folds(y_train, training["folds"])
    oof_y = np.concatenate([y_train[test] for _, test in folds])
    oof_scores = np.concatenate(
        [
            probabilities(unweighted(x_train.iloc[fit_rows], y_train[fit_rows]), x_train.iloc[test])
            for fit_rows, test in folds
        ]
    )
    grid = sorted({0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.075, 0.1, 0.15, 0.5})
    alternatives = [metrics(oof_y, oof_scores, threshold) for threshold in grid]
    chosen = max(alternatives, key=lambda row: (row["f1"] or 0, row["precision"] or 0))
    extra_scores = probabilities(unweighted(x_train, y_train), x_val)
    summary = {
        "validation_prevalence": float(y.mean()),
        "train_prevalence": float(y_train.mean()),
        "always_negative": metrics(y, np.zeros(len(y)), 0.5),
        "always_positive": metrics(y, np.ones(len(y)), 0.5),
        "thresholds": [metrics(y, scores, threshold) for threshold in (0.3, 0.4, 0.5, 0.6)],
        "exploratory_unweighted": {
            "oof": chosen,
            "validation": metrics(y, extra_scores, chosen["threshold"]),
        },
        "train_score_quantiles": np.quantile(train_scores, [0.05, 0.5, 0.95]).tolist(),
        "validation_score_quantiles": np.quantile(scores, [0.05, 0.5, 0.95]).tolist(),
        "shift": {},
    }
    for name in ("age", "pdays", "previous"):
        ref = numerical_reference(train[name], 10)
        summary["shift"][name] = psi(ref["counts"], histogram(validation[name], ref["edges"]))
    write_json(output / "model-diagnostics.json", summary)
    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    PrecisionRecallDisplay.from_predictions(y, scores, ax=axes[0], name="Champion")
    PrecisionRecallDisplay.from_predictions(y, extra_scores, ax=axes[0], name="Unweighted")
    axes[0].axhline(y.mean(), linestyle=":", label="Validation prevalence")
    axes[0].legend()
    axes[1].hist(train_scores, bins=30, alpha=0.6, density=True, label="Training")
    axes[1].hist(scores, bins=30, alpha=0.6, density=True, label="Validation")
    axes[1].axvline(model.threshold, linestyle=":", label="Frozen threshold")
    axes[1].set(xlabel="Positive score", ylabel="Density")
    axes[1].legend()
    save(figure, output, "model-diagnostics")


if __name__ == "__main__":
    main()
