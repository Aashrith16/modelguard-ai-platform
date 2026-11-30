import json
from pathlib import Path

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import pytest

from modelguard.features import CONSERVATIVE, InputContract, development_data
from modelguard.modeling import (
    build_model,
    fit,
    metrics,
    probabilities,
    select_champion,
    temporal_folds,
)
from modelguard.registry import experiment, load_champion, register_initial, tracking

CONFIG = {"seed": 42, "threads": 1}


@pytest.fixture
def inputs():
    return pd.DataFrame(
        {
            name: [30, 40, None, 50]
            if name in {"age", "pdays", "previous"}
            else ["known", "unknown", None, "known"]
            for name in CONSERVATIVE
        }
    ), np.array([0, 1, 0, 1])


@pytest.mark.parametrize("name", ["replay", "final_holdout", "raw"])
def test_protected_partition_rejected_before_io(name):
    with pytest.raises(ValueError, match="cannot access"):
        development_data(Path("missing-data"), name)


def test_development_checksum(tmp_path):
    (tmp_path / "processed").mkdir()
    (tmp_path / "processed" / "train.csv").write_text("unverified")
    (tmp_path / "manifests").mkdir()
    (tmp_path / "manifests" / "partitions.json").write_text(
        json.dumps({"partitions": {"train": {"sha256": "invalid"}}})
    )
    with pytest.raises(ValueError, match="Checksum mismatch"):
        development_data(tmp_path, "train")


@pytest.mark.parametrize("bad", ["duration", "y", "wrong"])
def test_invalid_extra_fields(inputs, bad):
    frame, _ = inputs
    with pytest.raises(ValueError, match="feature columns"):
        InputContract(CONSERVATIVE).transform(frame.assign(**{bad: 1}))


def test_invalid_types_and_missing_field(inputs):
    frame, _ = inputs
    contract = InputContract(CONSERVATIVE)
    for malformed in (
        frame.assign(age="30"),
        frame.assign(job=123),
        frame.assign(age=np.inf),
        frame.assign(age=3.2),
        frame.drop(columns="age"),
        frame.assign(age=True),
    ):
        with pytest.raises(ValueError):
            contract.transform(malformed)


def test_fit_only_training_and_unseen(inputs):
    frame, y = inputs
    model = build_model("logistic", CONSERVATIVE, {"C": 1}, CONFIG, y)
    fit(model, frame, y)
    prep = model.named_steps["prep"].named_transformers_
    median = prep["numeric"].named_steps["impute"].statistics_[0]
    assert median == 40
    assert prep["numeric"].named_steps["scale"].mean_[0] == 40
    assert "unseen" not in prep["categorical"].named_steps["encode"].categories_[0]
    scores = probabilities(model, frame.assign(job="unseen", age=1000))
    assert scores.shape == (4,) and np.all((scores >= 0) & (scores <= 1))
    assert model.named_steps["estimator"].class_weight == "balanced"
    forest = build_model("forest", CONSERVATIVE, {}, CONFIG, y)
    assert forest.named_steps["estimator"].class_weight == "balanced"
    booster = build_model("xgboost", CONSERVATIVE, {}, CONFIG, np.array([0, 0, 0, 1]))
    assert booster.named_steps["estimator"].scale_pos_weight == 3


def test_temporal_folds():
    folds = temporal_folds(np.tile([0, 1], 20), 3)
    for train, test in folds:
        assert train[-1] + 1 == test[0]
        assert train[0] == 0
    with pytest.raises(ValueError, match="lack both classes"):
        temporal_folds(np.zeros(20), 3)


def test_metric_threshold_and_undefined_cases():
    y = np.array([0, 0, 1, 1])
    scores = np.array([0.1, 0.2, 0.3, 0.8])
    assert metrics(y, scores, 0.3)["confusion_matrix"] == [[2, 0], [0, 2]]
    result = metrics(y, scores, 0.9)
    assert result["precision"] is None and result["f1"] == 0
    assert result["average_precision"] == 1
    absent = metrics(y[:2], scores[:2], 0.9)
    assert absent["roc_auc"] is None and absent["recall"] is None


def test_champion_policy():
    def row(name, contract, f1):
        return {
            "algorithm": name,
            "contract": contract,
            "reload_verified": True,
            "validation": {"f1": f1, "average_precision": f1, "precision": f1, "recall": f1},
            "latency": {"single": {"median_ms": 1}},
        }

    dummy, full = row("dummy", "conservative", 0.1), row("forest", "full", 0.9)
    eligible = row("logistic", "conservative", 0.25)
    assert select_champion([dummy, full]) is None
    assert select_champion([dummy, full, eligible]) is eligible


def test_mlflow_registry_persistence_and_predictions(inputs, tmp_path):
    frame, y = inputs
    model = build_model("logistic", CONSERVATIVE, {}, CONFIG, y)
    fit(model, frame, y)
    client = tracking(tmp_path)
    identifier = experiment(client, tmp_path, "test")
    with mlflow.start_run(experiment_id=identifier) as run:
        mlflow.log_metric("validation_f1", 0.5)
        logged = mlflow.sklearn.log_model(
            model, name="pipeline", pip_requirements=[], serialization_format="cloudpickle"
        )
    candidate = {
        "algorithm": "logistic",
        "features": CONSERVATIVE,
        "validation": {"threshold": 0.37},
        "run_id": run.info.run_id,
        "model_uri": logged.model_uri,
    }
    assert register_initial(client, "local-test", candidate, {})["status"] == "registered"
    reopened = tracking(tmp_path)
    assert reopened.get_run(run.info.run_id).data.metrics["validation_f1"] == 0.5
    champion = load_champion(reopened, "local-test")
    expected = probabilities(model, frame)
    np.testing.assert_allclose(probabilities(champion.model, frame), expected)
    prediction = champion.predict(frame.iloc[0].to_dict())
    assert prediction["predicted_class"] == int(expected[0] >= 0.37)
    assert prediction["threshold"] == 0.37
    assert register_initial(reopened, "local-test", candidate, {})["status"] == "existing"
    with pytest.raises(ValueError, match="feature columns"):
        champion.predict({})
