"""Render aggregate charts without exporting individual predictions."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import precision_recall_curve

BLACK, SILVER, EMERALD = "#08080A", "#C0C0C0", "#34D399"


def charts(output, report, target, frozen_scores, matched_target, adaptive):
    plt.rcParams.update(
        {
            "figure.facecolor": BLACK,
            "axes.facecolor": BLACK,
            "axes.edgecolor": SILVER,
            "axes.labelcolor": SILVER,
            "text.color": SILVER,
            "xtick.color": SILVER,
            "ytick.color": SILVER,
            "legend.labelcolor": SILVER,
        }
    )

    def save(fig, name):
        fig.tight_layout()
        fig.savefig(output / f"{name}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)

    selectors = ["f1", "balanced_accuracy", "average_precision"]
    names = ["F1", "Balanced accuracy", "Average precision"]
    fig, ax = plt.subplots(figsize=(8, 4))
    for direction, (side, color) in zip(
        (-1, 1), (("static", SILVER), ("adaptive", EMERALD)), strict=True
    ):
        ax.bar(
            np.arange(3) + direction * 0.18,
            [report["windows"][0][f"{side}_{key}"] for key in selectors],
            width=0.34,
            label=side.title(),
            color=color,
        )
    ax.set(xticks=range(3), xticklabels=names, ylim=(0, 1), title="Final holdout · pooled metrics")
    ax.legend()
    save(fig, "pooled-metrics")

    cohorts = report["cohorts"]
    seq = [int(row["window"]) for row in cohorts]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharex=True)
    for ax, key, title in zip(
        axes.flat, [*selectors, "version"], [*names, "Serving version"], strict=True
    ):
        if key == "version":
            ax.step(
                seq,
                [int(v) for v in report["versions_by_cohort"].values()],
                where="post",
                color=EMERALD,
                label="Adaptive",
            )
            ax.axhline(1, ls="--", color=SILVER, label="Static")
            for row in report["lifecycle"]["operations"]:
                if row["action"] == "PROMOTION":
                    ax.axvline(row["sequence"] + 1, color=EMERALD, ls=":")
            ax.set_yticks(sorted({1, *(int(v) for v in report["versions_by_cohort"].values())}))
        else:
            for side, color, marker, style in (
                ("static", SILVER, "o", "--"),
                ("adaptive", EMERALD, "x", "-"),
            ):
                ax.plot(
                    seq,
                    [row[f"{side}_{key}"] for row in cohorts],
                    style,
                    color=color,
                    marker=marker,
                    label=side.title(),
                )
            ax.set_ylim(0, 1)
        ax.set(title=title, xlabel="Chronological batch", xticks=seq)
        ax.legend(fontsize=8)
    fig.suptitle("Final holdout · prequential evaluation")
    save(fig, "chronological-metrics")

    fig, ax = plt.subplots(figsize=(8, 5))
    for (name, scores), style in zip(
        [*frozen_scores.items(), ("Adaptive prequential", adaptive)], ("-", "--", ":"), strict=True
    ):
        labels = matched_target if name == "Adaptive prequential" else target
        precision, recall, _ = precision_recall_curve(labels, scores)
        ax.plot(recall, precision, style, label=name, color=EMERALD if style != "--" else SILVER)
    ax.axhline(float(target.mean()), color=SILVER, alpha=0.55, label="Random-ranking reference")
    ax.set(
        xlim=(0, 1),
        ylim=(0, 1),
        xlabel="Recall",
        ylabel="Precision",
        title="Final holdout · precision–recall",
    )
    ax.legend()
    save(fig, "precision-recall")

    fig, axes = plt.subplots(1, 4, figsize=(13, 3))
    for ax, row in zip(axes, report["frozen"], strict=True):
        matrix = np.asarray(row["confusion_matrix"])
        ax.imshow(matrix, cmap="Greens", vmin=0, vmax=len(target))
        for (i, j), n in np.ndenumerate(matrix):
            ax.text(j, i, str(n), ha="center", va="center", color=BLACK)
        ax.set(
            title=row["model"], xticks=[0, 1], yticks=[0, 1], xlabel="Prediction", ylabel="Actual"
        )
    fig.suptitle("Final holdout · frozen confusion matrices")
    save(fig, "confusion-matrices")

    fig, (alerts, latency, lifecycle) = plt.subplots(3, 1, figsize=(10, 9))
    for index, (side, events) in enumerate(report["drift"].items()):
        counts = [sum(event["sequence"] == i for event in events) for i in seq]
        alerts.bar(
            np.array(seq) + (index - 0.5) * 0.36,
            counts,
            width=0.36,
            label=side.title(),
            color=(SILVER, EMERALD)[index],
        )
    alerts.set(title="Drift alerts by batch", ylabel="Alerts", xticks=seq)
    alerts.legend()
    for index, (side, values) in enumerate(report["prediction_latency"].items()):
        latency.bar(
            np.array((0, 1)) + (index - 0.5) * 0.36,
            [values["median_batch_prediction_ms"], values["p95_batch_prediction_ms"]],
            width=0.36,
            label=side.title(),
            color=(SILVER, EMERALD)[index],
        )
    latency.set(
        title="Batch prediction latency",
        ylabel="Milliseconds",
        xticks=(0, 1),
        xticklabels=("Median", "p95"),
    )
    latency.legend()
    jobs = report["lifecycle"]["jobs"]
    if jobs:
        for i, job in enumerate(jobs):
            lifecycle.scatter(job["sequence"], i, color=EMERALD)
        lifecycle.set_yticks(range(len(jobs)), [job["status"] for job in jobs])
    else:
        lifecycle.text(
            0.5, 0.5, "No retraining attempts", transform=lifecycle.transAxes, ha="center"
        )
    lifecycle.set(title="Adaptive retraining and shadow outcomes", xlabel="Batch", xticks=seq)
    save(fig, "drift-latency-lifecycle")
