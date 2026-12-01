"""Explicit initialization for a dedicated Windows directory or container volume."""

import argparse
import json
import tomllib
from argparse import Namespace
from pathlib import Path

from modelguard.adaptive_store import initialize
from modelguard.data import atomic_write, prepare
from modelguard.enhancements import explanation_experiment, uncertainty_experiment
from modelguard.features import monitoring_data
from modelguard.lifecycle import Lifecycle
from modelguard.monitor_store import database, encode
from modelguard.monitoring import frozen_model, load_reference, reference_profile, run_simulation
from modelguard.registry import tracking
from modelguard.shadow import initialize_shadow
from modelguard.training import train_models, verify


def config(name):
    return tomllib.loads(Path(f"configs/{name}.toml").read_text(encoding="utf-8"))


def bootstrap(state: Path, demo: bool):
    state = state.resolve()
    data, registry, reports = (state / name for name in ("data", "tracking", "reports"))
    marker = state / "baseline.json"
    ref = reports / "day03/reference.json"
    db_path = state / "monitoring.db"
    monitor = config("monitoring")
    if marker.exists():
        monitor["model"] = json.loads(marker.read_text(encoding="utf-8"))
        model, _ = frozen_model(monitor["model"], registry)
        load_reference(ref, monitor)
        print(f"Already initialized. Baseline version {model.version}", flush=True)
        return
    state.mkdir(parents=True, exist_ok=True)
    if any(item.name != ".volume" for item in state.iterdir()):
        raise ValueError("Use a fresh dedicated directory. Existing files were preserved.")
    print("Preparing checksum-verified development partitions", flush=True)
    prepare(data, config("data"), development=True)
    print("Fitting and recording the initial model in a new registry", flush=True)
    training = config("training")
    report = train_models(data, reports / "day02", registry, training)
    decision = report["decision"]
    if decision["status"] != "registered":
        raise RuntimeError("No baseline met the established selection policy")
    verified = verify(data, reports / "day02", registry, training)
    monitor["model"] = {key: decision[key] for key in ("name", "version", "run_id", "threshold")}
    model, meta = frozen_model(monitor["model"], registry)
    frame, lineage = monitoring_data(data, "train")
    profile = reference_profile(model, frame, lineage, meta, monitor)
    atomic_write(ref, encode(profile).encode())
    with database(db_path) as db:
        initialize(db)
        initialize_shadow(db)
        Lifecycle(
            db,
            tracking(registry),
            monitor["model"]["name"],
            db_path.with_suffix(".lifecycle-lock.db"),
        ).bootstrap(model, profile)
        if demo:
            incoming, replay_lineage = monitoring_data(data, "replay")
            for scenario in ("natural", "gradual"):
                replay = run_simulation(
                    db, model, profile, incoming, replay_lineage, scenario, monitor
                )
                print(f"Created {scenario} demonstration run {replay['run_id']}", flush=True)
    if demo:
        output = reports / "day04_1"
        output.mkdir(parents=True, exist_ok=True)
        options = Namespace(
            data=data, tracking=registry, versions=[model.version], record=None, output=output
        )
        enhancements = config("enhancements")
        explanation_experiment(options, monitor, enhancements["explain"])
        uncertainty_experiment(options, monitor, enhancements["uncertainty"])
    atomic_write(marker, encode(monitor["model"]).encode())
    print(
        f"Initialized version {model.version}; verified {verified['verified_predictions']} "
        "reloaded predictions",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    bootstrap(args.state, args.demo)


if __name__ == "__main__":
    main()
