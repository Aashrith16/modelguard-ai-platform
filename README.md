# ModelGuard AI

A local MLOps portfolio project for monitoring a model, validating retraining candidates, and safely switching production versions. The seven-page dashboard connects to FastAPI, SQLite, and a local MLflow registry.

## Run the isolated Docker demo

```powershell
docker compose -p modelguard-day6 build
docker compose -p modelguard-day6 run --rm --no-deps backend python -m modelguard.bootstrap --state /state --demo
docker compose -p modelguard-day6 up -d --wait
```

Open the dashboard at http://localhost:8080 and API documentation at http://localhost:8000/docs. See the [Docker guide](docs/DOCKER_SETUP.md), [fresh install](docs/FRESH_INSTALL.md), [CI](docs/CI_CD.md), [security](docs/SECURITY_AND_LIMITATIONS.md), [testing](docs/TESTING_AND_RELIABILITY.md), [troubleshooting](docs/TROUBLESHOOTING.md), and [Day 6 execution report](docs/DAY_06_REPORT.md).

## Run Day 1 on Windows

Open PowerShell in the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m modelguard.data
.\.venv\Scripts\python.exe -m modelguard.data --verify
.\.venv\Scripts\python.exe -m pytest tests/test_data.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Python 3.12 is the supported version. Dataset preparation uses the standard library. Pytest and Ruff are development extras. The first preparation downloads the official archive and checks its pinned SHA-256. Subsequent runs reuse the archive. Outputs include a JSON manifest and a dataset report under `data/manifests/`. The Day 1 verification command checks all partitions and belongs to dataset preparation. Use the Day 2 development-only command during model development. See the [dataset notes](docs/DATASET.md) for access rules.

- [Project blueprint](docs/PROJECT_BLUEPRINT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Development roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Design system](docs/DESIGN_SYSTEM.md)
- [Day 1 report](docs/DAY_01_REPORT.md)

## Day 2 training and model registry

Use the [training commands](docs/MODEL_TRAINING.md) to verify the two development partitions, generate training-only EDA, compare seven model and feature combinations, and load the initial champion from local MLflow. Read the [feature audit](docs/FEATURE_AUDIT.md), [MLflow setup](docs/MLFLOW_SETUP.md) and [Day 2 execution report](docs/DAY_02_REPORT.md) for the production input contract and measured results.

## Day 3 monitoring

The [model diagnostics](docs/DAY_02_MODEL_DIAGNOSTICS.md) explain the weak experimental baseline and the decision to preserve its registry version. The [Day 3 execution report](docs/DAY_03_REPORT.md) includes reproduction commands and measured results for seven scenarios. See the [engine](docs/MONITORING_ENGINE.md), [drift methods](docs/DRIFT_DETECTION.md), [simulation](docs/STREAM_SIMULATION.md) and [policy](docs/MONITORING_POLICY.md) for the monitoring interfaces.

## Day 4 adaptive retraining

[Day 4 results and commands](docs/DAY_04_REPORT.md) cover the actual development replay, challenger outcomes and rollback. See the [engine](docs/SELF_HEALING_ENGINE.md), [retraining policy](docs/RETRAINING_POLICY.md), [comparison gates](docs/CHAMPION_CHALLENGER.md), [model lifecycle](docs/MODEL_LIFECYCLE.md) and [recovery](docs/ROLLBACK_AND_RECOVERY.md).

## Day 4.1 advanced diagnostics

The [checkpoint report](docs/DAY_04_1_REPORT.md) records version-specific [SHAP](docs/EXPLAINABLE_AI.md), prospective [shadow deployment](docs/SHADOW_DEPLOYMENT.md), opt-in [selective classification](docs/PREDICTION_UNCERTAINTY.md) and [drift diagnostics](docs/DRIFT_DIAGNOSTICS.md). The shadow stage is required for new adaptive promotions. The adaptive CLI's explicit `--legacy` option reproduces the original Day 4 gate policy.

## Day 5 local dashboard

Run the seven-page dashboard using the [Windows setup guide](docs/APPLICATION_SETUP.md). The application connects to the existing MLflow, SQLite, replay and on-demand explanation services. See the [API reference](docs/API_REFERENCE.md), [dashboard guide](docs/FRONTEND_GUIDE.md) and [execution report](docs/DAY_05_REPORT.md).
