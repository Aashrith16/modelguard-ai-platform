import sqlite3
import tomllib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from modelguard.drift import (
    adjust_pvalues,
    categorical,
    classify,
    histogram,
    numerical,
    numerical_reference,
    psi,
    quality,
)
from modelguard.features import monitoring_data
from modelguard.monitor_store import database, labeled, read_summary, release_label
from modelguard.monitoring import AlertState, reference_profile, run_simulation
from modelguard.replay import batches


@pytest.fixture
def config():
    with Path("configs/monitoring.toml").open("rb") as stream:
        config = tomllib.load(stream)
    config["simulation"].update(batch_size=4, onset_batch=2, delay=2)
    config["policy"].update(min_batch=2, min_labels=2)
    return config


@pytest.fixture
def sample():
    return pd.DataFrame(
        {
            "age": [30, 40, 30, 40, 30, 40, 30, 40, 30],
            "job": ["admin."] * 9,
            "y": ["yes", "no"] * 4 + ["no"],
        }
    )


class ScoreModel:
    classes_ = [0, 1]

    def predict_proba(self, frame):
        positive = np.where(frame["age"] >= 35, 0.7, 0.2)
        return np.column_stack((1 - positive, positive))


@pytest.fixture
def setup(sample, config):
    model = SimpleNamespace(model=ScoreModel(), columns=("age", "job"), threshold=0.4, version=1)
    lineage = {"start": 10, "partition": "fixture", "sha256": "fixture", "rows": len(sample)}
    profile = reference_profile(
        model, sample, lineage, {"validation": {"balanced_accuracy": 0.6}}, config
    )
    return model, lineage, profile


def test_constant_and_extreme_bins():
    ref = numerical_reference([999] * 100, 10)
    assert len(ref["edges"]) == 2
    assert histogram([0, 999, 10000], ref["edges"]) == [1, 1, 1]
    assert psi(ref["counts"], ref["counts"]) == 0
    assert numerical(ref, [0] * 100)["psi"] > 0.25
    assert numerical(ref, [0] * 100)["ks"] == 1


def test_categorical_and_adjustment():
    assert categorical({"a": 10}, "aaaaaaaaaa")["js"] == 0
    assert categorical({"a": 10}, "bbbbbbbbbb")["js"] == 1
    stats = {"a": {"p": 0.01}, "b": {"p": 0.04}, "c": {"p": 0.03}}
    adjust_pvalues(stats)
    assert [stats[key]["p_adjusted"] for key in ("a", "b", "c")] == [0.03, 0.04, 0.04]


def test_reference_and_prediction_drift(setup, sample, config):
    _, _, ref = setup
    assert ref["features"]["age"]["stats"]["count"] == 9
    assert classify(sample.iloc[:1], np.array([0.2]), ref, config["policy"])["prediction"] is None
    shifted = sample.assign(age=70, job="unseen")
    result = classify(shifted, np.full(len(sample), 0.95), ref, config["policy"])
    assert result["features"]["job"]["unseen"] == ["unseen"]
    assert result["prediction"]["status"] == "drift"
    assert result["features"]["age"]["edges"] == ref["features"]["age"]["edges"]


@pytest.mark.parametrize(
    "record",
    [
        None,
        {"job": "ok"},
        {"age": float("nan"), "job": "ok"},
        {"age": float("inf"), "job": "ok"},
        {"age": 0, "job": "ok"},
        {"age": 42.5, "job": "ok"},
        {"age": "42", "job": "ok"},
        {"age": 42, "job": ""},
    ],
)
def test_invalid_record(record):
    assert quality(record, ("age", "job"))


def test_quality_preserves_outlier_and_unseen():
    assert not quality({"age": 110, "job": "new"}, ("age", "job"))


def test_replay_deterministic_and_partial(sample, config, setup):
    model, lineage, _ = setup
    args = (sample, model.columns, lineage, "sudden", config["simulation"])
    first = list(batches(*args))
    assert first == list(batches(*args))
    assert [len(rows) for _, rows, _ in first] == [4, 4, 1]
    assert [row[1] for _, rows, _ in first for row in rows] == list(range(10, 19))
    assert all(row[3] is None for _, rows, _ in first for row in rows)
    assert first[0][1][0][2]["age"] == 30
    assert first[1][1][0][2]["age"] == 55


def test_external_labels_requested_only_after_committed_predictions(
    tmp_path, sample, config, setup
):
    model, lineage, profile = setup
    path = tmp_path / "evaluation.db"
    released = []

    def target(record):
        with sqlite3.connect(path) as reader:
            predicted = reader.execute("SELECT count(*) FROM predictions").fetchone()[0]
        assert predicted == len(sample)
        released.append(record)
        return int(sample.iloc[record]["y"] == "yes")

    with database(path) as db:
        run_simulation(
            db,
            model,
            profile,
            sample.drop(columns="y"),
            lineage,
            "natural",
            config,
            label_source=target,
        )
        assert db.execute("SELECT count(*) FROM labels WHERE arrival < 3").fetchone()[0] == 0
    assert released == list(range(len(sample)))


def test_sustained_alerts_rearm():
    state = AlertState(2)
    assert not state.update({"age": True})
    assert state.update({"age": True}) == {"age"}
    assert not state.update({"age": True})
    assert not state.update({})
    assert not state.update({"age": True})
    assert state.update({"age": True}) == {"age"}


def test_persistence_labels_and_run_isolation(tmp_path, config, sample, setup):
    model, lineage, profile = setup
    path = tmp_path / "monitor.db"
    with database(path) as db:
        first = run_simulation(db, model, profile, sample, lineage, "natural", config)
        second = run_simulation(db, model, profile, sample, lineage, "natural", config)
        assert first["run_id"] != second["run_id"]
        assert first["labels"] == first["received"] == 9
        assert first["batches"] == 3
        assert first["performance"][0]["arrival"] == 3
        assert first["performance"][0]["cohort"] == 1
        assert not labeled(db, first["run_id"], 1, 1, 2)
        assert not release_label(db, first["run_id"], 0, 20, 1, 2)
    with database(path) as db:
        assert len(read_summary(db)) == 2
        assert db.execute("SELECT count(*) FROM predictions").fetchone()[0] == 18
        assert db.execute("SELECT count(*) FROM labels").fetchone()[0] == 18
        assert db.execute("SELECT count(*) FROM profiles").fetchone()[0] == 1


def test_stop_and_future_label_guard(tmp_path, config, sample, setup):
    model, lineage, profile = setup
    with database(tmp_path / "monitor.db") as db:
        progress = []

        def stop():
            progress.append(read_summary(db)[0])
            return len(progress) == 2

        result = run_simulation(db, model, profile, sample, lineage, "natural", config, stop=stop)
        assert progress[0]["batches"] == 0 and progress[0]["total_batches"] == 3
        assert progress[1]["batches"] == 1 and progress[1]["received"] == 4
        run = result["run_id"]
        assert result["status"] == "stopped" and result["pending"] == 4
        assert result["labels"] == 0
        assert not release_label(db, run, 0, 2, 1, 2)
        assert not release_label(db, run, 99, 3, 1, 2)
        assert release_label(db, run, 0, 3, 1, 2)
        assert not release_label(db, run, 0, 3, 0, 2)
        assert len(labeled(db, run, 1, 1, 3)) == 1
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO labels VALUES (?, 999, 3, 0)", (run,))


def test_holdout_rejected_before_io(tmp_path):
    with pytest.raises(ValueError, match="Day 3 cannot access"):
        monitoring_data(tmp_path, "final_holdout")
