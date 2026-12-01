# Docker setup

Use Docker Desktop in Linux container mode or Docker Engine with Compose v2. Run these commands from the repository root.

```powershell
docker compose -p modelguard-day6 config
docker compose -p modelguard-day6 build
docker compose -p modelguard-day6 run --rm --no-deps backend python -m modelguard.bootstrap --state /state --demo
docker compose -p modelguard-day6 up -d --wait
docker compose -p modelguard-day6 ps
```

Open the dashboard at http://localhost:8080 and API documentation at http://localhost:8000/docs. Nginx serves the compiled application, its Inter license at `/licenses/Inter-OFL.txt`, and forwards `/api/` to the backend by service name. Both published ports bind to loopback. Set `MODELGUARD_WEB_PORT` or `MODELGUARD_API_PORT` before starting Compose to avoid host port conflicts. The final evaluator and original holdout are outside the image.

The `modelguard-day6_state` named volume contains development data, MLflow tracking and artifacts, SQLite state, reference profiles and generated reports under `/state`. Use the same project name to reopen this volume. For another independent instance, set distinct host ports and choose another project name.

```powershell
docker compose -p modelguard-day6 logs --tail 50 backend frontend
docker compose -p modelguard-day6 restart backend
docker compose -p modelguard-day6 up -d --wait
docker compose -p modelguard-day6 down
```

`down` retains the volume. For a consistent backup, stop both services before copying the named volume. The following PowerShell example writes an archive under the ignored local artifacts directory. Treat the archive as sensitive application state and restore trusted archives only.

```powershell
$backupDir = (New-Item -ItemType Directory -Force artifacts/docker-backup).FullName
docker run --rm --mount type=volume,src=modelguard-day6_state,dst=/state,readonly --mount "type=bind,src=$backupDir,dst=/backup" modelguard-day6-backend tar -cf /backup/state.tar -C /state .
```

To restore, choose a new Compose project name with a fresh volume, such as `modelguard-restored`, and verify that the volume does not exist before creating it. Restore to the same internal path `/state` because MLflow records absolute artifact URIs.

```powershell
docker volume inspect modelguard-restored_state
# Continue only if Docker reports that the volume does not exist.
docker volume create modelguard-restored_state
docker run --rm --mount type=volume,src=modelguard-restored_state,dst=/state --mount "type=bind,src=$backupDir,dst=/backup,readonly" modelguard-day6-backend tar -xf /backup/state.tar -C /state
docker compose -p modelguard-restored build
docker compose -p modelguard-restored up -d --wait
```

Verify health and the restored active model before relying on the restored state. For ordinary cleanup, use `docker compose down` without volume removal. See the [fresh install guide](FRESH_INSTALL.md) for independent initialization.
