# Docker setup

Use Docker Desktop in Linux container mode or Docker Engine with Compose v2. Run these commands from the repository root.

```powershell
docker compose -p modelguard-day6 config
docker compose -p modelguard-day6 build
docker compose -p modelguard-day6 run --rm --no-deps backend python -m modelguard.bootstrap --state /state --demo
docker compose -p modelguard-day6 up -d --wait
docker compose -p modelguard-day6 ps
```

Open the dashboard at http://localhost:8080 and API documentation at http://localhost:8000/docs. Nginx serves the compiled application and forwards `/api/` to the backend by service name. Both published ports bind to loopback. Set `MODELGUARD_WEB_PORT` or `MODELGUARD_API_PORT` before starting Compose to avoid host port conflicts.

The `modelguard-day6_state` named volume contains development data, MLflow tracking and artifacts, SQLite state, reference profiles and generated reports under `/state`. Use the same project name to reopen this volume. For another independent instance, set distinct host ports and choose another project name.

```powershell
docker compose -p modelguard-day6 logs --tail 50 backend frontend
docker compose -p modelguard-day6 restart backend
docker compose -p modelguard-day6 up -d --wait
docker compose -p modelguard-day6 down
```

`down` retains the volume. For a consistent offline backup, stop both services before copying the named volume. Restore to the same internal path `/state` because MLflow records absolute artifact URIs. See the [fresh install guide](FRESH_INSTALL.md) for isolated initialization.
