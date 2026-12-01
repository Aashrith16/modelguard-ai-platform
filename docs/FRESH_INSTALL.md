# Fresh installation

For Docker, follow the [Compose setup](DOCKER_SETUP.md). Its one-shot initialization command creates a fresh registry using the existing training and model selection policies. It requires network access to the pinned UCI archive. It verifies the full archive checksum in memory and materializes only the training, validation and replay partitions. The optional `--demo` flag prepares monitoring demonstrations and explanation reports on development data.

For Windows with Python 3.12 and Node 24, run from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r development-requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m modelguard.bootstrap --state artifacts/day06/fresh --demo
$env:MODELGUARD_DATA = 'artifacts/day06/fresh/data'
$env:MODELGUARD_DB = 'artifacts/day06/fresh/monitoring.db'
$env:MODELGUARD_TRACKING = 'artifacts/day06/fresh/tracking'
$env:MODELGUARD_REPORTS = 'artifacts/day06/fresh/reports'
$env:MODELGUARD_BASELINE = 'artifacts/day06/fresh/baseline.json'
.\.venv\Scripts\python.exe -m uvicorn modelguard.api:app --host 127.0.0.1 --port 8000
```

In another PowerShell window, enter `frontend` and run `npm ci`, then `npm run dev`. Use the dashboard at http://localhost:5173. Use a dedicated empty directory for first initialization. The bootstrap marker is written after model, reference and storage verification. Repeating the command verifies the initialized baseline. After a partial failure, preserve the failed state for diagnosis and initialize another empty directory.

The earlier Windows tracking database and stored runs remain available through the [Day 5 setup](APPLICATION_SETUP.md). The fresh model has its own run ID and registry lineage. Final benchmark reproduction requires the original historical Windows artifacts and the authorized offline command. Ordinary initialization prepares development data only. See the [frozen final protocol](FINAL_EVALUATION_PROTOCOL.md) and [benchmark commands](FINAL_BENCHMARK_REPORT.md).
