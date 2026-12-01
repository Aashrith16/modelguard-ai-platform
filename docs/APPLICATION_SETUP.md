# Run the local application

Run from the repository root on Windows. The application consumes the artifacts prepared in Days 1–4.1. Startup does not train models, reset databases or replace the active registry version.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[dev,training,explain,web]'
npm.cmd --prefix frontend ci
```

In a backend PowerShell window:

```powershell
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
.\.venv\Scripts\python.exe -m uvicorn modelguard.api:app --host 127.0.0.1 --port 8000
```

In a frontend PowerShell window:

```powershell
npm.cmd --prefix frontend run dev
```

The application is available at http://127.0.0.1:5173/. The backend uses http://127.0.0.1:8000 and publishes Swagger at http://127.0.0.1:8000/docs. Vite proxies API requests to the backend. Optional MLflow UI:

```powershell
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///artifacts/day02/tracking.db --host 127.0.0.1 --port 5000
```

Use Ctrl+C in each process window to stop it. Stop replay from Live Monitor before backend shutdown when possible. Begin with one Uvicorn worker. Operation status is process-local, while inference and lifecycle evidence is persisted. For isolated local work, configure `MODELGUARD_DB` and `MODELGUARD_TRACKING` to compatible disposable state. Registry mutations require explicit user controls. These unauthenticated local services should stay bound to loopback. Production security, deployment and multi-worker orchestration belong to later phases.
