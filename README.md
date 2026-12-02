# ModelGuard AI — Self-Healing ML & Intelligent Model Observability Platform

[**Open the public demo**](https://modelguard-ai-demo.onrender.com) · [GitHub repository](https://github.com/Aashrith16/modelguard-ai-platform) · [GitHub Actions](https://github.com/Aashrith16/modelguard-ai-platform/actions)

The public demo is read-only and lets visitors explore recorded benchmark, drift, lifecycle and SHAP evidence. Run the full local application for live predictions, retraining, shadow jobs and rollback. [Demo guide](docs/PUBLIC_DEMO_GUIDE.md)

Machine learning models can degrade when incoming data and outcomes move away from the training distribution. ModelGuard provides a local observability and retraining workflow that records predictions first, verifies performance when labels arrive, and keeps the serving model in place until a challenger passes independent checks.

![ModelGuard operations overview showing real development replay results](docs/assets/overview.webp)

The dashboard uses an isolated development registry and replay data. The final holdout benchmark is offline.

## Project highlights

- Numerical, categorical and prediction-score drift monitoring, input-quality validation, and delayed-label performance measurement.
- Point-in-time retraining, disjoint fit/calibration/evaluation windows, 13 champion–challenger gates, required shadow validation, and journaled promotion and rollback through the MLflow registry.
- Versioned SHAP explanations, distribution and lineage diagnostics, and experimental opt-in uncertainty and abstention.
- Seven React views backed by FastAPI and SQLite. Docker Compose provides local startup, health checks and a persistent named volume. GitHub Actions definitions cover routine checks and a manual container smoke test.

[Retraining and shadow screenshot](docs/assets/retraining-shadow.webp) · [Explainable AI screenshot](docs/assets/explainability.webp) · [All dashboard screenshots](docs/PROJECT_COMPLETION_REPORT.md#dashboard-captures)

## Architecture

```mermaid
flowchart LR
    B["Browser · seven React views"] --> N["Nginx · static files and API proxy"]
    N --> A["FastAPI · inference and operational endpoints"]
    A --> R["MLflow · local registry and model artifacts"]
    A --> S["SQLite · predictions, labels and decisions"]
    A --> E["Replay, drift and delayed-label metrics"]
    E --> S
    E --> C["Candidate training and 13 gates"]
    C --> H["Prospective shadow validation"]
    H --> L["Journaled promotion or rollback"]
    L --> R
    L --> S
    A --> X["SHAP and uncertainty diagnostics"]
    V["Compose state volume"] --- R
    V --- S
```

The Windows native setup uses a Vite development server in place of Nginx. The standalone final evaluator uses separate databases and a copy of the historical registry. [Architecture](docs/ARCHITECTURE.md) · [API](docs/API_REFERENCE.md)

## Methodology

The 41,188-row UCI Bank Marketing additional dataset is split chronologically (50% train, 15% validation, 25% development replay, 10% final holdout). The ten-feature serving contract excludes call duration and fields with uncertain availability. Training compares Logistic Regression, Random Forest and XGBoost with reusable preprocessing and chronological validation. The initial champion uses Logistic Regression at threshold 0.40. Class imbalance and changing prevalence motivate precision–recall, balanced accuracy and trivial baselines.

Monitoring compares fresh batches with a version-specific reference. Delayed labels are joined to stored predictions. Statistical drift provides evidence for eligibility, and promotion still requires support, chronological comparison, artifact validation and prospective shadow. [Dataset and attribution](docs/DATASET.md) · [Frozen protocol](docs/FINAL_EVALUATION_PROTOCOL.md)

## Measured results

### Historical development replay

| Matched post-switch metric | Static | Adaptive |
| --- | ---: | ---: |
| Pooled F1 | .2180 | .2441 |
| Pooled average precision | .1412 | .1960 |
| Cohorts with improved F1 | — | 2 of 13 |

### Final frozen-model evaluation

| Model, 4,119 observations | F1 | Average precision | ROC-AUC | Balanced accuracy |
| --- | ---: | ---: | ---: | ---: |
| Initial v1 | .6187 | .4674 | .4980 | .4981 |
| Historical approved v2 | .5211 | .5677 | .6049 | .5795 |
| Development majority negative | .0000 | .4593 | .5000 | .5000 |
| Always positive | .6295 | .4593 | .5000 | .5000 |

The random-ranking AP reference was .4593. V1 predicted positive on 95.34% of observations. V2 was a prespecified comparison and did not replace the champion.

### Final prequential operational evaluation

| Metric, 4,114 matched valid predictions | Static | Adaptive |
| --- | ---: | ---: |
| Pooled F1 | .6187 | .6187 |
| Pooled AP | .4683 | .4683 |
| Balanced accuracy | .4981 | .4981 |
| Retraining attempts / promotions | 0 / 0 | 1 / 0 |

Both systems received 4,119 observations. The strict full-population endpoint failed because the existing age rule rejected five records in each system. The amended comparison retained identical valid records across nine cohorts, all unchanged. The candidate failed the F1 gate. [Benchmark, charts and reproduction](docs/FINAL_BENCHMARK_REPORT.md)

### Controlled development experiments

| Scenario | Observed result |
| --- | --- |
| Stable reference control | Zero alerts |
| Synthetic age shift | Gradual detected after two batches, sudden after one |
| Synthetic categorical shift | Detected after one batch |
| Synthetic data-quality failure | 3,130 rejected inputs |
| Prospective shadow | 4,000 matching labels and production isolation |
| Experimental abstention | Accepted error rose from 91.26% to 92.76% |

### Local reliability

| Check | Observed outcome |
| --- | --- |
| Windows Python tests | 64 passed with historical API integration |
| Linux fixture suite | 57 passed with historical API module excluded |
| Playwright | Three Windows workflows and seven container routes |
| Docker | Real inference and SHAP, healthy startup and persisted state across restart |

## Run locally

### Docker Compose

```powershell
git clone https://github.com/Aashrith16/modelguard-ai-platform.git
cd modelguard-ai-platform
docker compose -p modelguard-demo build
docker compose -p modelguard-demo run --rm --no-deps backend python -m modelguard.bootstrap --state /state --demo
docker compose -p modelguard-demo up -d --wait
```

Open http://localhost:8080 for the dashboard or http://localhost:8000/docs for Swagger. The explicit initializer downloads checksum-verified data, prepares development partitions and trains a local model. Subsequent startup opens the persisted registry and databases. [Docker setup](docs/DOCKER_SETUP.md)

### Native Windows

Use Python 3.12 and Node 24. Install pinned dependencies, initialize an isolated state directory and configure the environment as described in the [fresh install guide](docs/FRESH_INSTALL.md). Start FastAPI from the root and run `npm ci` and `npm run dev` inside `frontend`. Open http://127.0.0.1:5173. [Historical Windows registry setup](docs/APPLICATION_SETUP.md)

### Use the dashboard

Start a development simulation in Live Monitor. Select a run, batch and feature in Drift Intelligence. Inspect version history and rollback eligibility in Model Registry. Open Retraining for job gates and shadow sessions, Explainable AI for global or local SHAP, and System Health for backend status and timing. The holdout is accessible through the dedicated offline evaluator with the committed protocol hash. [Dashboard guide](docs/FRONTEND_GUIDE.md)

## Stack and repository

Python, scikit-learn, XGBoost, SHAP, Evidently (optional), MLflow, SQLite, FastAPI, Uvicorn, React, TypeScript, Recharts, Vite, Nginx, Docker Compose, Ruff, pytest and Playwright.

- `src/modelguard/` contains training, monitoring, lifecycle, registry and API code.
- `frontend/` contains the seven dashboard views and browser tests.
- `configs/` holds data, model, monitoring and lifecycle settings.
- `scripts/` contains the dedicated final evaluator and container smoke test.
- `tests/`, `.github/workflows/` and `docs/` hold regression tests, CI definitions and evidence.

```powershell
python -m pip check
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build
npm --prefix frontend test
docker compose config --quiet
```

The Windows suite uses local historical state for seven API tests and skips those integration cases when that state is absent. Start the native services before the existing browser suite. [Hosted workflow results](https://github.com/Aashrith16/modelguard-ai-platform/actions) · [CI and test details](docs/CI_CD.md)

## Limitations and future work

The initial model discriminates weakly, and development improvements were uneven. The final replay had no promotion and its population excludes five quality rejects. The historical replays assume point-in-time feature availability and simulated label delays. Unknown repeat customers and missing calendar timestamps limit uncertainty estimation and causal interpretation. The tested abstention rule raised accepted error. Local unauthenticated endpoints, a single worker and remaining Python advisories limit deployment to a controlled demonstration. The models have no prospective commercial banking validation. Future work includes independent prospective data, uncertainty recalibration, a versioned MLflow compatibility migration and deployment security qualification. [Security and limitations](docs/SECURITY_AND_LIMITATIONS.md)

## Attribution and licensing

Bank Marketing (Moro, Rita and Cortez, 2014) is available under CC BY 4.0. This project extracts the full additional variant and creates changed column projections and chronological partitions. The source code has no assigned license. Inter Variable is distributed under the SIL Open Font License 1.1 with its bundled notice. [UCI dataset](https://archive.ics.uci.edu/dataset/222/bank%2Bmarketing) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Inter license](frontend/public/licenses/Inter-OFL.txt)
