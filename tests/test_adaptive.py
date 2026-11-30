import json
import sqlite3
import tomllib
from pathlib import Path
from types import SimpleNamespace

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import pytest

from modelguard.adaptive import ProspectiveGate, attempt, compare_runs, inspect_rows, verify_model
from modelguard.adaptive_store import initialize, operation_lock
from modelguard.drift_diagnostics import diagnose
from modelguard.features import CONSERVATIVE, monitoring_data
from modelguard.lifecycle import Lifecycle
from modelguard.modeling import build_model, fit, metrics
from modelguard.monitor_store import database, encode, now
from modelguard.monitoring import reference_profile, run_simulation
from modelguard.registry import experiment, load_champion, register_initial, tracking
from modelguard.retraining import assess, eligible_rows, promotion_gates
from modelguard.shadow import evaluate_shadow, shadow_batch, start_shadow

NAME = "modelguard-lifecycle-fixture"


@pytest.fixture
def settings():
    adaptive, monitoring = [
        tomllib.loads(Path(f"configs/{name}.toml").read_text(encoding="utf-8"))
        for name in ("retraining", "monitoring")
    ]
    adaptive["shadow_mode"] = "legacy"
    adaptive["policy"].update(
        min_labels=50,
        min_training_rows=20,
        calibration_rows=10,
        evaluation_rows=20,
        min_class=3,
        max_training_rows=50,
        cooldown=2,
    )
    monitoring["simulation"].update(batch_size=20, delay=1)
    monitoring["policy"].update(min_batch=10, min_labels=10)
    return adaptive, monitoring


def frame(size, inverted=False):
    inputs = json.loads(Path("configs/sample_record.json").read_text(encoding="utf-8"))
    records = []
    for index in range(size):
        high = index % 2 == 1
        records.append(
            {**inputs, "age": 55 if high else 25, "y": "yes" if high != inverted else "no"}
        )
    return pd.DataFrame(records)


def add_run(db, name, *, adaptive=True, scenario="natural"):
    config = {"adaptive": adaptive, "config": {"simulation": {"delay": 1}}}
    db.execute("INSERT OR IGNORE INTO profiles VALUES ('ref','{}')")
    db.execute(
        "INSERT INTO runs VALUES (?,?,?,?,'running',?,?,NULL)",
        (name, "ref", "1", scenario, now(), encode(config)),
    )
    for sequence in range(1, 6):
        db.execute(
            "INSERT INTO batches VALUES (?,?,?)", (name, sequence, encode({"quality": "stable"}))
        )


def add_predictions(db, run, *, single=False):
    for index, row in frame(80).iterrows():
        record = row.to_dict()
        y = record.pop("y") == "yes" and not single
        cohort = index // 20 + 1
        db.execute(
            "INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?)",
            (run, index, cohort, index, 0.5, 1, 0.4, encode(record)),
        )
        db.execute("INSERT INTO labels VALUES (?,?,?,?)", (run, index, cohort + 1, y))


def test_policy_temporal_isolation_and_quality(tmp_path, settings):
    config, _ = settings
    with database(tmp_path / "monitor.db") as db:
        initialize(db)
        with db:
            for name, adaptive, scenario in (
                ("a", True, "natural"),
                ("b", True, "natural"),
                ("old", False, "natural"),
                ("synthetic", True, "gradual"),
            ):
                add_run(db, name, adaptive=adaptive, scenario=scenario)
                add_predictions(db, name, single=name == "b")
        assert len(eligible_rows(db, "a", 2)) == 20
        assert len(eligible_rows(db, "a", 4)) == 60
        assert all(row["arrival"] <= 4 for row in eligible_rows(db, "a", 4))
        assert not eligible_rows(db, "old", 9)
        assert not eligible_rows(db, "synthetic", 9)
        assert assess(db, "a", 4, config).decision == "NO_QUALIFYING_ALERT"
        assert assess(db, "a", 2, config, True).decision == "INSUFFICIENT_LABELS"
        assert assess(db, "b", 4, config, True).decision == "INSUFFICIENT_CLASS_SUPPORT"
        result = assess(db, "a", 4, config, True)
        assert result.decision == "ELIGIBLE"
        ranges = [item["source_range"] for item in result.evidence["windows"].values()]
        assert ranges[0][1] < ranges[1][0] < ranges[1][1] < ranges[2][0]
        with db:
            db.execute("UPDATE predictions SET source_row=0 WHERE run='a' AND record=1")
        assert len(eligible_rows(db, "a", 4)) == 59
        with db:
            db.execute(
                "UPDATE batches SET payload=? WHERE run='a' AND sequence=4",
                (encode({"quality": "failure"}),),
            )
        assert assess(db, "a", 4, config, True).decision == "DATA_QUALITY_FAILURE"
        assert len(eligible_rows(db, "a", 5)) == 59
        with db:
            db.execute(
                "INSERT INTO retraining_jobs VALUES ('job','b',4,'REJECTED','{}',?)", (now(),)
            )
        assert assess(db, "b", 4, config, True).decision == "DUPLICATE_REQUEST"
        assert assess(db, "b", 5, config, True).decision == "COOLDOWN_ACTIVE"


