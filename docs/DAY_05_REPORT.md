# Day 5 execution report

## A. Overall status

**COMPLETE.** The local FastAPI service and seven-page React dashboard were executed and exercised in Chrome. The application uses the existing model, monitoring, retraining and diagnostic services.

## B. Starting repository state

Started on clean `main` at `732c847`, with no Git remote. Windows 11, Python 3.12.6, Node.js 24.19.0 and npm 11.17.0. The 55 existing regressions passed before integration. The backend uses FastAPI 0.165.0, Pydantic 2.14.4, Uvicorn 0.55.0 and psutil 7.1.3. The frontend uses React 19.1.1, TypeScript 5.9.3, Vite 7.2.2, Recharts 3.4.1 and Lucide 0.468.0.

## C. Backend implementation

The FastAPI entry point delegates to the local dashboard service. Registered model resolution is cached against version, run ID and metadata. Prediction requests are typed and forbid extras. Replay, retraining, rollback and diagnostic shadow use one bounded worker. Inference and explanations use worker threads; uncached SHAP is bounded and serialized. Stop requests take effect between replay batches. The lifecycle journal and original model gates control promotions and rollback. The API bounds lists and evaluation inputs, restricts browser origins and sanitizes service failures. [Endpoint inventory](API_REFERENCE.md)

Swagger and the OpenAPI document responded successfully. Real prediction, model loading, drift and explanation requests ran against the repository's local artifacts. Preview-only process state resets when the server restarts.

## D. Frontend implementation

All seven pages share the sidebar, refresh control, accessible forms, tables, status text and route-local cancellable polling. Pending requests have loading states, empty data has explicit placeholders, and failed requests show recoverable errors.

1. **Overview** uses actual cohort measurements, registry status, latest job, lifecycle evidence and pooled and per-cohort static/adaptive results. The historical comparison preserves its uneven improvement.
2. **Live Monitor** starts and stops simulated replay, selects prior runs, paginates and filters actual predictions, and displays observed labels after release. Its separate uncertainty form keeps the binary decision and shows uncertainty indicators, risk–coverage and calibration.
3. **Drift Intelligence** selects runs, batches and features. It separates PSI from Jensen–Shannon divergence, visualizes persisted distributions and displays contributor and label context.
4. **Model Registry** inspects versions and lineage, checks pinned artifact loading and shows rejection reasons. Eligible rollback requires a reason and a separate confirmation.
5. **Retraining** loads policy evidence, job outcomes, challenger and baseline metrics, the original gates and shadow outcomes. Controls defer to backend eligibility and worker state.
6. **Explainable AI** selects a registered version, validates an observation, renders signed SHAP contributions and compares saved global rankings. The units are explicit.
7. **System Health** checks the serving system and displays measured API timing, process memory, uptime, CPU and database size alongside bounded operational events.

## E. Visual design verification

The reference guided the Obsidian sidebar, four metric cards, performance chart and lifecycle column, and lower activity and registry panels. The palette uses `#08080A`, `#C0C0C0` and `#34D399` with derived neutrals. Inter Variable is served locally. Chrome viewport checks covered 1366×768, 1920×1080 and 390×844. Desktop and mobile inspection led to shorter event IDs, single-line times and a wider drift-statistics panel. All seven pages were captured at all three widths, plus a separate rendered local SHAP explanation. The 22 actual PNG files are under [screenshots](../reports/generated/day05/screenshots/). See the [desktop Overview](../reports/generated/day05/screenshots/overview-1366.png), [mobile Overview](../reports/generated/day05/screenshots/overview-390.png) and [local contribution chart](../reports/generated/day05/screenshots/explainable-ai-local.png).

The in-app preview kernel could not start under the Windows sandbox. Browser QA and screenshots used the installed Chrome through Playwright.

## F. Actual application workflows

- **A — Startup.** Both servers started. Live HTTP checks returned 200 for frontend, health, Swagger, system health and overview. Chrome loaded all seven routes.
- **B — Live monitoring.** A browser-started natural replay was stopped after five batches. Run `f62582d9238d4b7fac74db6d1030ed33` persisted 2,500 predictions, 1,500 labels and three measured cohorts. The latest rows retained pending labels. Browser filtering produced a genuine empty result for a nonexistent version.
- **C — Drift.** Chrome showed the gradual run's age distribution. API tests selected an actually drifted batch, verified matching bin vectors and confirmed that performance was unverified without labels.
- **D — Registry.** Real versions 1–3 were retrieved. The browser opened and cancelled the rollback confirmation and disabled rejected version 3. The API rejected version 3 and restored versions 2 and 1 in sequence against copied registry and monitoring databases.
- **E — Retraining and shadow.** Actual comparator gates and stored shadow sessions were retrieved. Tests inspected all 13 gates, rejected an ineligible training request, and started and stopped an archived diagnostic shadow in copied state. The live registry resolved version 1 after validation.
- **F — Explainable AI.** Version 2 returned LinearExplainer in log odds. The API sample gave an additivity residual of approximately `8.33e-17`. Chrome rendered its signed contribution chart and retrieved version-specific global rankings.
- **G — Uncertainty.** The API and browser retrieved calibration and risk–coverage reports and exposed the opt-in policy. Tests verified that selective outputs retain the original class and score.
- **H — Failure states.** The browser displayed an intercepted HTTP 503 and recovered with Retry. API tests covered invalid inputs, disallowed origin, unavailable labels, duplicate replay conflict, ineligible lifecycle requests and holdout rejection. Early validation caught a health-status type error and asynchronous browser-selector races. These were corrected and the suites rerun.

