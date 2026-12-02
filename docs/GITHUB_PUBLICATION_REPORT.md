# GitHub publication report

This report records the legacy repository. The active source and CI are now maintained in [ModelGuard AI Platform](https://github.com/Aashrith16/modelguard-ai-platform).

## Repository

- **Status:** Repository held private for Git author metadata remediation.
- **GitHub:** [Aashrith16/modelguard-ai](https://github.com/Aashrith16/modelguard-ai)
- **Visibility:** Public.
- **Authenticated account:** `Aashrith16`, verified through GitHub using Git Credential Manager.
- **Branch:** `main`, with `origin/main` as its upstream.
- **Origin:** `https://github.com/Aashrith16/modelguard-ai.git`.
- **Initial published commit:** `23dd119f8b197d3e54e79006da1c504ba2ea0ef6`.
- **Current remote main:** `84dc0623e452abdff0685b2e022c178e6b5d29e0`.

The repository description and all 13 requested topics were applied. GitHub serves the source and documentation. Chrome loaded the public README and its 1,440-pixel Overview screenshot, and the Mermaid iframe rendered an architecture node. GitHub returned HTTP 200 for the selected screenshots, benchmark and execution reports, API source and Inter license notice. The project runs locally and was not deployed as a public application.

## Content and scientific integrity

The prepublication audit reviewed 127 tracked paths and 187 historical blobs. No queried credential patterns, tracked holdout rows, development datasets, runtime databases, MLflow model binaries, virtual environments or node_modules were found. A Day 1 report contains a historical project directory path without a user profile path. The largest historical blob was 116,959 bytes. The source-code license remained unassigned. UCI attribution and the Inter Open Font License notice remain available.

The README and aggregate results preserve the distinction between development replay and final evaluation. Development F1 rose from 0.2180 to 0.2441 and AP from 0.1412 to 0.1960, with better F1 in 2 of 13 post-switch cohorts. Frozen v1 scored all 4,119 observations with ROC-AUC 0.4980 and F1 0.6187, below the always-positive F1 of 0.6295. The age rule rejected five inputs in replay. On 4,114 matched valid observations, predictions were identical across nine cohorts and the only challenger failed the F1 gate. No model was promoted. The original Windows tracking database, monitoring database and historical comparison retained their recorded SHA-256 hashes. [Final benchmark](FINAL_BENCHMARK_REPORT.md)

## Hosted GitHub Actions

- Initial repository checks passed frontend and Compose validation. Python setup failed because Ubuntu 26.04 did not have the pinned Python 3.12.6 build.
- Repository checks after the Python runner fix passed before the metadata rewrite, including Python dependencies, pip check, Ruff lint and formatting, pytest, npm install, TypeScript, ESLint, frontend production build and Compose configuration on `491177e86b94b0903315177c7d26f8f9df1fbb85`. The Python job now uses Ubuntu 24.04.
- Initial container integration passed image build, fresh initialization, API checks, persistence after restart and shutdown. Its Chromium step failed because Playwright 1.56.1 does not support Ubuntu 26.04. The follow-up changes only the smoke runner to Ubuntu 24.04.
- Final engineering repository checks and final engineering container integration both passed before the metadata rewrite on the tree now identified by `84dc0623e452abdff0685b2e022c178e6b5d29e0`. Repository checks ran the 57-test Linux fixture suite. Container integration verified the image build, fresh registry, inference and SHAP, equivalence after restart, and seven Playwright Chromium routes.

The two runner fixes changed workflow configuration only. The [legacy workflow records](https://github.com/Aashrith16/modelguard-ai/actions) belong to the private original repository.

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

The original public branch contained personal email metadata. The repository was made private. A metadata-only rewrite preserved the original trees, messages and timestamps before these documentation updates. Historical commit references here identify corresponding rewritten commits.