def test_undefined_ranking_and_trivial_gate(settings):
    config, _ = settings
    y = np.ones(20, dtype=int)
    baseline = metrics(y, y, 0.5)
    gates = promotion_gates(baseline, baseline, baseline, {"single": {"p95_ms": 1}}, config)
    assert not gates["class_support"]
    assert not gates["ranking_floor"]
    assert not gates["nondegenerate"]
    with pytest.raises(ValueError, match="cannot access"):
        monitoring_data(Path("irrelevant"), "final_holdout")


@pytest.fixture
def registry(tmp_path, settings):
    config, monitoring = settings
    train = frame(80, inverted=True)
    y = train["y"].eq("yes").to_numpy()
    x = train.loc[:, list(CONSERVATIVE)]
    estimator = build_model("logistic", CONSERVATIVE, config["logistic"], config, y)
    fit(estimator, x, y)
    root = tmp_path / "tracking"
    client = tracking(root)
    exp = experiment(client, root, "fixture")
    baseline = metrics(np.tile([0, 1], 40), np.tile([0.7, 0.3], 40), 0.4)
    with mlflow.start_run(experiment_id=exp) as logged:
        info = mlflow.sklearn.log_model(estimator, name="pipeline", pip_requirements=[])
    record = {
        "features": CONSERVATIVE,
        "algorithm": "logistic",
        "validation": baseline,
        "run_id": logged.info.run_id,
        "model_uri": info.model_uri,
    }
    register_initial(client, NAME, record, {})
    initial = load_champion(client, NAME)
    lineage = {"start": 0, "rows": len(train), "sha256": "fixture"}
    profile = reference_profile(initial, train, lineage, {"validation": baseline}, monitoring)
    with database(tmp_path / "monitor.db") as db:
        initialize(db)
        life = Lifecycle(db, client, NAME, tmp_path / "lock.db")
        life.bootstrap(initial, profile)
        yield db, life, root, initial, profile, train


