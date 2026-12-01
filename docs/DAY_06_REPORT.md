# Day 6 execution report

## A. Overall status

Day 6 implementation and local validation are complete. The isolated Docker deployment passed real model loading, prediction, explanation, restart and browser checks. Hosted CI and public deployment remain unverified.

## B. Repository and environment verification

The repository started on clean `main` at `557e0da` with no Git remote. The Windows host used an Intel Core i9-13900HX (24 cores, 32 logical processors), approximately 15.7 GiB memory and approximately 279 GB free on the D drive. Installed versions were Python 3.12.6, Node 24.19.0, npm 11.17.0, Git 2.46.2, Docker Engine 27.2.0 in Linux mode, and Compose v2.29.2-desktop.2. The historical SQLite registry resolved champion version 1 and contained three registered versions.

## C. Dependency reproducibility

`runtime-requirements.txt` pins direct and transitive runtime dependencies. Development tooling and API test dependencies are in `development-requirements.txt`. Python is constrained to 3.12 and the packaging backend is pinned. Linux uses the CPU-only XGBoost 3.0.5 distribution and Gunicorn for MLflow's platform dependency. Windows retains XGBoost 3.0.5, Waitress and pywin32. Model training and explanations exercise scikit-learn 1.7.2, MLflow 3.5.1 and SHAP 0.51.0. `pip check` passed in a fresh Windows virtual environment and the running Linux container. Optional Evidently produced the development batch 21 report using the separate Day 3 environment, with NumPy warnings for constant inputs.

Node 24.19.0 consumes the checked-in npm lockfile. Security patches updated React Router DOM to 7.18.7, Vite to 7.3.8 and typescript-eslint to 8.74.0 without major-version changes.

## D. Docker architecture

The two digest-pinned builds package a non-root Python backend and a non-root Nginx frontend. Compose publishes loopback ports 8000 and 8080 by default. Nginx serves the SPA and routes API traffic to Docker service DNS. Both images have health checks, and frontend startup depends on backend liveness. Compose gives the backend 40 seconds to shut down. MLflow tracking and artifacts, SQLite application state, references, development data and reports persist under `/state`. See [Docker setup](DOCKER_SETUP.md).

## E. Docker execution

Both images built successfully with `docker compose -p modelguard-day6-verified build`. The initial build had timed out fetching a GPU collective library. The Linux CPU-only XGBoost distribution removes that download. Initial bootstrap then exposed MLflow's requirement for a writable default artifact directory. The tested image provisions that directory, while registered run artifacts live in the named volume. The partial volume from the first bootstrap was retained. The verified run used a second, empty named volume.

Set `MODELGUARD_WEB_PORT=18080` and `MODELGUARD_API_PORT=18000` in the validation shell because host port 8000 was occupied. Ran `docker compose -p modelguard-day6-verified up -d --wait` and `ps`. Both services reported healthy. The frontend at http://127.0.0.1:18080 and Swagger at http://127.0.0.1:18000/docs were reachable. A prediction proxied through Nginx returned class 1, score 0.486469901238492 and threshold 0.4. The same record repeated in a 16-record batch matched the single response, and the SHAP additivity check passed.

`scripts/container_smoke.py` saved and compared responses before and after `docker compose restart backend`. Registry records, active run and threshold, prediction count, scores, recent events, and both run IDs matched. `docker compose down` removed both services and their network, and a subsequent recreation reopened the same volume. The final `down` retained the named volume.

An offline backup produced a 23,162,880-byte archive. Restoring it into a new named volume at `/state` preserved the registered baseline and monitoring reference. The initializer recognized the restored baseline without retraining.

## F. Fresh-install initialization

