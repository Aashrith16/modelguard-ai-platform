"""Local MLflow tracking and initial champion registration."""

import json
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from time import perf_counter

import mlflow
import mlflow.sklearn
import pandas as pd
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient
from sklearn.pipeline import Pipeline

from modelguard.features import CONSERVATIVE
from modelguard.modeling import probabilities

ALIAS = "champion"


def model_requirements() -> list[str]:
    packages = ("mlflow", "cloudpickle", "scikit-learn", "numpy", "scipy", "pandas", "joblib")
    try:
        xgboost = f"xgboost-cpu=={package_version('xgboost-cpu')}"
    except PackageNotFoundError:
        xgboost = f"xgboost=={package_version('xgboost')}"
    return [*(f"{package}=={package_version(package)}" for package in packages), xgboost]


def tracking(root: Path) -> MlflowClient:
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    uri = f"sqlite:///{(root / 'tracking.db').as_posix()}"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    return MlflowClient()


def experiment(client: MlflowClient, root: Path, name: str) -> str:
    found = client.get_experiment_by_name(name)
    if found:
        return found.experiment_id
    return client.create_experiment(name, artifact_location=(root.resolve() / "runs").as_uri())


def register_initial(client: MlflowClient, name: str, winner: dict, lineage: dict) -> dict:
    try:
        registered = client.get_registered_model(name)
    except MlflowException as exc:
        if exc.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        registered = None
    if registered is not None and ALIAS in registered.aliases:
        active = client.get_model_version_by_alias(name, ALIAS)
        return {"status": "existing", "version": active.version, "run_id": active.run_id}
    metadata = {
        "algorithm": winner["algorithm"],
        "features": winner["features"],
        "threshold": winner["validation"]["threshold"],
        "validation": winner["validation"],
        "lineage": lineage,
        "policy": "conservative-f1-v1",
    }
    version = mlflow.register_model(winner["model_uri"], name)
    if version.run_id != winner["run_id"]:
        raise ValueError("Registry version source run differs from selected run")
    client.set_model_version_tag(name, version.version, "modelguard.metadata", json.dumps(metadata))
    load_version(name, version.version, metadata)
    client.set_registered_model_alias(name, ALIAS, version.version)
    return {
        "status": "registered",
        "name": name,
        "alias": ALIAS,
        "version": version.version,
        "run_id": version.run_id,
        **metadata,
    }


@dataclass(frozen=True)
class RegisteredModel:
    model: Pipeline
    version: str
    threshold: float
    columns: tuple[str, ...]
    load_ms: float

    def predict(self, record: dict) -> dict:
        if not isinstance(record, dict):
            raise ValueError("A feature record must be a JSON object")
        started = perf_counter()
        score = float(probabilities(self.model, pd.DataFrame([record]))[0])
        return {
            "predicted_class": int(score >= self.threshold),
            "positive_score": score,
            "threshold": self.threshold,
            "model_version": self.version,
            "latency_ms": (perf_counter() - started) * 1000,
        }


def load_champion(client: MlflowClient, name: str) -> RegisteredModel:
    version = client.get_model_version_by_alias(name, ALIAS)
    metadata = json.loads(version.tags["modelguard.metadata"])
    return load_version(name, version.version, metadata)


def load_version(name: str, version: str, metadata: dict) -> RegisteredModel:
    started = perf_counter()
    model = mlflow.sklearn.load_model(f"models:/{name}/{version}")
    columns = tuple(metadata["features"])
    threshold = float(metadata["threshold"])
    if (
        columns != CONSERVATIVE
        or model.named_steps["contract"].columns != columns
        or not 0 < threshold <= 1
    ):
        raise ValueError("Registered model does not match the production contract")
    return RegisteredModel(model, version, threshold, columns, (perf_counter() - started) * 1000)