def test_fixture_promotion_recovery_and_rollback(registry, settings, monkeypatch):
    db, lifecycle, root, initial, profile, train = registry
    config, monitoring = settings
    observations = frame(140)
    lineage = {"start": 100, "rows": 140, "sha256": "controlled-label-reversal"}

    def adapt(run, sequence, model, reference):
        if sequence == 4:
            return attempt(
                db,
                lifecycle,
                model,
                reference,
                profile,
                train,
                root,
                config,
                run,
                sequence,
                manual=True,
            )
        return model, reference

    static = run_simulation(db, initial, profile, observations, lineage, "natural", monitoring)
    adaptive = run_simulation(
        db, initial, profile, observations, lineage, "natural", monitoring, adapt=adapt
    )
    jobs = inspect_rows(db, "jobs", adaptive["run_id"])
    assert len(jobs) == 1
    assert jobs[0]["status"] == "CHAMPION", jobs[0]["payload"].get("error")
    comparison = compare_runs(db, static["run_id"], adaptive["run_id"])
    assert len(comparison) == 7
    assert [row["adaptive"]["version"] for row in comparison] == ["1"] * 4 + ["2"] * 3
    assert comparison[4]["adaptive"]["metrics"]["f1"] == 1
    assert comparison[4]["static"]["metrics"]["f1"] == 0
    model, current_ref = lifecycle.active()
    assert str(model.version) == "2"
    assert current_ref["original_reference"] == profile["id"]
    assert current_ref["features"] == profile["features"]

    def verify(loaded):
        return verify_model(loaded, train.iloc[:8])

    with operation_lock(lifecycle.lock), pytest.raises(sqlite3.OperationalError):
        lifecycle.transition("ROLLBACK", "1", "Concurrent request", verify, expected="2")

    original_finish = lifecycle._finish

    def fail_store(_):
        raise sqlite3.OperationalError("injected state persistence failure")

    with monkeypatch.context() as context:
        context.setattr(lifecycle, "_finish", fail_store)
        with pytest.raises(sqlite3.OperationalError):
            lifecycle.transition("ROLLBACK", "1", "Persistence fault", verify, expected="2")
    assert lifecycle.alias() == lifecycle.state()["version"] == "2"

    def fail_alias(*args):
        raise OSError("injected alias update error")

    with monkeypatch.context() as context:
        context.setattr(lifecycle.client, "set_registered_model_alias", fail_alias)
        with pytest.raises(OSError, match="alias update error"):
            lifecycle.transition("ROLLBACK", "1", "Alias fault", verify, expected="2")
    assert lifecycle.alias() == lifecycle.state()["version"] == "2"

    original_load = lifecycle.load

    def broken(version):
        if str(version) == "1":
            raise OSError("injected unreadable artifact")
        return original_load(version)

    with monkeypatch.context() as context:
        context.setattr(lifecycle, "load", broken)
        with pytest.raises(OSError):
            lifecycle.transition("ROLLBACK", "1", "Load fault", verify, expected="2")
    assert lifecycle.alias() == "2"

    lifecycle.transition("ROLLBACK", "1", "Isolated fixture restoration", verify, expected="2")
    assert lifecycle.active()[1]["id"] == profile["id"]
    assert lifecycle.alias() == "1"
    with pytest.raises(ValueError, match="never approved"):
        lifecycle.transition("ROLLBACK", "999", "Unapproved target", verify, expected="1")

    history = inspect_rows(db, "history")
    assert [row["status"] for row in history] == [
        "APPLIED",
        "FAILED",
        "FAILED",
        "FAILED",
        "APPLIED",
    ]
    with db:
        db.execute(
            "UPDATE lifecycle_operations SET status='PENDING' WHERE id=?", (history[-1]["id"],)
        )
        db.execute("UPDATE adaptive_state SET version='2',reference=?", (current_ref["id"],))
    lifecycle.recover()
    assert lifecycle.alias() == lifecycle.state()["version"] == "1"
    assert lifecycle._finish == original_finish


@pytest.mark.parametrize(
    "failure", ["modelguard.adaptive.train_candidate", "modelguard.adaptive.mlflow.register_model"]
)
def test_training_and_registration_failures_preserve_champion(
    registry, settings, monkeypatch, failure
):
    db, lifecycle, root, initial, profile, train = registry
    config, monitoring = settings
    observations = frame(100)
    lineage = {"start": 200, "rows": 100, "sha256": "failure-fixture"}

    def broken(*args, **kwargs):
        raise OSError("injected retraining fault")

    def adapt(run, sequence, model, reference):
        if sequence == 4:
            return attempt(
                db,
                lifecycle,
                model,
                reference,
                profile,
                train,
                root,
                config,
                run,
                sequence,
                manual=True,
            )
        return model, reference

    monkeypatch.setattr(failure, broken)
    result = run_simulation(
        db, initial, profile, observations, lineage, "natural", monitoring, adapt=adapt
    )
    (job,) = inspect_rows(db, "jobs", result["run_id"])
    assert job["status"] == "FAILED"
    assert "injected retraining fault" in job["payload"]["error"]
    assert result["model"] == lifecycle.alias() == lifecycle.state()["version"] == "1"


