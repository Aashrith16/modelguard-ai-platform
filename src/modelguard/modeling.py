"""Temporal tuning, model pipelines and evaluation metrics."""

from itertools import product
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from modelguard.data import NUMERICAL
from modelguard.features import InputContract

ALGORITHMS = ("dummy", "logistic", "forest", "xgboost")


def candidates(name: str, config: dict) -> list[dict]:
    if name == "dummy":
        return [{"strategy": "prior"}]
    if name == "logistic":
        return [{"C": c, "max_iter": config[name]["max_iter"]} for c in config[name]["c"]]
    if name == "forest":
        return [
            {
                "max_depth": depth,
                "n_estimators": config[name]["trees"],
                "min_samples_leaf": config[name]["leaf"],
            }
            for depth in config[name]["depth"]
        ]
    return [
        {
            "max_depth": depth,
            "n_estimators": config[name]["rounds"],
            "learning_rate": config[name]["learning_rate"],
        }
        for depth in config[name]["depth"]
    ]


def build_model(name: str, columns: tuple[str, ...], params: dict, config: dict, y) -> Pipeline:
    numeric = [col for col in columns if col in NUMERICAL]
    categorical = [col for col in columns if col not in NUMERICAL]
    imputation = [("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
    if name == "logistic":
        imputation.append(("scale", StandardScaler()))
    preprocess = ColumnTransformer(
        [
            ("numeric", Pipeline(imputation), numeric),
            (
                "categorical",
                Pipeline(
                    [
                        (
                            "impute",
                            SimpleImputer(
                                strategy="constant", fill_value="unknown", keep_empty_features=True
                            ),
                        ),
                        ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                categorical,
            ),
        ]
    )
    seed, threads = config["seed"], config["threads"]
    if name == "dummy":
        estimator = DummyClassifier(**params)
    elif name == "logistic":
        estimator = LogisticRegression(class_weight="balanced", random_state=seed, **params)
    elif name == "forest":
        estimator = RandomForestClassifier(
            class_weight="balanced", random_state=seed, n_jobs=threads, **params
        )
    elif name == "xgboost":
        estimator = XGBClassifier(
            scale_pos_weight=float(np.sum(y == 0) / np.sum(y == 1)),
            n_jobs=threads,
            random_state=seed,
            tree_method="hist",
            device="cpu",
            eval_metric="logloss",
            **params,
        )
    else:
        raise ValueError(f"Unknown model {name}")
    return Pipeline(
        [("contract", InputContract(columns)), ("prep", preprocess), ("estimator", estimator)]
    )


def fit(model: Pipeline, frame: pd.DataFrame, y: np.ndarray) -> None:
    model.fit(frame, y)
    estimator = model.named_steps["estimator"]
    if (
        isinstance(estimator, LogisticRegression)
        and np.max(estimator.n_iter_) >= estimator.max_iter
    ):
        raise ValueError("Logistic Regression did not converge within its iteration budget")


def probabilities(model: Pipeline, frame: pd.DataFrame) -> np.ndarray:
    result = np.asarray(model.predict_proba(frame), dtype=float)
    if (
        list(model.classes_) != [0, 1]
        or result.shape != (len(frame), 2)
        or not np.isfinite(result).all()
        or ((result < 0) | (result > 1)).any()
        or not np.allclose(result.sum(axis=1), 1.0)
    ):
        raise ValueError("Invalid binary model probability output")
    return result[:, 1]


def metrics(y: np.ndarray, scores: np.ndarray, threshold: float | np.ndarray) -> dict:
    pred = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    both = np.unique(y).size == 2
    return {
        "accuracy": float(accuracy_score(y, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)) if both else None,
        "precision": float(precision_score(y, pred)) if tp + fp else None,
        "recall": float(recall_score(y, pred)) if tp + fn else None,
        "f1": float(f1_score(y, pred)) if 2 * tp + fp + fn else None,
        "roc_auc": float(roc_auc_score(y, scores)) if both else None,
        "average_precision": float(average_precision_score(y, scores)) if both else None,
        "brier": float(brier_score_loss(y, scores)),
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "positive_predictions": int(pred.sum()),
        "positive_prediction_rate": float(pred.mean()),
        "positive_prevalence": float(y.mean()),
        "threshold": float(threshold) if np.ndim(threshold) == 0 else None,
        "samples": len(y),
    }


def temporal_folds(y: np.ndarray, splits: int) -> list:
    folds = list(TimeSeriesSplit(n_splits=splits).split(y))
    if any(np.unique(y[index]).size != 2 for fold in folds for index in fold):
        boundary = len(y) * 2 // 3
        folds = [(np.arange(boundary), np.arange(boundary, len(y)))]
        if any(np.unique(y[index]).size != 2 for index in folds[0]):
            raise ValueError(
                "Temporal folds and two-thirds chronological fallback lack both classes"
            )
        print("A requested fold lacked both classes. Using a two-thirds chronological split.")
    return folds


def tune(name: str, columns: tuple, frame: pd.DataFrame, y: np.ndarray, config: dict) -> dict:
    if name == "dummy":
        return {"params": candidates(name, config)[0], "threshold": 0.5, "trials": []}
    folds = temporal_folds(y, config["folds"])
    labels = np.concatenate([y[test] for _, test in folds])
    trials = []
    for params in candidates(name, config):
        predictions = []
        for train, test in folds:
            model = build_model(name, columns, params, config, y[train])
            fit(model, frame.iloc[train], y[train])
            predictions.append(probabilities(model, frame.iloc[test]))
        scores = np.concatenate(predictions)
        trials.append(
            {
                "params": params,
                "average_precision": float(average_precision_score(labels, scores)),
                "scores": scores,
            }
        )
    best = max(trials, key=lambda trial: trial["average_precision"])
    curve = [
        metrics(labels, best["scores"], threshold)
        for threshold in sorted(set(config["thresholds"]) | {0.5})
    ]
    threshold = max(curve, key=lambda m: (m["f1"] or 0, m["precision"] or 0, m["threshold"]))
    return {
        "params": best["params"],
        "threshold": threshold["threshold"],
        "oof": threshold,
        "default_oof": next(m for m in curve if m["threshold"] == 0.5),
        "threshold_curve": curve,
        "trials": [{k: v for k, v in trial.items() if k != "scores"} for trial in trials],
        "folds": [
            {
                "train": [int(train[0]), int(train[-1]) + 1],
                "train_positive": int(y[train].sum()),
                "evaluation": [int(test[0]), int(test[-1]) + 1],
                "evaluation_positive": int(y[test].sum()),
            }
            for train, test in folds
        ],
        "fallback_used": len(folds) != config["folds"],
    }


def latency(model: Pipeline, frame: pd.DataFrame, config: dict) -> dict:
    results = {}
    for label, size in (("single", 1), ("batch", config["batch_size"])):
        sample = frame.iloc[:size]
        for _ in range(3):
            probabilities(model, sample)
        times = []
        for _ in range(config["latency_repeats"]):
            start = perf_counter()
            probabilities(model, sample)
            times.append((perf_counter() - start) * 1000)
        results[label] = {
            "median_ms": float(np.median(times)),
            "p95_ms": float(np.percentile(times, 95)),
            "rows": len(sample),
            "repeats": len(times),
        }
    return results


def select_champion(results: list[dict]) -> dict | None:
    baseline = next(row["validation"] for row in results if row["algorithm"] == "dummy")
    eligible = [
        row
        for row in results
        if row["algorithm"] != "dummy"
        and row["contract"] == "conservative"
        and row["validation"]["f1"] is not None
        and row["validation"]["f1"] > (baseline["f1"] or 0)
        and row["validation"]["average_precision"] is not None
        and row["validation"]["average_precision"] > baseline["average_precision"]
        and row["validation"]["precision"] is not None
        and row["validation"]["recall"] > 0
        and row["reload_verified"]
    ]
    return min(
        eligible,
        key=lambda row: (
            -row["validation"]["f1"],
            -row["validation"]["average_precision"],
            -row["validation"]["precision"],
            -row["validation"]["recall"],
            row["latency"]["single"]["median_ms"],
            row["algorithm"],
        ),
        default=None,
    )


def model_specs():
    yield "dummy", "conservative"
    yield from product(ALGORITHMS[1:], ("conservative", "full"))