## G. Data integrity

Operational measures come from the existing monitoring and lifecycle database, MLflow and the generated experiment evidence. Persisted comparisons remain labeled as historical development replay. There is no endpoint with a caller-supplied partition or filesystem path. An attempted holdout scenario was rejected before replay. Shadow outputs remain separate from serving. The UI displays that the tested abstention rule worsened accepted error, and shows delayed outcomes as pending. Registry mutations were verified against copied SQLite state.

## H. Testing and quality

- `.\.venv\Scripts\python.exe -m pytest --tb=short` collected and passed 61 tests, with zero failed or skipped. Six Day 5 integration tests used copied SQLite state. Starlette reported a non-blocking deprecation warning for the installed HTTPX connector.
- `npm.cmd --prefix frontend test` passed all three actual Chrome workflows. The page-render test covered 21 page-and-viewport combinations.
- `npm.cmd --prefix frontend run typecheck`, `npm.cmd --prefix frontend run lint` and `npm.cmd --prefix frontend run build` passed. The production build emitted a main and chart bundle. React Router's development directive warning did not prevent the build.
- `.\.venv\Scripts\python.exe -m ruff check .`, `.\.venv\Scripts\python.exe -m ruff format --check .` and `.\.venv\Scripts\python.exe -m pip check` passed. Ruff verified 30 formatted Python files.

## I. Local application URLs

Verified during QA:

- Dashboard at http://127.0.0.1:5173/
- FastAPI health at http://127.0.0.1:8000/health
- Swagger at http://127.0.0.1:8000/docs
- OpenAPI at http://127.0.0.1:8000/openapi.json

The backend accessed the local MLflow SQLite registry directly. The separate MLflow UI was not started in this checkpoint. [Startup guide](APPLICATION_SETUP.md)

## J. Reproduction commands

Run the two serve commands in separate PowerShell windows from the repository root.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[dev,training,explain,web]'
npm.cmd --prefix frontend ci
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& $py -m uvicorn modelguard.api:app --host 127.0.0.1 --port 8000
npm.cmd --prefix frontend run dev
npm.cmd --prefix frontend test
```

The Linux-compatible Playwright runner can take `MODELGUARD_BROWSER` for an installed browser. On Windows, it defaults to the installed Chrome path. The test suite expects the app and its generated local development artifacts.

## K. Git checkpoint

Implementation commit `40b453314738016b0d4c0155ba49d10663369d57`, **Integrate the local FastAPI service and seven-page dashboard**. Added the API and service modules, web dependency extra, React application and npm lockfile, six backend tests, three browser workflows and documentation. Updated README and the design specification. This report is a follow-up checkpoint on `main`. Staged whitespace, credential-pattern and ignored-artifact checks passed. Working tree is clean, and no remote is configured.

## L. Acceptance criteria

1. **PASS** — Existing regressions passed.
2. **PASS** — FastAPI started.
3. **PASS** — React development server started.
4. **PASS** — Swagger and OpenAPI accessible.
5. **PASS** — Actual MLflow registry data retrieved.
6. **PASS** — Actual SQLite monitoring data retrieved.
7. **PASS** — Overview functional.
8. **PASS** — Live Monitor functional.
9. **PASS** — Drift Intelligence functional.
10. **PASS** — Model Registry functional.
11. **PASS** — Retraining functional.
12. **PASS** — Explainable AI functional.
13. **PASS** — System Health functional.
14. **PASS** — Replay controls exercised.
15. **PASS** — Actual backend prediction rows retrieved.
16. **PASS** — Actual drift statistics visualized.
17. **PASS** — Actual registered model versions retrieved.
18. **PASS** — Rollback safeguards verified.
19. **PASS** — Retraining safeguards verified.
20. **PASS** — Original 13 gates intact.
21. **PASS** — Shadow results accurately displayed.
22. **PASS** — Actual local SHAP generated.
23. **PASS** — Uncertainty limitations displayed.
24. **PASS** — Final holdout protected.
25. **PASS** — Historical results labeled.
26. **PASS** — Dashboard metrics sourced from actual evidence.
27. **PASS** — Three-colour theme implemented.
28. **PASS** — Local Inter Variable verified.
29. **PASS** — Loading, empty and error states available.
30. **PASS** — TypeScript check passed.
31. **PASS** — Frontend lint passed.
32. **PASS** — Vite production build passed.
33. **PASS** — Backend tests passed.
34. **PASS** — Ruff lint and formatting passed.
35. **PASS** — Browser validation completed.
36. **PASS** — Actual screenshots captured.
37. **PASS** — Documentation updated.
38. **PASS** — Generated assets and secrets excluded from Git.
39. **PASS** — Meaningful local checkpoint created.
40. **PASS** — Execution report generated.

## M. Limitations and blockers

Version 1 is an experimental baseline. The historical comparisons and calibration are development evidence. Operations are local and one process owns the background queue. Replay cancellation occurs at batch boundaries. Global SHAP and uncertainty reports are unavailable without the corresponding saved development evidence. Non-adaptive browser QA appended monitoring runs. The copied-state lifecycle tests preserved the default version history. The in-app preview issue did not affect independent Chrome validation. The local QA servers were stopped after validation.

## N. Day 6 readiness

The application is ready for Day 6 containerization, CI/CD and reliability work after authorization. A fresh image and CI runner will need a documented way to reproduce or supply eligible development artifacts, plus a browser installation and controlled disposable lifecycle state.
