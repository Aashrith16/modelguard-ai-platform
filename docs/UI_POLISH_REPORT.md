# Final UI polish and data integrity audit

## Registry and promotion evidence

The dashboard at `http://127.0.0.1:8080` uses the Compose frontend and backend in `modelguard-day07-qa`. The backend reads the named volume mounted at `/state`, with MLflow tracking at `/state/tracking/tracking.db` and monitoring, retraining and lifecycle state in `/state/monitoring.db`. The registry, running inference and journal agree on champion v3.

The Docker and original Windows registries have different MLflow run IDs for every identically numbered version. The Docker v3 run begins `2445ac2e`. Windows v3 was registered under run `5dfceb06` and rejected. Windows still resolves champion v1, run `1405c23f`. No alias, model artifact, threshold or policy was changed.

Docker candidate v3 passed all 13 original gates and all four supplemental shadow gates. The successful promotion from v1 applied at replay batch 19. Docker v2 passed the original gates and failed the supplemental average-precision improvement gate. Its original registration tag remained `SHADOW_PENDING` after the job finished. The API now uses the persisted terminal shadow outcome for display, so the UI shows `Shadow failed`. The registry page identifies the environment and shows the champion alias, serving version and journal version.

## Benchmarks and display

The Overview uses the bundled aggregate dataset at `configs/benchmark_aggregates.json`. Day 4 metrics came from the historical Windows benchmark endpoint, which pools the persisted matched post-switch records. Day 7 metrics came from the existing final evaluation aggregate. The bundle contains cohort and pooled statistics only. It ships in the backend image independently of the mounted state. No holdout observations were read or evaluated for this work.

- Day 4 pooled F1 was 0.2180 static and 0.2441 adaptive. Average precision was 0.1412 static and 0.1960 adaptive. F1 improved in 2 of 13 post-switch cohorts.
- Day 7 scored 4,119 frozen observations and had 4,114 matched valid replay observations. Frozen v1 ROC-AUC was 0.4980 and F1 was 0.6187. The always-positive F1 was 0.6295. The matched replay showed zero F1 or AP change and zero promotions.

Prediction records default to 10 per page and support 25 and 50. Pagination uses a filtered total and displays the visible range. Label and correctness badges distinguish observed and pending outcomes. Calibration and risk–coverage use numeric x-axes. Chart marks, axis labels and tooltips use formatted display values while backend precision stays intact. Drift bins follow the histogram's lower-inclusive, upper-exclusive boundaries. The UI explains the `pdays=999` sentinel and distinguishes infrastructure availability, model performance and worker status.

## Verification and release status

The original Windows tracking and monitoring databases and historical comparison retained their recorded checksums. The palette, typeface, layout and seven routes remain in place. Eight updated Docker captures are saved locally under `artifacts/day07/ui-polish/`, including mobile Overview. Live Monitor screenshots mask prediction rows.

Windows passed 64 pytest tests and Linux passed 57 portable tests. Ruff lint and formatting, TypeScript, ESLint, the production build and Compose configuration passed. Three native Playwright workflows verified responsive layouts, replay, filtering, retry and rollback confirmation. Docker Chrome verified all seven routes, numeric benchmark values, the three page sizes, result offsets, nested refresh and mobile navigation. The container HTTP smoke verified live inference and SHAP. A fresh development-only Docker bootstrap served both historical aggregates before any replay history was created.

The corrected local stack is healthy and was opened in the default browser. Public release and pushes remain gated on GitHub's removal of old commit objects associated with the prior privacy incident. This audit is recorded in the local UI-polish commit.
