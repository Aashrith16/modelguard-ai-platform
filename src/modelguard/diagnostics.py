"""Reproducible training-only EDA and validation diagnostics."""

import json
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from sklearn.calibration import CalibrationDisplay
from sklearn.metrics import ConfusionMatrixDisplay, PrecisionRecallDisplay, RocCurveDisplay

from modelguard.data import NUMERICAL
from modelguard.features import development_data

matplotlib.use("Agg")


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def save(figure, output: Path, name: str) -> None:
    figure.tight_layout()
    figure.savefig(output / f"{name}.png", dpi=140)
    plt.close(figure)


def eda(root: Path, output: Path) -> dict:
    frame, lineage = development_data(root, "train")
    output.mkdir(parents=True, exist_ok=True)
    encoded = frame["y"].eq("yes")
    numeric = [name for name in frame if name in NUMERICAL]
    categorical = [name for name in frame if name not in {*numeric, "y"}]
    categories = {name: frame[name].value_counts().to_dict() for name in categorical}
    distribution = frame[numeric].describe().to_dict()
    correlations = frame[numeric].corr()
    pairs = [
        {"first": first, "second": second, "r": float(correlations.at[first, second])}
        for index, first in enumerate(numeric)
        for second in numeric[index + 1 :]
        if np.isfinite(correlations.at[first, second])
    ]
    pairs.sort(key=lambda pair: abs(pair["r"]), reverse=True)
    outliers = {}
    for name in numeric:
        low, high = frame[name].quantile([0.25, 0.75])
        spread = high - low
        outliers[name] = int(
            ((frame[name] < low - 1.5 * spread) | (frame[name] > high + 1.5 * spread)).sum()
        )
    summary = {
        "lineage": lineage,
        "shape": list(frame.shape),
        "targets": frame["y"].value_counts().to_dict(),
        "missing": frame.isna().sum().to_dict(),
        "unknown": {
            name: frequencies.get("unknown", 0) for name, frequencies in categories.items()
        },
        "duplicates_after_projection": int(frame.duplicated().sum()),
        "numerical": distribution,
        "categorical": categories,
        "iqr_outliers": outliers,
        "pearson_pairs": pairs,
        "constant_numeric": [name for name in numeric if frame[name].nunique() == 1],
        "pdays_999": int(frame["pdays"].eq(999).sum()),
        "poutcome_response": encoded.groupby(frame["poutcome"]).mean().to_dict(),
    }
    write_json(output / "summary.json", summary)
    figure, axis = plt.subplots()
    frame["y"].value_counts().plot.bar(
        ax=axis, title="Initial training · term deposit subscription"
    )
    axis.set_ylabel("Records")
    save(figure, output, "target")
    figure, axes = plt.subplots(3, 3, figsize=(12, 8))
    for name, axis in zip(numeric, axes.flat, strict=True):
        axis.hist(frame[name], bins=24)
        axis.set_title(name)
    figure.suptitle("Initial training · numerical distributions (including pdays sentinel)")
    save(figure, output, "numerical")
    figure, axes = plt.subplots(2, 2, figsize=(11, 7))
    for name, axis in zip(("job", "education", "default", "poutcome"), axes.flat, strict=True):
        frame[name].value_counts().sort_values().plot.barh(ax=axis, title=name)
    figure.suptitle("Initial training · selected categorical frequencies")
    save(figure, output, "categorical")
    figure, axis = plt.subplots(figsize=(9, 7))
    image = axis.imshow(correlations, vmin=-1, vmax=1, cmap="coolwarm")
    axis.set_xticks(range(len(numeric)), numeric, rotation=45, ha="right")
    axis.set_yticks(range(len(numeric)), numeric)
    axis.set_title("Initial training · Pearson correlation (blank for constant fields)")
    figure.colorbar(image, ax=axis)
    save(figure, output, "correlation")
    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    for name, axis in zip(("poutcome", "default"), axes, strict=True):
        encoded.groupby(frame[name]).mean().plot.bar(ax=axis, title=name)
        axis.axhline(encoded.mean(), linestyle="--")
        axis.set_ylabel("Positive fraction")
    figure.suptitle("Initial training · response rate by category")
    save(figure, output, "feature_target")
    return summary


def evaluation_plots(output: Path, y: np.ndarray, scores: np.ndarray, result: dict) -> None:
    figure, axes = plt.subplots(2, 2, figsize=(10, 9))
    metrics = result["validation"]
    ConfusionMatrixDisplay(np.asarray(metrics["confusion_matrix"])).plot(ax=axes[0, 0])
    RocCurveDisplay.from_predictions(y, scores, ax=axes[0, 1])
    PrecisionRecallDisplay.from_predictions(y, scores, ax=axes[1, 0])
    CalibrationDisplay.from_predictions(y, scores, ax=axes[1, 1], n_bins=8, strategy="quantile")
    figure.suptitle(f"Initial validation · {result['algorithm']} / {result['contract']}")
    save(figure, output, "validation")
    curve = result["tuning"].get("threshold_curve")
    if curve:
        figure, axis = plt.subplots()
        for metric in ("precision", "recall", "f1"):
            axis.plot(
                [row["threshold"] for row in curve], [row[metric] for row in curve], label=metric
            )
        axis.axvline(metrics["threshold"], linestyle="--")
        axis.set(xlabel="Threshold", ylabel="Metric", title="Initial training · out-of-fold scores")
        axis.legend()
        save(figure, output, "threshold")


def comparison(output: Path, results: list[dict]) -> None:
    labels = [f"{row['algorithm']} / {row['contract']}" for row in results]
    figure, axes = plt.subplots(1, 2, figsize=(11, 5))
    axes[0].barh(labels, [row["validation"]["f1"] for row in results])
    axes[0].set_title("Initial validation · F1")
    axes[1].barh(labels, [row["training_seconds"] for row in results])
    axes[1].set_title("Full training refit · seconds")
    save(figure, output, "comparison")
