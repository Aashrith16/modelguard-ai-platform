# Day 7 execution report

## A. Overall status

**PARTIALLY COMPLETE against the original acceptance scope.** Engineering, frozen evaluation, matched-valid operational evaluation, validation, and documentation are complete locally. The original strict prequential endpoint failed on five records. The amended operational evaluation is complete and transparently labeled. GitHub publication and hosted CI remain pending. [Completion report](PROJECT_COMPLETION_REPORT.md)

## B. Starting repository state

Started on clean `main` at `6e7dfd7` with no Git remote. Local checks used Python 3.12.6, Node 24.19.0, npm 11.17.0, Docker Engine 27.2.0 in Linux mode, and Compose 2.29.2. The Windows registry listed v1, v2 and v3, and the champion alias resolved to v1. The Day 6 database and historical comparison hashes matched before the benchmark.

## C. Day 6 outstanding issues

The Day 6 count gap is a difference in commands. Full Windows collection ran 63 tests. The Linux fixture command collected 56 because it explicitly ignores `tests/test_web_api.py`, which expects a prepared historical registry and monitoring database that are absent from routine CI. Those tests are pytest API tests, rather than browser tests. No platform-only import or collection failure accounts for the gap. The exact exclusions were:

- `test_health_overview_and_registry`
- `test_local_service_degradation_and_recovery`
- `test_inference_validation_explanations_and_uncertainty`
- `test_monitoring_pagination_drift_and_history`
- `test_retraining_and_shadow_read_and_reject`
- `test_replay_worker_stop_conflict_and_holdout`
- `test_confirmed_rollback_and_shadow_cancel_in_isolated_state`

Day 7 added the same label-release test to both collections, for 64 Windows and 57 Linux. Linux also ran the container API lifecycle smoke with a portable registry. Both CI definitions were reviewed and exercised through local equivalents. The Python audit found 56 entries across three packages and npm found zero. Pinned MLflow cannot resolve the patched cryptography/PyArrow pair. MLflow 3.18.0 resolves as a coordinated upgrade with additional dependencies, and its migration and artifact compatibility remain unqualified. The release keeps the verified localhost profile. [Advisory IDs and fixed versions](PYTHON_ADVISORIES.md) · [Security review](SECURITY_AND_LIMITATIONS.md)

## D. Frozen evaluation protocol

The protocol was committed at `7f427f6c8bf352cf316681b270f11bedc7ab0704` before access. A preflight rejected MLflow's integer alias version before reading the holdout. Normalizing the returned type produced `bd30d3627cd64d0e9d6b5f587c0a2a87aee27be3`, the first commit used for authorized access. The age-domain coverage issue is described in the outcomes-neutral amendment `6e54c86f9e606df997b2c58ada81746b740f3062`. The execution required the committed hash and explicit offline flag.

The SHA-256 lock binds the local manifest, reference, model binaries and policy configuration. Both benchmark systems start at v1, threshold .40 and the ten approved features. Batch size 500, delay two, seed 42, terminal label flush, original 13 gates, mandatory shadow and binary decisions were fixed. V2 is separately pinned at .60 for the frozen comparison. [Protocol and checksums](FINAL_EVALUATION_PROTOCOL.md)

## E. Final frozen-model evaluation

All 4,119 records were scored. Prevalence was 45.93%. AP stands for average precision.

| Model | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | AP | Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 | .4613 | .4981 | .4584 | .9514 | .6187 | .4980 | .4674 | .2549 |
| Historical v2 | .5868 | .5795 | .5572 | .4894 | .5211 | .6049 | .5677 | .2523 |
| Majority negative | .5407 | .5000 | Undefined | .0000 | .0000 | .5000 | .4593 | .4593 |
| Always positive | .4593 | .5000 | .4593 | 1.0000 | .6295 | .5000 | .4593 | .5407 |

V1 predicted positive on 95.34% of rows. Its median and p95 single-record latencies were 18.81 ms and 28.92 ms. V2 measured 12.05 ms and 18.25 ms. See the benchmark for confusion matrices, predicted-positive rates and timing methodology. [Final benchmark](FINAL_BENCHMARK_REPORT.md)

## F. Final static-versus-adaptive benchmark

