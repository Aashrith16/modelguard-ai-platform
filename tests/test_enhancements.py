import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from modelguard.drift import categorical, numerical, numerical_reference
from modelguard.drift_diagnostics import categorical_contributions, numerical_contributions
from modelguard.explainability import ModelExplainer
from modelguard.features import CONSERVATIVE, monitoring_data
from modelguard.modeling import build_model, fit
from modelguard.uncertainty import SelectivePolicy, evaluate_uncertainty, selective_metrics


@pytest.fixture
def observation():
    return json.loads(Path("configs/sample_record.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "algorithm,version,scale",
    [
        ("logistic", 1, "log_odds"),
        ("forest", 2, "probability"),
        ("xgboost", 3, "log_odds"),
    ],
)
def test_shap_mapping_and_additivity(algorithm, version, scale, observation):
    pytest.importorskip("shap")
    samples = [{**observation, "age": 20 + i, "job": "x" if i % 2 else "y"} for i in range(24)]
    frame = pd.DataFrame(samples)
    targets = np.array([int(i >= 12) for i in range(len(frame))])
    params = {} if algorithm == "logistic" else {"n_estimators": 5, "max_depth": 2}
    pipeline = build_model(algorithm, CONSERVATIVE, params, {"threads": 1, "seed": 42}, targets)
    fit(pipeline, frame, targets)
    model = SimpleNamespace(model=pipeline, columns=CONSERVATIVE, version=version, threshold=0.4)
    explainer = ModelExplainer(
        model, frame, {"limit": 32, "background": 12, "seed": 42}, f"fixture/{version}"
    )
    item = explainer.local(samples[0])
    assert item["scale"] == scale
    assert item["version"] == str(version)
    assert item["class"] == int(item["score"] >= 0.4)
    assert item["additivity_residual"] < 1e-4
    assert {row["feature"] for row in item["contributions"]} == set(CONSERVATIVE)
    assert explainer.groups.count("job") == 2
    report = explainer.global_importance(frame)
    assert report["observations"] == len(frame)
    assert report["ranking"][0]["mean_absolute"] > 0
    with pytest.raises(ValueError):
        explainer.local({**samples[0], "duration": 5})


def test_selective_predictions_preserve_original():
    policy = SelectivePolicy("fixture", 0.05)
    near = policy.evaluate(0.42, 0.4, 1, shadow_class=0)
    assert near["decision"] == "ABSTAIN"
    assert near["original_class"] == 1 and near["disagreement"]
    assert policy.evaluate(0.49, 0.4, 1)["decision"] == "POSITIVE"
    assert policy.evaluate(0.1, 0.4, 1)["decision"] == "NEGATIVE"
    with pytest.raises(ValueError):
        policy.evaluate(float("nan"), 0.4, 1)


def test_calibration_and_coverage():
    y = np.tile([0, 1, 0, 1], 10)
    scores = np.tile([0.41, 0.8, 0.1, 0.39], 10)
    settings = {
        "bins": 5,
        "widths": [0, 0.05],
        "margin": 0.05,
        "calibration_fraction": 0.4,
        "seed": 42,
        "id": "fixture",
    }
    result = evaluate_uncertainty(y, scores, 0.4, settings)
    assert result["calibration_rows"] == [0, 16]
    assert result["evaluation_rows"] == [16, 40]
    row = result["risk_coverage"][1]["selective"]
    assert row["risk"] == 0 and row["coverage"] == 0.5
    assert row["accepted"] == 12 and row["abstained"] == 12
    assert row["class_coverage"] == {"0": 0.5, "1": 0.5}
    assert row["whole_population_recall"] == 0.5
    none = selective_metrics(y, scores, 0.4, np.zeros(len(y), dtype=bool))
    assert none["risk"] is None and none["accepted_metrics"] is None


def test_drift_contribution_sums_and_constant_bins(tmp_path):
    reference = numerical_reference([999] * 100, 10)
    numerical_result = numerical(reference, np.array([999] * 50 + [1] * 50))
    bins = numerical_contributions(numerical_result)
    assert sum(row["psi"] for row in bins) == pytest.approx(numerical_result["psi"])
    assert bins[0]["change_pp"] == 50
    category = categorical({"known": 80, "absent": 20}, ["known"] * 60 + ["new"] * 40)
    changes = categorical_contributions(category)
    assert changes[0]["category"] == "new"
    assert changes[0]["unseen"] and changes[0]["change_pp"] == 40
    assert sum(row["js"] for row in changes) == pytest.approx(category["js"])
    assert next(row for row in changes if row["category"] == "absent")["absent"]
    with pytest.raises(ValueError, match="cannot access"):
        monitoring_data(tmp_path, "final_holdout")
