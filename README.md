# ModelGuard AI

A local MLOps portfolio project for monitoring a model, validating retraining candidates, and safely switching production versions. Day 1 implements reproducible UCI Bank Marketing dataset preparation. Model training, monitoring, API and dashboard are scheduled in the roadmap.

## Run Day 1 on Windows

Open PowerShell in the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m modelguard.data
.\.venv\Scripts\python.exe -m modelguard.data --verify
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Python 3.12 is the supported version. Dataset preparation uses the standard library. Pytest and Ruff are development extras. The first preparation downloads the official archive and checks its pinned SHA-256. Subsequent runs reuse the archive. Outputs include a JSON manifest and a dataset report under `data/manifests/`. See [dataset notes](docs/DATASET.md) for the feature contract and final evaluation access rules.

- [Project blueprint](docs/PROJECT_BLUEPRINT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Development roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Design system](docs/DESIGN_SYSTEM.md)
- [Day 1 report](docs/DAY_01_REPORT.md)
