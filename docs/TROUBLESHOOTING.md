# Troubleshooting

- **Docker commands cannot connect.** Start Docker Desktop and switch to Linux containers. Check `docker version` and `docker compose version`.
- **A host port is occupied.** Stop the conflicting local service or set the corresponding Compose port environment variable, then use that port in browser and smoke commands.
- **The API is live with degraded readiness.** Inspect `/api/system/health` and the backend logs. Verify the selected volume and the bootstrap command's successful completion.
- **Bootstrap stopped partway through.** Check dataset connectivity, toolbox dependency availability, available storage, and training output. Preserve the partial volume and use a new Compose project with an empty state volume for another attempt.
- **An imported model cannot load.** Review the MLflow tracking database and its stored artifact URIs. Regenerate through the fresh-install workflow or restore a consistent volume under the same internal path.
- **Writes return 403 from a browser.** Check that the URL's origin is configured in `MODELGUARD_ORIGINS`, including the port. Compose constructs the default allowlist from its frontend port.
- **A page from a bookmarked route gives 404.** Check that the request reaches the Nginx frontend. It has a history fallback for application routes and a separate API proxy.