`python -m modelguard.bootstrap --state <dedicated-directory> --demo` prepares checksum-verified development data, evaluates the seven established model and feature combinations, reloads the selected baseline and prepares monitoring, lifecycle and shadow storage. Demo mode adds natural and gradual development runs and version-specific explanation and uncertainty reports. Both Windows and the clean Docker volume initialized successfully and compared 16 reloaded predictions apiece. Docker generated 20,594 train, 6,178 validation and 10,297 replay rows. The fresh volume contains these three partitions and no raw or holdout directories. A repeat Docker initialization reported “Already initialized. Baseline version 1.” See [fresh installation](FRESH_INSTALL.md).

## G. MLflow portability

The original Windows tracking and registry URI points to `artifacts/day02/tracking.db`, with run artifacts recorded as absolute Windows file URIs. The Linux default uses `sqlite:////state/tracking/tracking.db` and `file:///state/tracking/runs`. The original champion run was `1405c23f922746edafe924034e428d50`, the fresh Windows model run was `93865356c963412dbc64f30445dab673`, and the benchmark's fresh Linux model run was `66fd2f3a62a842069f22efd914965064`. Each registry identifies its own version 1. Both isolated registries loaded the conservative logistic pipeline at threshold 0.4. The same sample classified as 1 in both with an absolute score difference of `2.22e-16`, below `1e-9`. Logged model requirements use the XGBoost distribution installed on each platform.

## H. CI/CD

`checks.yml` runs Python dependencies and quality checks, fixture-based tests, frontend type checking, lint and build, and Compose validation. Windows-native tests that require historical artifacts ran locally against copied databases. The manual `container-smoke.yml` workflow bootstraps an isolated Linux volume, tests real API calls and restart, and checks all seven pages with Chromium. Both files parsed as YAML and job keys were verified. Hosted GitHub Actions execution is **NOT VERIFIED** pending publication. See [CI/CD](CI_CD.md).

## I. Security review

The local deployment uses loopback ports, non-root containers, bounded API payloads and pagination, a single operation worker, parameterized SQLite queries, sanitized operational errors and an explicit browser write-origin allowlist. ZIP input is size-bounded and read through exact allowlisted member names. Model artifact provenance depends on control of the local registry and volume. MLflow's tracking server is not published. Login, TLS, deployment hardening and internet exposure require a separate review. See [security and limitations](SECURITY_AND_LIMITATIONS.md).

The npm advisory count fell from 10 (three high and seven moderate) to zero. The Windows requirements and installed Linux Python audits each reported 56 advisory entries across MLflow 3.5.1 (47), cryptography 46.0.7 (7) and PyArrow 21.0.0 (2). The Linux output had 30 distinct advisory IDs across those packages after removing duplicates. MLflow 3.5.1 constrains cryptography to below 47 and PyArrow below 22. The observed fixes exceeded those constraints. Preserving historical model compatibility requires qualifying a coordinated upgrade. Package scans do not cover system or base-image advisories. The Nginx proxy caps request bodies at 256 KiB, and the direct loopback API validates payload sizes by schema after parsing.

## J. Integration and recovery testing

Native API regressions exercised invalid payloads and origins, replay conflict and cancellation, delayed labels, feature distributions, actual SHAP, experimental uncertainty, retraining eligibility and all 13 comparator gates, diagnostic shadow start and stop, rejection of version 3 and rollback between versions 1 and 2 in isolated state. Fault injection exercised unavailable registry storage, inaccessible SQLite, an injected SHAP failure and subsequent prediction recovery. Chrome displayed an HTTP 503 and recovered via Retry. The native test did not mutate the source registry.

The Docker demo recorded 10,297 predictions in 21 batches for each scenario. All 10,297 natural labels arrived with the simulation's documented delay and flush. Gradual replay withheld all labels and detected the targeted drift two batches after onset. Statistical diagnostics for age were verified through the proxied API. A separate Docker replay reached two committed batches in 2.30 seconds. Stopping the backend during replay persisted run `84de9e6c67ba48de8c0b4b98ebb10fda` with status `stopped` and both batches. The rebuilt container process could read that run.

