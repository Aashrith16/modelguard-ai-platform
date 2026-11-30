# Local MLflow tracking and registry

Day 2 uses MLflow 3.5.1, SQLite at `artifacts/day02/tracking.db`, and local artifact storage rooted at `artifacts/day02/runs`. It writes seven runs per training invocation to `modelguard-baseline-training`. MLflow stores the fitted preprocessing and classifier in its sklearn model flavor. The version metadata stores the class threshold, feature schema, evaluation metrics, selection policy and lineage. The run also contains a standalone threshold-bearing Joblib bundle.

The training extra pins SQLAlchemy 2.0.44 because MLflow 3.5.1 imports a pool class removed from the resolved SQLAlchemy 2.1 release.

Start the UI from the repository root after running training.

```powershell
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///artifacts/day02/tracking.db --host 127.0.0.1 --port 5000
```

Open http://127.0.0.1:5000. The local module does not require the UI server to be running. MLflow uses absolute artifact URIs at creation, so moving the workspace can require generating a new local tracking directory. Load only trusted locally produced serialized models. For Day 4, consume the version-resolved interface in `modelguard.registry`. [MLflow registry workflow](https://mlflow.org/docs/3.5.1/ml/model-registry/workflow/)