def test_required_shadow_precedes_promotion_and_isolates_failures(registry, settings):
    db, lifecycle, root, initial, profile, train = registry
    config, monitoring = settings
    config["shadow_mode"] = "required"
    policy = tomllib.loads(Path("configs/enhancements.toml").read_text(encoding="utf-8"))["shadow"]
    policy.update(min_labels=30, min_windows=2, min_class=5, max_windows=4)
    gate = ProspectiveGate(db, lifecycle, train, profile, policy)
    observations = frame(180)
    lineage = {"start": 100, "rows": 180, "sha256": "shadow-fixture"}

    def adapt(run, sequence, model, ref):
        if sequence == 4:
            outcome = attempt(
                db, lifecycle, model, ref, profile, train, root, config, run, sequence, manual=True
            )
            assert outcome[0].version == initial.version
            assert inspect_rows(db, "jobs", run)[0]["status"] == "SHADOW_PENDING"
            with pytest.raises(ValueError, match="prospective shadow session"):
                lifecycle.transition(
                    "PROMOTION",
                    "2",
                    "Try to bypass shadow",
                    lambda m: None,
                    expected="1",
                    profile={"id": "unused", "model": {"version": "2"}},
                    run=run,
                    sequence=sequence,
                )
            return outcome
        if sequence == 5:
            evidence = evaluate_shadow(db, gate.session, sequence)
            assert evidence["result"]["labels"] == 0
        return gate.decide(run, sequence, model, ref) or (model, ref)

    result = run_simulation(
        db,
        initial,
        profile,
        observations,
        lineage,
        "natural",
        monitoring,
        observe=gate.observe,
        adapt=adapt,
        finish=gate.finish,
    )
    assert result["model"] == lifecycle.alias() == "2"
    job = inspect_rows(db, "jobs", result["run_id"])[0]
    deployment = job["payload"]["shadow"]
    assert deployment["result"]["labels"] == 40
    assert job["status"] == "CHAMPION"
    count = db.execute(
        """SELECT count(*) FROM shadow_predictions s JOIN predictions p USING (run,record)
        WHERE s.run=? AND s.champion_score=p.score AND s.source>=180""",
        (result["run_id"],),
    ).fetchone()[0]
    assert count == deployment["result"]["predictions"] == 60
    assert (
        str(
            db.execute(
                "SELECT json_extract(payload,'$.model_version') FROM batches "
                "WHERE run=? AND sequence=8",
                (result["run_id"],),
            ).fetchone()[0]
        )
        == "2"
    )

    candidate, _ = lifecycle.active()

    def broken(frame):
        raise ValueError("Injected scoring failure")

    original_score = candidate.model.predict_proba
    candidate.model.predict_proba = broken
    failed = []

    def observe(run, sequence, model):
        if sequence == 1:
            session = start_shadow(
                db, run, candidate.version, model.version, -1, 1, policy, mode="diagnostic"
            )
            shadow_batch(db, session, candidate, sequence)
            failed.append(evaluate_shadow(db, session, sequence))

    other = run_simulation(
        db, initial, profile, observations, lineage, "natural", monitoring, observe=observe
    )
    candidate.model.predict_proba = original_score
    assert other["predictions"] == 180 and other["model"] == "1"
    assert failed[0]["status"] == "SHADOW_FAILED"

    duplicate = SimpleNamespace(
        model=initial.model, version="identical", threshold=initial.threshold
    )
    gate_failures = []

    def observe_same(run, sequence, model):
        if sequence == 1:
            gate_failures.append(
                start_shadow(
                    db, run, duplicate.version, model.version, -1, 1, policy, mode="diagnostic"
                )
            )
        shadow_batch(db, gate_failures[0], duplicate, sequence)

    same = run_simulation(
        db, initial, profile, observations, lineage, "natural", monitoring, observe=observe_same
    )
    rejected = evaluate_shadow(db, gate_failures[0], same["batches"], finish=True)
    assert rejected["status"] == "SHADOW_FAILED"
    assert not rejected["result"]["gates"]["ap_gain"]
    assert same["model"] == "1" and lifecycle.alias() == "2"

    drifted = run_simulation(db, initial, profile, observations, lineage, "sudden", monitoring)
    evidence = diagnose(
        db, drifted["run_id"], 4, importance={"version": "1", "ranking": [{"feature": "age"}]}
    )
    age = next(row for row in evidence["features"] if row["feature"] == "age")
    assert age["importance_rank"] == 1 and age["distributions"]["mean_change"] == 25
    assert "percentage points" in age["summary"]
    assert evidence["performance"]["status"] == "unverified"