An adaptive natural replay in the restored Docker volume produced two actual jobs and two shadow sessions. The batch 8 challenger failed shadow evaluation. The batch 14 challenger passed shadow evaluation and became version 3 of the restored registry. Complete retraining and shadow API responses and the active champion response were identical after restarting the container. The original Windows registry still resolves version 1. The newly promoted Linux version 3 belongs to a separate lineage from the historical rejected Windows version 3.

## K. Performance measurements

The container smoke samples sequential requests through Nginx after one warm-up each. It collects 12 observations per overview, single-record prediction, and 16-record batch, and four SHAP requests. p95 uses the nearest rank. These bounded timings are for the local Docker Desktop environment.

- Overview median 26.52 ms and p95 49.50 ms. Single prediction 17.25 ms and 43.21 ms. Batch of 16 15.98 ms and 39.27 ms. SHAP HTTP 22.41 ms and 22.49 ms, with a reported explanation compute time of 12.27 ms in the response. The warmed SHAP request may use cached results.
- Natural replay took 1.33 seconds for 21 batches, with prediction median 7.92 ms and p95 9.38 ms per batch. Gradual replay took 0.93 seconds, with median 7.90 ms and p95 9.03 ms per batch. Configured batch size was 500.
- Creating both services against an initialized volume took 29.09 seconds with `docker compose up -d --wait`, including health-check polling. Compose reported the backend healthy 5.91 seconds after the restart command completed. Idle Docker sampled 242.1 MiB backend and 25.32 MiB frontend at 0.18% and 0.00% CPU. Backend process RSS during initial smoke was approximately 378 MiB, measured independently by the API.
- Docker-reported image sizes were 349,700,543 bytes for backend and 23,292,013 bytes for frontend. Local smoke JSON and logs are under `reports/generated/day06/`.

## L. Frontend regression results

Native Chrome rendered Overview, Live Monitor, Drift Intelligence, Model Registry, Retraining, Explainable AI and System Health at 1366×768, 1920×1080, and 390×844. Replay controls, drift visualization, signed SHAP chart, retry and rollback confirmation passed. The checked-in styling, layout and locally served Inter font are unchanged. Native screenshots are under `reports/generated/day06/native/`.

Containerized Chrome passed all seven direct routes, nested refresh on Drift Intelligence, chart rendering, network-backed health, loaded Inter, mobile navigation and horizontal fit. The global page and browser console error lists were empty. After the Linux model packaging fix, a clean `modelguard-day6-final` project repeated bootstrap, API smoke, restart and Chrome successfully. Its seven desktop screenshots and mobile overview are under [container screenshots](../reports/generated/day06/final-screenshots/).

## M. Testing and code quality

`python -m pytest -q` passed 63 tests without failures or skips in the original and isolated Windows environments. Starlette emitted one TestClient deprecation warning. `python -m ruff check .` and `python -m ruff format --check .` passed. `npm ci`, `npm run typecheck`, `npm run lint`, `npm run build`, and `npm test` passed, including all three Playwright workflows. Vite reported ignored client directives in upstream React Router code during the successful production build. `docker compose config --quiet` validated the Compose configuration. [Test commands](TESTING_AND_RELIABILITY.md)

The Linux image ran all 56 fixture-based tests with `python -m pytest --ignore=tests/test_web_api.py -q -p no:cacheprovider`. The first Linux run caught three retraining failures because the MLflow logging path queried metadata for the full XGBoost distribution. The shared model dependency list now detects `xgboost-cpu` when installed. The final Linux run passed all 56 tests without failures or skips, and the adaptive Docker replay reached both shadow outcomes.

## N. Data and lifecycle integrity

Fresh initialization processes train, validation and replay rows only. It checks the original archive and CSV byte digests in memory and persists only the development CSVs. It does not decode, parse, profile or evaluate protected rows. Earlier partitions, historical results and registry versions 1–3 remain in the original installation. The original champion alias resolves to version 1. Promotion policy, all 13 gates and the opt-in uncertainty default remain as in Day 5.

