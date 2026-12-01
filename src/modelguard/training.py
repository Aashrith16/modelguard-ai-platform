"""Run and verify the Day 2 training experiment on Windows or Linux."""

import argparse
import json
import platform
import subprocess
import sys
import tomllib
from pathlib import Path
from time import perf_counter

import joblib
import mlflow
import mlflow.sklearn
import numpy as np
from threadpoolctl import threadpool_limits

from modelguard.diagnostics import comparison, eda, evaluation_plots, write_json
from modelguard.features import CONTRACTS, development_data, model_input
from modelguard.modeling import (
    build_model,
    fit,
    latency,
    metrics,
    model_specs,
    probabilities,
    select_champion,
    tune,
)
from modelguard.registry import experiment, load_champion, register_initial, tracking


def targets(frame):
    return frame["y"].eq("yes").to_numpy(dtype=int)


def evaluate(name, contract, train, validation, config, directory):
    columns = CONTRACTS[contract]
    x_train, x_validation = model_input(train, columns), model_input(validation, columns)
    y_train, y_validation = targets(train), targets(validation)
    tuned = tune(name, columns, x_train, y_train, config)
    model = build_model(name, columns, tuned["params"], config, y_train)
    started = perf_counter()
    fit(model, x_train, y_train)
    elapsed = perf_counter() - started
    scores = probabilities(model, x_validation)
    directory.mkdir(parents=True, exist_ok=True)
    artifact = directory / "pipeline.joblib"
    joblib.dump(
        {"model": model, "threshold": tuned["threshold"], "features": columns}, artifact, compress=3
    )
    started = perf_counter()
    reloaded = joblib.load(artifact)
    reload_ms = (perf_counter() - started) * 1000
    np.testing.assert_allclose(
        probabilities(reloaded["model"], x_validation), scores, rtol=1e-7, atol=1e-9
    )
    result = {
        "algorithm": name,
        "contract": contract,
        "features": columns,
        "excluded": sorted(set(CONTRACTS["full"]) - set(columns) | {"duration", "y"}),
        "tuning": tuned,
        "validation": metrics(y_validation, scores, tuned["threshold"]),
        "default_validation": metrics(y_validation, scores, 0.5),
        "training_seconds": elapsed,
        "artifact_bytes": artifact.stat().st_size,
        "reload_verified": True,
        "artifact_load_ms": reload_ms,
        "latency": latency(model, x_validation, config),
        "reference_scores": scores[:16].tolist(),
        "reference_classes": (scores[:16] >= tuned["threshold"]).astype(int).tolist(),
        "imbalance": {
            "dummy": "prior",
            "logistic": "balanced",
            "forest": "balanced",
            "xgboost": "negative / positive within each fit",
        }[name],
        "preprocessing": "numeric median, categorical unknown and one-hot; scaling for logistic",
    }
    if name == "logistic":
        result["iterations"] = model.named_steps["estimator"].n_iter_.tolist()
    evaluation_plots(directory, y_validation, scores, result)
    return result, model


