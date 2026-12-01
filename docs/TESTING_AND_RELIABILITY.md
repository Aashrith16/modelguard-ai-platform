# Testing and reliability

Run the following from the repository root using the pinned development environment.

```powershell
python -m pip check
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
docker compose -p modelguard-day6 config
```

From `frontend`, run `npm ci`, `npm run typecheck`, `npm run lint` and `npm run build`. The existing Playwright suite uses the native API and Vite URLs. Start those services using the [application setup](APPLICATION_SETUP.md) before running `npm test`.

With the [demo Compose stack](DOCKER_SETUP.md) up, run the following commands from the root. For custom ports, use the smoke script's `--base` and `--api` flags and set `MODELGUARD_WEB_URL` for the browser.

```powershell
python scripts/container_smoke.py --output reports/generated/day06/before.json
docker compose -p modelguard-day6 restart backend
docker compose -p modelguard-day6 up -d --wait
python scripts/container_smoke.py --previous reports/generated/day06/before.json --output reports/generated/day06/after.json
Push-Location frontend
node tests/container-smoke.mjs
Pop-Location
```

The smoke script compares actual prediction output and durable state before and after restarting, and records latency samples after warm-up. For browser screenshots, install the pinned Playwright Chromium from the frontend with `npx playwright-core install chromium`, or set `MODELGUARD_BROWSER` to an installed Chrome executable. On Windows the browser script defaults to the standard Chrome installation path.
