# GitHub publication report

## Repository

- **Status:** Public repository created and pushed. Further publication paused after a Git author metadata finding.
- **GitHub:** [Aashrith16/modelguard-ai](https://github.com/Aashrith16/modelguard-ai)
- **Visibility:** Public.
- **Authenticated account:** `Aashrith16`, verified through GitHub using Git Credential Manager.
- **Branch:** `main`, with `origin/main` as its upstream.
- **Origin:** `https://github.com/Aashrith16/modelguard-ai.git`.
- **Initial published commit:** `f6314f7f34c07a19147f6e527f06f10a61c7e3d8`.
- **Current remote main:** `c70f90d7641bde070a450cb01bfc56fd4ace5e54`.

The repository description and all 13 requested topics were applied. GitHub serves the source and documentation. Chrome loaded the public README and its 1,440-pixel Overview screenshot, and the Mermaid iframe rendered an architecture node. GitHub returned HTTP 200 for the selected screenshots, benchmark and execution reports, API source and Inter license notice. The project runs locally and was not deployed as a public application.

## Content and scientific integrity

The prepublication audit reviewed 127 tracked paths and 187 historical blobs. No queried credential patterns, tracked holdout rows, development datasets, runtime databases, MLflow model binaries, virtual environments or node_modules were found. A Day 1 report contains a historical project directory path without a user profile path. The largest historical blob was 116,959 bytes. The source-code license remained unassigned. UCI attribution and the Inter Open Font License notice remain available.

The README and aggregate results preserve the distinction between development replay and final evaluation. Development F1 rose from 0.2180 to 0.2441 and AP from 0.1412 to 0.1960, with better F1 in 2 of 13 post-switch cohorts. Frozen v1 scored all 4,119 observations with ROC-AUC 0.4980 and F1 0.6187, below the always-positive F1 of 0.6295. The age rule rejected five inputs in replay. On 4,114 matched valid observations, predictions were identical across nine cohorts and the only challenger failed the F1 gate. No model was promoted. The original Windows tracking database, monitoring database and historical comparison retained their recorded SHA-256 hashes. [Final benchmark](FINAL_BENCHMARK_REPORT.md)

## Hosted GitHub Actions

- [Initial repository checks](https://github.com/Aashrith16/modelguard-ai/actions/runs/46725884041) passed frontend and Compose validation. Python setup failed because Ubuntu 26.04 did not have the pinned Python 3.12.6 build.
- [Repository checks after the Python runner fix](https://github.com/Aashrith16/modelguard-ai/actions/runs/46726266693) passed Python dependencies, pip check, Ruff lint and formatting, pytest, npm install, TypeScript, ESLint, frontend production build and Compose configuration on `4b5acc82123ac8a7b0874a4b4cb0cf30a717bdad`. The Python job now uses Ubuntu 24.04.
- [Initial container integration](https://github.com/Aashrith16/modelguard-ai/actions/runs/46725968444) passed image build, fresh initialization, API checks, persistence after restart and shutdown. Its Chromium step failed because Playwright 1.56.1 does not support Ubuntu 26.04. The follow-up changes only the smoke runner to Ubuntu 24.04.
- [Final engineering repository checks](https://github.com/Aashrith16/modelguard-ai/actions/runs/46726769031) and [final engineering container integration](https://github.com/Aashrith16/modelguard-ai/actions/runs/46726767399) both passed on `c70f90d7641bde070a450cb01bfc56fd4ace5e54`. Repository checks ran the 57-test Linux fixture suite. Container integration verified the image build, fresh registry, inference and SHAP, equivalence after restart, and seven Playwright Chromium routes.

The two runner fixes changed workflow configuration only. The report was saved locally, and the badge was held back. No additional workflow run was triggered by this report.

## Local startup

For native Windows, use Python 3.12 and Node 24 to install the locked environments. Initialize a dedicated development state and configure FastAPI as described in the setup guide. Run `npm ci` and `npm run dev` in `frontend`. Open the dashboard on localhost port 5173. [Windows fresh install](FRESH_INSTALL.md)

For Docker, run these commands from the repository root. Open the dashboard on localhost port 8080 and Swagger on localhost port 8000.

```powershell
docker compose -p modelguard-demo build
docker compose -p modelguard-demo run --rm --no-deps backend python -m modelguard.bootstrap --state /state --demo
docker compose -p modelguard-demo up -d --wait
```

## Remaining limitations

Python advisories remain in MLflow, cryptography and PyArrow. The dependency changes needed to address them require compatibility testing. The historical benchmark shows weak discrimination and no final adaptive gain. Abstention increased accepted error in the development experiment. The application remains a localhost demonstration without commercial deployment validation. [Advisories and exposure](PYTHON_ADVISORIES.md) · [Security and limitations](SECURITY_AND_LIMITATIONS.md)

The file-content audit omitted Git author and committer metadata before the push. The follow-up metadata check found one consumer email address that could not be verified as public on GitHub. The address is omitted here. The history containing it is already public. The automatic approval review rejected switching the repository to private because the task authorized public visibility. That setting remains public. No history was rewritten or force-pushed.

The local `main` tracks `origin/main` and contains this local report. The [remote branch](https://github.com/Aashrith16/modelguard-ai/commits/main/) remains at the verified engineering commit. Containment requires separate approval to make the repository private. Removing the address requires separate approval to replace the authored history with a privacy-safe author address and update the remote. Copies or caches from the public interval may retain the original metadata.
