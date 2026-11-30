"""Run the Day 4.1 development experiments and fetch persisted results."""

import argparse
import json
import tomllib
from importlib.metadata import version as dependency_version
from pathlib import Path

import matplotlib.pyplot as plt

from modelguard.diagnostics import save, write_json
from modelguard.drift_diagnostics import diagnose
from modelguard.explainability import ModelExplainer
from modelguard.features import development_data, model_input, monitoring_data
from modelguard.modeling import probabilities
from modelguard.monitor_store import database, encode
from modelguard.monitoring import frozen_model, load_reference, run_simulation
from modelguard.registry import load_version, tracking
from modelguard.shadow import (
    cancel_shadow,
    evaluate_shadow,
    get_shadow,
    initialize_shadow,
    lineage_boundary,
    shadow_batch,
    start_shadow,
)


def settings(path):
    with path.open("rb") as stream:
        return tomllib.load(stream)


def load_registered(root, name, version):
    client = tracking(root)
    item = client.get_model_version(name, str(version))
    return (
        client,
        item,
        load_version(name, item.version, json.loads(item.tags["modelguard.metadata"])),
    )


def explanation_experiment(args, monitoring, config):
    train, lineage = development_data(args.data, "train")
    evaluation, validation = development_data(args.data, "validation")
    reports = []
    for number in args.versions:
        _, item, model = load_registered(args.tracking, monitoring["model"]["name"], number)
        explainer = ModelExplainer(model, train, config, item.source)
        sample = model_input(
            evaluation.sample(
                n=min(config["sample"], config["limit"], len(evaluation)),
                random_state=config["seed"],
            ),
            model.columns,
        )
        if args.record:
            local = [explainer.local(json.loads(args.record.read_text(encoding="utf-8")))]
        else:
            local = [explainer.local(row) for row in sample.iloc[:3].to_dict("records")]
        overall = explainer.global_importance(sample)
        reports.append(
            {
                "global": overall,
                "local": local,
                "shap": dependency_version("shap"),
                "background_lineage": lineage,
                "sample_lineage": validation,
                "settings": config,
                "development_only": True,
            }
        )
        figure, axes = plt.subplots(1, 2, figsize=(12, 5))
        rank = overall["ranking"][::-1]
        axes[0].barh([r["feature"] for r in rank], [r["mean_absolute"] for r in rank])
        axes[0].set_title("Global importance")
        rows = local[0]["contributions"]
        axes[1].barh([r["feature"] for r in rows], [r["contribution"] for r in rows])
        axes[1].set_title("Local signed contributions")
        figure.suptitle(f"Version {number} · {overall['scale']}")
        save(figure, args.output, f"shap-v{number}")
    write_json(args.output / "explainability.json", reports)
    return {"versions": [r["global"]["version"] for r in reports]}


def uncertainty_experiment(args, monitoring, config):
    from modelguard.uncertainty import SelectivePolicy, evaluate_uncertainty

    _, item, model = load_registered(args.tracking, monitoring["model"]["name"], args.versions[0])
    validation, lineage = development_data(args.data, "validation")
    scores = probabilities(model.model, model_input(validation, model.columns))
    values = evaluate_uncertainty(
        validation["y"].eq("yes").to_numpy(dtype=int), scores, model.threshold, config
    )
    policy = SelectivePolicy(config["id"], config["margin"])
    values.update(
        version=str(item.version),
        lineage=lineage,
        development_only=True,
        example=policy.evaluate(float(scores[-1]), model.threshold, item.version),
    )
    write_json(args.output / "uncertainty.json", values)
    figure, axes = plt.subplots(1, 2, figsize=(10, 5))
    axes[0].plot([0, 1], [0, 1], linestyle=":", color="gray")
    for name, calibration in values["calibration"].items():
        curve = calibration["curve"]
        axes[0].plot(
            [r["mean_score"] for r in curve],
            [r["event_rate"] for r in curve],
            marker=".",
            label=name,
        )
    axes[0].set(xlabel="Mean estimate", ylabel="Observed fraction", title="Reliability")
    for name in ("selective", "random"):
        curve = [r[name] for r in values["risk_coverage"] if r[name]["risk"] is not None]
        axes[1].plot(
            [r["coverage"] for r in curve], [r["risk"] for r in curve], marker=".", label=name
        )
    axes[1].set(xlabel="Coverage", ylabel="Accepted error rate", title="Risk–coverage")
    for ax in axes:
        ax.legend()
    save(figure, args.output, "uncertainty")
    return {"version": values["version"], "evaluation_rows": values["evaluation_rows"]}