The original strictly complete endpoint failed because five records were rejected by the existing age range. Before examining any performance metrics, the rerun amendment defined an explicit matched-valid endpoint without changing any model or lifecycle decision. Both systems received 4,119 inputs, scored 4,114 valid rows (99.88%), and released all 4,114 matched labels at their due sequences. Actual matched prevalence was 45.94%.

Static and adaptive values matched for F1 .6187, AP .4683, balanced accuracy .4981, precision .4584, recall .9513 and positive prediction rate 95.33%. Both absolute and relative F1/AP changes were zero. All nine cohorts were unchanged, with 0 improved, 0 deteriorated and 0 undefined. There was no post-switch population. Static batch prediction median/p95 was 10.98/12.52 ms, adaptive 11.81/16.44 ms. [Cohort results](FINAL_BENCHMARK_REPORT.md#prequential-replay)

## G. Lifecycle outcomes

One candidate, isolated version 4, trained at batch 6 and failed the F1 baseline gate. It passed 12 of 13 gates, with no approvals, shadow sessions, deferred attempts, promotions or rollbacks. End-to-end job overhead was 2.94 seconds. V1 served every observation in both systems and remained champion in the isolated registry. The development evidence independently verified successful shadow, failed shadow, promotion and rollback. [Lifecycle results](FINAL_BENCHMARK_REPORT.md#lifecycle)

## H. Scientific limitations

One retrospective chronological partition and nine cohorts provide limited temporal and external validity. Customer identifiers and per-observation dates were unavailable, so uncertainty is descriptive and there is no significance claim. Aggregate prevalence was known from Day 1. Timing and feature availability are simulated historical assumptions. Weak v1 discrimination and high positive rates, an uneven development replay, and the failed abstention reliability improvement are preserved. The final run offers no evidence of better operational prediction through adaptation. Commercial use is unqualified.

## I. Data integrity

Authorized access logged the exact 4,119-row manifest and checksum `e7858d9111b555ee7059f845463cccea3ed2afa98bbdf9ab472a8eebd06683b6`. The two access logs are `artifacts/day07/evaluation/access.jsonl` and `artifacts/day07/amended-evaluation/access.jsonl`. Only the label broker reads a due label after the associated prediction is persisted. SQL checks confirmed exact two-cohort arrival for every matched row and no candidate window with later labels. A synthetic regression verified the committed-before-read condition. Terminal flush ran after final predictions.

Final tracking and outputs were isolated. The ordinary Windows champion remains v1. Versions 1–3 and original Day 4 artifacts were preserved. The Docker QA used copied development-only state, and the portfolio contains no final holdout observations.

## J. Final application verification

Native FastAPI and Vite were started with copied Windows persistence on local QA ports. The browser workflows covered all seven screens, responsive sizes, replay controls, drift, retry, filtering, rollback confirmation and actual SHAP. Local Docker build and startup passed. Nginx reached Swagger, inference, SHAP and diagnostic services. The container restart smoke compared registered models, history, retraining and shadow records and scores across restart. Chrome checked all seven container routes, loaded Inter, and refreshed a nested route. The Inter license responded with HTTP 200. Compose shutdown completed gracefully and the QA volume was retained. Desktop captures use actual persisted development evidence. [Dashboard captures](PROJECT_COMPLETION_REPORT.md#dashboard-captures)

## K. Testing and security

- `python -m pytest -q` collected and passed 64 on Windows, with 0 failures and 0 skips. Starlette emitted its existing TestClient warning.
- `python -m pytest --ignore=tests/test_web_api.py -q -p no:cacheprovider` collected and passed 57 in the Linux image, with 0 failures and 0 skips.
- `python -m pip check`, both Ruff checks, `npm ci` in a clean QA copy, TypeScript, ESLint, production build, the three Playwright workflows, Compose config and container smoke passed.
- `pip-audit -r runtime-requirements.txt --no-deps --disable-pip` reported remaining MLflow, cryptography and PyArrow advisories. `npm audit` reported zero. The signed local SHAP chart was generated from the repository's sample form. [Advisory register](PYTHON_ADVISORIES.md)

## L. Documentation and portfolio

The README documents architecture, methodology, local installation, evidence and limitations. The benchmark report records full frozen metrics and cohort results. Seven development captures, local aggregate charts, and the release-safe JSON summary support portfolio use. Inter's license notice travels with the website build. The career guide includes role-specific bullets and one- and three-minute explanations. [Resume and interview guide](RESUME_AND_INTERVIEW_GUIDE.md)

## M. GitHub publication readiness

Proposed name `modelguard-ai`. Description: Self-healing MLOps platform with automated drift detection, adaptive retraining, SHAP explainability, shadow deployment and safe model lifecycle management.

Topics: `machine-learning`, `mlops`, `drift-detection`, `model-monitoring`, `automated-retraining`, `mlflow`, `explainable-ai`, `shap`, `fastapi`, `react`, `typescript`, `docker`, `model-registry`, `shadow-deployment`.

No Git remote is configured. Git Credential Manager is configured. GitHub CLI is unavailable and the account remains unverified. The history scan found no tracked secret patterns, dataset dumps, environments, model binaries or databases. A Day 1 document has a machine-specific project path and commands, without a user name or credential. The original history was retained. The seven WebP captures and two aggregate charts total 679,340 bytes. The project has no source-code license. MIT is a permissive option that allows reuse and redistribution with attribution and warranty disclaimer. Assigning it requires owner approval. [MIT license text](https://opensource.org/license/mit)

After explicit authorization for the destination, visibility, assets and license, run the following from the repository root. Replace `OWNER` with the verified account and use the authorized visibility flag.

```powershell
gh auth status --hostname github.com
gh api user --jq .login
gh repo create OWNER/modelguard-ai --private --source=. --remote=origin
git remote get-url origin
git push -u origin main
gh run list --repo OWNER/modelguard-ai
gh workflow run container-smoke.yml --repo OWNER/modelguard-ai
```

Hosted CI remains **NOT VERIFIED**. No publication commands were executed.

## N. Final Git checkpoint

The report-inclusive checkpoint on `main` is “Finalize ModelGuard benchmark and portfolio evidence.” Run `git log -1 --format="%h %s"` to resolve its ID. The preceding evaluator checkpoints are listed in section D.

## O. Acceptance criteria

1. **PASS** — Repository established and history audited.
2. **PASS** — Day 6 issues investigated.
3. **PASS** — Seven-test discrepancy explained for both collections.
4. **PASS** — Resolver checks completed; coordinated compatibility work remains.
5. **PASS** — Risk and localhost mitigations documented.
6. **PASS** — Protocol committed before authorized access.
7. **PASS** — Complete frozen-model evaluation executed.
8. **FAIL** — Original strict prequential endpoint failed on five quality rejects. The amended matched-valid endpoint executed.
9. **PASS** — Future-label separation and release timing verified.
10. **PASS** — Existing original and shadow gates preserved.
11. **PASS** — Matched prediction summary generated.
12. **PASS** — Actual aggregate metrics recorded.
13. **PASS** — Nine chronological cohorts recorded.
14. **PASS** — Weak, unchanged and unsuccessful outcomes retained.
15. **PASS** — Final storage isolated.
16. **PASS** — Original registry retained.
17. **PASS** — Historical development evidence preserved.
18. **PASS** — Aggregate JSON and CSV artifacts generated.
19. **PASS** — Actual evaluation charts generated.
20. **PASS** — All seven pages checked.
21. **PASS** — Approved frontend design retained.
22. **PASS** — Seven portfolio screenshots captured locally.
23. **PASS** — Professional README complete.
24. **PASS** — Benchmark command and both application deployments exercised.
25. **PASS** — Scientific and operational limits documented.
26. **PASS** — Resume summary and bullets complete.
27. **PASS** — Interview guide complete.
28. **PASS** — Windows, Linux, Playwright, quality and deployment checks executed.
29. **PASS** — Git history and asset sizes reviewed locally.
30. **NOT VERIFIED** — Publication materials prepared. Account, visibility, source license and hosted workflow remain pending.
31. **PASS** — Local protocol and delivery commits created.
32. **PASS** — This report records the results.

## P. Remaining blockers

The strict full-population endpoint did not complete under the frozen quality rule. Remaining Python advisories need coordinated runtime migration. A remote, account, visibility, asset publication and source-code license need explicit decisions before publishing. Hosted CI is pending that release.

## Q. Final project verdict

Core ML, monitoring, self-healing, the four advanced enhancements, and the seven-page full-stack application are implemented. Docker is locally verified. The complete frozen evaluation and amended matched-valid prequential evaluation are complete. The original strict replay criterion failed as documented. Documentation and portfolio evidence are available locally. GitHub publication and hosted CI are pending. Commercial predictive performance has not been established.