def git_revision() -> str:
    cwd = Path.cwd().resolve().as_posix()
    try:
        return subprocess.check_output(
            ["git", "-c", f"safe.directory={cwd}", "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        import hashlib

        digest = hashlib.sha256()
        for module in sorted(Path(__file__).parent.glob("*.py")):
            digest.update(module.name.encode())
            digest.update(module.read_bytes())
        return "source-sha256:" + digest.hexdigest()


def train_models(root: Path, output: Path, tracking_root: Path, config: dict) -> dict:
    started = perf_counter()
    train, train_lineage = development_data(root, "train")
    validation, validation_lineage = development_data(root, "validation")
    lineage = {"train": train_lineage, "validation": validation_lineage}
    for frame in (train, validation):
        if frame["y"].nunique() != 2:
            raise ValueError("Development partitions must both contain the two target classes")
    output.mkdir(parents=True, exist_ok=True)
    dependencies = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True)
    (output / "environment.txt").write_text(dependencies, encoding="utf-8")
    revision = git_revision()
    client = tracking(tracking_root)
    experiment_id = experiment(client, tracking_root, config["experiment"])
    results = []
    for name, contract in model_specs():
        directory = output / f"{name}-{contract}"
        with mlflow.start_run(experiment_id=experiment_id, run_name=directory.name) as run:
            with threadpool_limits(limits=config["threads"]):
                result, model = evaluate(name, contract, train, validation, config, directory)
            result["run_id"] = run.info.run_id
            mlflow.set_tags({"mlflow.source.git.commit": revision, "feature_contract": contract})
            mlflow.log_params(
                {
                    "algorithm": name,
                    "seed": config["seed"],
                    "threads": config["threads"],
                    "threshold": result["validation"]["threshold"],
                    "imbalance": result["imbalance"],
                    "train_partition": "train",
                    "validation_partition": "validation",
                    "train_sha256": train_lineage["sha256"],
                    "validation_sha256": validation_lineage["sha256"],
                    "source": train_lineage["source"]["page"],
                    **result["tuning"]["params"],
                }
            )
            logged_metrics = {
                f"validation_{key}": value
                for key, value in result["validation"].items()
                if isinstance(value, int | float)
            }
            for label, values in result["latency"].items():
                logged_metrics.update({f"{label}_{key}": value for key, value in values.items()})
            mlflow.log_metrics(
                {
                    **logged_metrics,
                    "training_seconds": result["training_seconds"],
                    "artifact_bytes": result["artifact_bytes"],
                }
            )
            info = mlflow.sklearn.log_model(
                model,
                name="pipeline",
                serialization_format="cloudpickle",
                code_paths=[str(Path(__file__).resolve().parent)],
                metadata={
                    "features": list(result["features"]),
                    "threshold": result["validation"]["threshold"],
                },
                pip_requirements=[
                    f"{package}=={version}"
                    for package, version in (
                        line.split("==", 1) for line in dependencies.splitlines() if "==" in line
                    )
                    if package.lower()
                    in {
                        "mlflow",
                        "scikit-learn",
                        "numpy",
                        "scipy",
                        "pandas",
                        "xgboost",
                        "cloudpickle",
                        "joblib",
                    }
                ],
            )
            result["model_uri"] = info.model_uri
            write_json(directory / "evaluation.json", result)
            write_json(directory / "lineage.json", lineage)
            mlflow.log_artifacts(str(directory))
            mlflow.log_artifact(str(output / "environment.txt"))
            results.append(result)
            print(f"{name}/{contract}: F1 {result['validation']['f1']:.5f}", flush=True)
    comparison(output, results)
    winner = select_champion(results)
    decision = (
        register_initial(client, config["registry_name"], winner, lineage)
        if winner
        else {"status": "no_eligible_candidate"}
    )
    if winner:
        with mlflow.start_run(run_id=winner["run_id"]):
            mlflow.log_dict(decision, "selection.json")
    report = {
        "git_revision": revision,
        "lineage": lineage,
        "config": config,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "processor": platform.processor(),
        "mlflow": mlflow.__version__,
        "duration_seconds": perf_counter() - started,
        "experiment_id": experiment_id,
        "runs": results,
        "decision": decision,
    }
    write_json(output / "comparison.json", report)
    return report


def verify(root: Path, output: Path, tracking_root: Path, config: dict) -> dict:
    report = json.loads((output / "comparison.json").read_text(encoding="utf-8"))
    client = tracking(tracking_root)
    found = client.search_runs([report["experiment_id"]])
    records = {run.info.run_id: run for run in found}
    for row in report["runs"]:
        run_id = row["run_id"]
        run = records[run_id]
        if run.info.status != "FINISHED" or "validation_f1" not in run.data.metrics:
            raise ValueError(f"Run {run_id} is incomplete")
        logged = {entry.path for entry in client.list_artifacts(run_id)}
        if not {"pipeline.joblib", "evaluation.json", "validation.png", "lineage.json"} <= logged:
            raise ValueError(f"Run {run_id} is missing required artifacts")
    result = {
        "persisted_runs": len(found),
        "verified_runs": len(report["runs"]),
        "champion": report["decision"],
    }
    if report["decision"]["status"] != "no_eligible_candidate":
        registered = load_champion(client, config["registry_name"])
        version = client.get_model_version_by_alias(config["registry_name"], "champion")
        if version.run_id != report["decision"]["run_id"]:
            raise ValueError("Active champion differs from the experiment's recorded alias")
        winner = next((row for row in report["runs"] if row["run_id"] == version.run_id), None)
        if winner is None:
            prior = mlflow.artifacts.download_artifacts(
                run_id=version.run_id, artifact_path="evaluation.json"
            )
            winner = json.loads(Path(prior).read_text(encoding="utf-8"))
        validation, lineage = development_data(root, "validation")
        if records[version.run_id].data.params["validation_sha256"] != lineage["sha256"]:
            raise ValueError("Champion verification requires its original validation partition")
        frame = model_input(validation, registered.columns).iloc[:16]
        scores = probabilities(registered.model, frame)
        np.testing.assert_allclose(scores, winner["reference_scores"], rtol=1e-7, atol=1e-9)
        np.testing.assert_array_equal(scores >= registered.threshold, winner["reference_classes"])
        result.update(
            {
                "verified_predictions": len(scores),
                "model_load_ms": registered.load_ms,
                "sample_inference": registered.predict(frame.iloc[0].to_dict()),
            }
        )
    write_json(output / "verification.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify-data", "eda", "train", "verify", "predict"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("reports/generated/day02"))
    parser.add_argument("--tracking", type=Path, default=Path("artifacts/day02"))
    parser.add_argument("--config", type=Path, default=Path("configs/training.toml"))
    parser.add_argument("--record", type=Path, help="JSON record for predict")
    args = parser.parse_args()
    with args.config.open("rb") as stream:
        config = tomllib.load(stream)
    if args.command == "verify-data":
        result = {name: development_data(args.data, name)[1] for name in ("train", "validation")}
    elif args.command == "eda":
        result = {"shape": eda(args.data, args.output / "eda")["shape"]}
    elif args.command == "train":
        result = train_models(args.data, args.output, args.tracking, config)["decision"]
    elif args.command == "verify":
        result = verify(args.data, args.output, args.tracking, config)
    else:
        if args.record is None:
            parser.error("predict requires --record")
        champion = load_champion(tracking(args.tracking), config["registry_name"])
        result = champion.predict(json.loads(args.record.read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