def shadow_experiment(db, args, monitoring, policy):
    initial, _ = frozen_model(monitoring["model"], args.tracking)
    original = load_reference(args.reference, monitoring)
    name = monitoring["model"]["name"]
    client, item, candidate = load_registered(args.tracking, name, args.candidate)
    if str(client.get_model_version_by_alias(name, "champion").version) != str(initial.version):
        raise ValueError("Diagnostic replay requires the version 1 alias")
    if candidate.version == initial.version:
        raise ValueError("Shadow and champion versions must differ")
    boundary = lineage_boundary(client, name, candidate.version)
    frame, lineage = monitoring_data(args.data, "replay")
    if not 0 <= boundary - lineage["start"] < len(frame):
        raise ValueError("Candidate has no later observations in this replay partition")
    initialize_shadow(db)
    session = None
    batch_size = monitoring["simulation"]["batch_size"]
    windows = json.loads(item.tags["modelguard.metadata"])["lineage"]
    available = max(window["max_arrival"] for window in windows.values())
    first = max((boundary + 1 - lineage["start"]) // batch_size + 1, available + 1)
    if args.batches:
        frame = frame.iloc[: min(len(frame), (first - 1 + args.batches) * batch_size)].copy()
        monitoring["simulation"]["flush_labels"] = False

    def observe(run, sequence, champion):
        nonlocal session
        if sequence < first:
            return
        if session is None:
            session = start_shadow(
                db,
                run,
                candidate.version,
                champion.version,
                boundary,
                first,
                policy,
                mode="diagnostic",
            )
        shadow_batch(db, session, candidate, sequence)

    def finish(run, sequence):
        if session is not None:
            evaluate_shadow(db, session, sequence, finish=True)

    summary = run_simulation(
        db, initial, original, frame, lineage, "natural", monitoring, observe=observe, finish=finish
    )
    if session is None:
        raise ValueError("No shadow observations were collected")
    report = get_shadow(db, session)
    report.update(
        candidate_state=item.tags.get("lifecycle"),
        development_only=True,
        served_version=summary["model"],
        alias_after=str(client.get_model_version_by_alias(name, "champion").version),
    )
    filename = f"shadow-v{args.candidate}{'-short' if args.batches else ''}.json"
    write_json(args.output / filename, report)
    return report


def drift_experiment(db, args):
    explain_path = args.output / "explainability.json"
    reports = json.loads(explain_path.read_text(encoding="utf-8")) if explain_path.exists() else []
    importance = next((r["global"] for r in reports if r["global"]["version"] == "1"), None)
    output = []
    for scenario, feature in (("gradual", "age"), ("categorical", "job"), ("natural", "previous")):
        alert = db.execute(
            """SELECT e.run,e.sequence FROM events e JOIN runs r ON r.id=e.run
            WHERE r.scenario=? AND e.subject=? AND e.kind='FEATURE_DRIFT_DETECTED'
            AND NOT EXISTS(SELECT 1 FROM retraining_decisions d WHERE d.run=r.id)
            ORDER BY r.started,e.sequence LIMIT 1""",
            (scenario, feature),
        ).fetchone()
        if alert is None:
            raise ValueError(f"No persisted {scenario} feature alert")
        run, sequence = alert
        row = diagnose(db, run, sequence, importance=importance)
        if scenario == "natural":
            row["after_labels"] = diagnose(
                db, run, sequence, as_of=sequence + 2, importance=importance
            )["performance"]
        output.append(row)
    write_json(args.output / "drift-diagnostics.json", output)
    return {"reports": len(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("explain", "uncertainty", "shadow", "shadow-status", "shadow-cancel", "drift"),
    )
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--tracking", type=Path, default=Path("artifacts/day02"))
    parser.add_argument("--db", type=Path, default=Path("artifacts/day03/monitoring.db"))
    parser.add_argument("--output", type=Path, default=Path("reports/generated/day04_1"))
    parser.add_argument(
        "--reference", type=Path, default=Path("reports/generated/day03/reference.json")
    )
    parser.add_argument("--config", type=Path, default=Path("configs/enhancements.toml"))
    parser.add_argument("--monitoring", type=Path, default=Path("configs/monitoring.toml"))
    parser.add_argument("--versions", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--candidate", type=int, default=2)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--batches", type=int)
    parser.add_argument("--session")
    parser.add_argument("--sequence", type=int)
    parser.add_argument("--reason")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    monitoring, config = settings(args.monitoring), settings(args.config)
    if args.command == "explain":
        result = explanation_experiment(args, monitoring, config["explain"])
    elif args.command == "uncertainty":
        result = uncertainty_experiment(args, monitoring, config["uncertainty"])
    else:
        with database(args.db) as db:
            if args.command == "shadow":
                result = shadow_experiment(db, args, monitoring, config["shadow"])
            elif args.command == "drift":
                result = drift_experiment(db, args)
            else:
                initialize_shadow(db)
                if args.command == "shadow-cancel":
                    if not args.session or args.sequence is None or not args.reason:
                        parser.error("Cancellation requires session, sequence and reason")
                    cancel_shadow(db, args.session, args.sequence, args.reason)
                result = get_shadow(db, args.session)
    print(encode(result))


if __name__ == "__main__":
    main()
