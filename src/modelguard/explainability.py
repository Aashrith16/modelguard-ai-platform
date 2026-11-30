"""On-demand SHAP in the model's native additive output units."""

from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from modelguard.features import model_input
from modelguard.modeling import probabilities


class ModelExplainer:
    def __init__(self, model, background, settings, artifact):
        import shap

        self.model, self.artifact, self.limit = model, artifact, settings["limit"]
        self.pipeline = model.model
        self.estimator = self.pipeline.named_steps["estimator"]
        prep = self.pipeline.named_steps["prep"]
        transformations = {name: columns for name, _, columns in prep.transformers_}
        numerics, categoricals = transformations["numeric"], transformations["categorical"]
        self.groups = list(numerics)
        encoder = prep.named_transformers_["categorical"].named_steps["encode"]
        for name, levels in zip(categoricals, encoder.categories_, strict=True):
            self.groups.extend([name] * len(levels))
        self.background_n = min(settings["background"], len(background))
        sample = model_input(
            background.sample(n=self.background_n, random_state=settings["seed"]), model.columns
        )
        transformed = self.transform(sample)
        if transformed.shape[1] != len(self.groups):
            raise ValueError("Transformed SHAP feature mapping is inconsistent")
        if isinstance(self.estimator, LogisticRegression):
            self.explainer = shap.LinearExplainer(self.estimator, transformed)
            self.method, self.scale = "LinearExplainer", "log_odds"
        elif isinstance(self.estimator, RandomForestClassifier | XGBClassifier):
            self.explainer = shap.TreeExplainer(
                self.estimator, data=transformed, feature_perturbation="interventional"
            )
            self.method = "TreeExplainer"
            self.scale = (
                "probability" if isinstance(self.estimator, RandomForestClassifier) else "log_odds"
            )
        else:
            raise ValueError("No bounded explainer for this estimator")

    def transform(self, frame):
        return self.pipeline[:-1].transform(frame)

    def explain(self, frame):
        if not isinstance(frame, pd.DataFrame) or not 0 < len(frame) <= self.limit:
            raise ValueError("Explanation batch is empty, malformed or over its limit")
        started = perf_counter()
        transformed = self.transform(frame)
        result = self.explainer(transformed)
        values, base = np.asarray(result.values), np.asarray(result.base_values)
        if values.ndim == 3:
            values, base = values[:, :, 1], base[:, 1]
        native = (
            self.estimator.predict(transformed, output_margin=True)
            if isinstance(self.estimator, XGBClassifier)
            else self.estimator.decision_function(transformed)
            if self.scale == "log_odds"
            else self.estimator.predict_proba(transformed)[:, 1]
        )
        grouped = np.column_stack(
            [
                values[:, [i for i, group in enumerate(self.groups) if group == name]].sum(axis=1)
                for name in self.model.columns
            ]
        )
        residuals = abs(np.asarray(native) - grouped.sum(axis=1) - base)
        if not np.all(residuals < 1e-4):
            raise ValueError("SHAP did not reproduce the native model output")
        scores = probabilities(self.pipeline, frame)
        return grouped, base, scores, residuals, (perf_counter() - started) * 1000

    def local(self, record):
        if not isinstance(record, dict):
            raise ValueError("An explanation requires a feature record")
        values, base, scores, residuals, duration = self.explain(pd.DataFrame([record]))
        score = float(scores[0])
        return {
            **self.metadata(),
            "score": score,
            "class": int(score >= self.model.threshold),
            "threshold": self.model.threshold,
            "base": float(base[0]),
            "duration_ms": duration,
            "additivity_residual": float(residuals[0]),
            "contributions": [
                {
                    "feature": name,
                    "value": record[name],
                    "contribution": float(amount),
                    "direction": "positive" if amount > 0 else "negative" if amount < 0 else "zero",
                }
                for name, amount in zip(self.model.columns, values[0], strict=True)
            ],
        }

    def global_importance(self, frame):
        values, _, _, residuals, duration = self.explain(frame)
        ranking = [
            {
                "feature": name,
                "mean_absolute": float(np.abs(values[:, i]).mean()),
                "mean_signed": float(values[:, i].mean()),
            }
            for i, name in enumerate(self.model.columns)
        ]
        ranking.sort(key=lambda row: (-row["mean_absolute"], row["feature"]))
        return {
            **self.metadata(),
            "observations": len(frame),
            "duration_ms": duration,
            "max_additivity_residual": float(residuals.max()),
            "ranking": ranking,
        }

    def metadata(self):
        return {
            "version": str(self.model.version),
            "artifact": self.artifact,
            "method": self.method,
            "scale": self.scale,
            "background": self.background_n,
        }