The original tracking and monitoring databases and historical comparison JSON had matching SHA-256 hashes before and after the Docker validation. Historical development comparison remains pooled F1 0.2180 static and 0.2441 adaptive, and pooled Average Precision 0.1412 static and 0.1960 adaptive. F1 improved in two of 13 individual post-switch cohorts. The tested abstention policy increased accepted prediction error.

## O. Git checkpoint

Implementation commit `cb0cab985c801664f07c1dc648eaf9fa5c2d759b` is “Package ModelGuard for reproducible local deployment” on `main`. It adds container and CI definitions, dependency files, an initializer, smoke scripts and setup guides. It updates the root README, frontend lock and manifest, Python project constraints, backend configuration adapters and focused regression tests. Commit `ae8a0c5` records platform-specific model dependencies and adds recovery checks. Generated state, screenshots, datasets and audit output are ignored. This execution report is a follow-up local checkpoint. No remote is configured.

## P. Acceptance criteria

1. **PASS** — Starting repository, branch and local runtime verified.
2. **PASS** — Existing regression suite passed.
3. **PASS** — Python environment pinned and dependency consistency checked.
4. **PASS** — `npm ci` installed the checked-in lockfile.
5. **PASS** — Backend Dockerfile built.
6. **PASS** — Frontend Dockerfile built.
7. **PASS** — Compose configuration validated and launched.
8. **PASS** — Both containers reported healthy.
9. **PASS** — Named volume stores application and model state.
10. **PASS** — Fresh registry uses container-native artifact URIs.
11. **PASS** — Fresh installation documented and run in isolated Windows and Linux state.
12. **PASS** — Linux champion loaded from MLflow.
13. **PASS** — Nginx requests reached the actual backend.
14. **PASS** — Single and batch inference verified in Docker.
15. **PASS** — Persistence verified after controlled restart.
16. **PASS** — Two GitHub Actions workflows added.
17. **PASS** — YAML parsed and equivalent local checks executed.
18. **PASS** — Hosted CI recorded as pending publication.
19. **PASS** — Local deployment security review completed.
20. **PASS** — Python and npm audits ran and findings are documented.
21. **PASS** — Native and container integration ran.
22. **PASS** — Native and container Chrome workflows ran.
23. **PASS** — Fault-injection and recovery ran in isolated state.
24. **PASS** — Bounded performance measurements recorded.
25. **PASS** — Seven frontend pages passed.
26. **PASS** — Approved design preserved and checked in Chrome.
27. **PASS** — All 13 original promotion gates verified.
28. **PASS** — Protected holdout remained outside Day 6 initialization, testing and evaluation.
29. **PASS** — Original registry and historical metrics preserved.
30. **PASS** — Python tests passed.
31. **PASS** — Ruff lint and formatting passed.
32. **PASS** — TypeScript check passed.
33. **PASS** — ESLint passed.
34. **PASS** — Frontend Playwright suite passed.
35. **PASS** — Production frontend build succeeded.
36. **PASS** — README and six operational guides updated.
37. **PASS** — Staged files checked for generated artifacts and common credential patterns.
38. **PASS** — Meaningful local Git checkpoint created.
39. **PASS** — Complete execution report saved.

## Q. Limitations and blockers

Python advisories remain in the reviewed compatible set. There is no hosted CI result or commercial deployment qualification. The local service uses a single worker and SQLite. Historical and fresh MLflow lineages are independent. The default Compose project is intended for one local demonstration instance.

## R. Day 7 readiness

The preserved development lineage supports freezing a final-evaluation contract. The holdout benchmark requires that freeze and separate authorization. README finalization, portfolio selection, resume copy and publication can use the recorded evidence after verification. Publication requires permission, a dedicated remote and a hosted CI run.
