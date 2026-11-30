# Day 4 execution report

1 December 2026

## A. Overall status

**COMPLETE.** The retraining engine consumed real monitoring events, trained on labels released within the current run, and applied fixed model gates. Natural replay promoted one challenger, rejected another and continued scoring. Controlled rollback restored version 1. Results describe development replay of previously inspected data.

## B. Starting repository state

Clean branch `main` at `dd18415`, with no remote. Windows 11 Home, Python 3.12.6, scikit-learn 1.7.2, XGBoost 3.0.5, MLflow 3.5.1, SQLAlchemy 2.0.44, Ruff 0.11.13 and Pytest 8.3.5. All 43 existing regressions passed and a fresh process retrieved seven original MLflow runs and matched 16 predictions from version 1. RouteIQ AI was untouched.

## C. Retraining policy

The two-batch event lookback accepts sustained feature or prediction drift and performance-degradation events. Data quality failure takes precedence. The policy requires 1,800 eligible labels, 80% matured prediction coverage, at least 20 positives and 20 negatives per window, and at least 800 fit rows. Cooldown is five batches. The attempt cap is two per run, with one concurrently fitting job and two fitting threads by default. Manual requests retain the same safeguards except the automatic alert requirement. The sample thresholds support three usable windows; the promotion margins screen trivial near-universal positivity. These settings were committed before the natural experiment. [Policy](RETRAINING_POLICY.md) · [Gate rationale](CHAMPION_CHALLENGER.md)

## D. Training data selection

The rolling fit window is bounded at 3,500 records, followed by 400 calibration and 600 evaluation rows. Only quality-eligible records within the authorized run, with persisted arrival at or before the decision, qualify. The SQL delay guard also prevents early releases. Selection deduplicates source row IDs and revalidates the conservative feature contract. Exact rows, class counts and checksums are in the job manifests and tracked lineage artifact. No source label was queried by the retraining selector. Natural replay reads original outcomes only through the existing delay simulator. Final-flush labels did not affect past predictions.

| Decision batch | Window | Inclusive source rows | Count | Positives | Maximum arrival |
| ---: | --- | --- | ---: | ---: | ---: |
| 8 | train | 26772–28771 | 2000 | 314 | 6 |
| 8 | calibration | 28772–29171 | 400 | 28 | 7 |
| 8 | evaluation | 29172–29771 | 600 | 58 | 8 |
| 13 | train | 27772–31271 | 3500 | 625 | 11 |
| 13 | calibration | 31272–31671 | 400 | 24 | 12 |
| 13 | evaluation | 31672–32271 | 600 | 36 | 13 |

## E. Actual retraining results

Both candidates were conservative Logistic Regression, seed 42, class weight balanced and `C=0.1`. Time includes MLflow and activation only in the end-to-end column.

| Job | Batch | Trigger | Fit / calibration / evaluation | Fit seconds | End-to-end seconds | Outcome |
| --- | ---: | --- | --- | ---: | ---: | --- |
| `360d42e5a9a742bcb60a42270d3231e7` | 8 | pdays feature drift | 2000 / 400 / 600 | 0.056 | 2.540 | Version 2 promoted |
| `ced152eb02da4c5bb45068f166fa86e2` | 13 | age feature drift | 3500 / 400 / 600 | 0.066 | 1.329 | Version 3 rejected |

## F. Champion–challenger comparisons

Each quartet uses the same 600 observations for the active version, candidate and both trivial rules. The last column is single-record p95 in milliseconds.

| Role | Version / batch | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | Average Precision | Prevalence | Positive rate | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Champion | 1 | 0.1200 | 0.4667 | 0.0906 | 0.8966 | 0.1646 | 0.5303 | 0.1163 | 0.0967 | 0.9567 | 10.65 |
| Challenger | 2 | 0.8567 | 0.6589 | 0.3158 | 0.4138 | 0.3582 | 0.7438 | 0.2708 | 0.0967 | 0.1267 | 11.34 |
| Majority | batch 8 | 0.9033 | 0.5000 | — | 0.0000 | 0.0000 | 0.5000 | 0.0967 | 0.0967 | 0.0000 | — |
| Always positive | batch 8 | 0.0967 | 0.5000 | 0.0967 | 1.0000 | 0.1763 | 0.5000 | 0.0967 | 0.0967 | 1.0000 | — |
| Champion | 2 | 0.8917 | 0.4873 | 0.0323 | 0.0278 | 0.0299 | 0.5005 | 0.0614 | 0.0600 | 0.0517 | 10.13 |
| Challenger | 3 | 0.5300 | 0.4509 | 0.0478 | 0.3611 | 0.0844 | 0.4910 | 0.0828 | 0.0600 | 0.4533 | 10.18 |
| Majority | batch 13 | 0.9400 | 0.5000 | — | 0.0000 | 0.0000 | 0.5000 | 0.0600 | 0.0600 | 0.0000 | — |
| Always positive | batch 13 | 0.0600 | 0.5000 | 0.0600 | 1.0000 | 0.1132 | 0.5000 | 0.0600 | 0.0600 | 1.0000 | — |

Random-ranking Average Precision references were 0.0967 and 0.0600. Candidate thresholds were 0.60 and 0.40. Version 2 passed all 13 gates. Version 3 passed 10, failing balanced accuracy, F1 relative to trivial rules, and precision. Its improved Average Precision alone could not authorize activation. The complete comparisons include Brier, confusion matrices and artifact sizes in [generated job JSON](../reports/generated/day04/jobs.json).

## G. Model lifecycle results

- Version 1 started active and is active again after controlled rollback. Its original artifact, threshold and reference were preserved.
- Version 2 was promoted after batch 8 by operation `ec79a533968a4869b62fcdabf73f4461`. It has archived status after rollback and remains loadable and approved. Its reference `38be9c998fe47ba744084e2fc29b14b844934568181c56941ad70060c4233858` uses frozen original feature distributions and model-specific scores.
- Version 3 remains registered and rejected. It never served.
- Rollback `76225080ec814a34ab3ff43702338131` restored version 1 and reference `6103ce2f0a78ab807b0bbf451ca8c0d9b9682823d29df368c16b73ffa9ec8d33`. Both real operations reached APPLIED and neither deleted a version. Fault tests used a separate temporary registry.

## H. Static versus adaptive development comparison

Static run `6f0da44cdd2f426f8d85f2d35e3fdab7` and adaptive run `6d837c7a58c94ffe90d90becae69694d` scored the same 21 cohorts. An independent audit matched all 10,297 source rows, cohort IDs, outcomes and actual label release sequences. Scores and thresholds were identical through batch 8. Version 2 served batches 9–21 only. The saved [cohort comparison](../reports/generated/day04/comparison.json) includes F1, balanced accuracy, Average Precision, prevalence, rates, count, version and latency for every cohort.

| Window | System | Samples | Prevalence | F1 | Balanced accuracy | Average Precision | Positive rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All cohorts | static | 10297 | 0.1416 | 0.2466 | 0.4989 | 0.1658 | 0.9697 |
| All cohorts | adaptive | 10297 | 0.1416 | 0.2777 | 0.5757 | 0.1976 | 0.4605 |
| After switch | static | 6297 | 0.1228 | 0.2180 | 0.5001 | 0.1412 | 0.9701 |
| After switch | adaptive | 6297 | 0.1228 | 0.2441 | 0.5691 | 0.1960 | 0.1375 |

Pooled post-switch F1 improved by 0.0261, balanced accuracy by 0.0690 and Average Precision by 0.0549. Per-cohort F1 improved in only 2 of 13 post-switch cohorts, batches 10 and 12. The pooled result describes this development sequence. Whole-run ranking blends scores from two versions. The adaptive and static replays took 5.90 and 3.52 seconds, with median prediction batch latency 11.93 and 22.69 ms. Timing was sequential on a shared Windows host, so lower measured prediction latency is inconclusive. Adaptive training had two attempts, one promotion, one rejection, and nine deferred qualifying requests. Ten other batches had no qualifying alert.

## I. Controlled experiments

- **Stable**, `69b72101011a4d77a358a005342bdfdd`, produced 42 no-alert decisions and zero jobs.
- **Natural** produced four insufficient-label decisions, one cooldown and four resource-limit deferrals in addition to the two attempts.
- **Insufficient labels**, `3b9eb04fc63645a3929bebb58ae6b4e2`, emitted drift and produced twelve insufficient-label decisions and zero jobs.
- **Quality**, `d8ba732e04924dc8bcbe96afbddd1c3f`, rejected 3,130 records and generated 18 quality-failure decisions and zero jobs.
- **Rejection** preserved version 2 in natural replay after version 3 failed three gates.
- **Promotion and rollback** ran against the real development registry and again in a temporary fixture. The fixture reverses a deterministic age-to-label rule, uses one-batch label delay and a controlled manual request, and compares identical static and adaptive inputs. It verifies that the switch affects only future cohorts. Its simple label rule provides no evidence about banking performance.

## J. Failure recovery

Isolated tests exercised insufficient classes and labels, quality failures, duplicate requests, cooldown, cross-run isolation, future-label guards, unapproved targets and unreadable artifacts through an injected load error, concurrent lifecycle attempts, registry registration and alias errors, fitting failures, post-alias SQLite persistence failure, failed rollback, and interrupted-operation reconciliation. Fault tests kept a usable prior champion or reconciled to the journaled active state. Recovery depends on a readable previous artifact and cooperative writers. Job recovery uses a separate local writer lock and classifies stale work at the next request.

## K. MLflow and SQLite

`modelguard-adaptive-retraining` persisted two finished runs, `5dfceb06b6bf4105bf128970d60ab6ba` and `55a944f0cab340a1b465abd78072d12e`. A fresh process retrieved both lineage and comparison artifacts, loaded versions 1 and 2, checked the alias, and verified the matched cohort records. SQLite integrity and foreign-key checks passed. Across Days 3–4, the database held runs 12, profiles 2, predictions 137,898, labels 37,712, retraining_decisions 105, retraining_jobs 2, adaptive_state 1, approved_versions 2, lifecycle_operations 2.

## L. Testing and quality

- With OpenBLAS and OpenMP limited to two threads, `.\.venv\Scripts\python.exe -m pytest --tb=short` collected and passed 48 tests in 17.59 seconds, with zero failures or skips.
- `.\.venv\Scripts\python.exe -m ruff check .` passed. `.\.venv\Scripts\python.exe -m ruff format --check .` verified 21 formatted files.
- `.\.venv\Scripts\python.exe -m pip check` reported no broken requirements.

## M. Reproduction commands

```powershell
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.\.venv\Scripts\python.exe'
$out = 'reports/generated/day04'
& $py -m modelguard.adaptive static --report "$out/static.json"
foreach ($scenario in @('natural','stable','gradual','quality')) {
    & $py -m modelguard.adaptive adaptive --scenario $scenario --report "$out/$scenario.json"
    if ($LASTEXITCODE) { throw "Scenario $scenario failed" }
}
$static = (Get-Content "$out/static.json" -Raw | ConvertFrom-Json).run_id
$adaptive = (Get-Content "$out/natural.json" -Raw | ConvertFrom-Json).run_id
& $py -m modelguard.adaptive compare --static-run $static --run $adaptive
& $py -m modelguard.adaptive eligibility --run $adaptive --sequence 8
& $py -m modelguard.adaptive jobs --run $adaptive
& $py -m modelguard.adaptive history
& $py -m modelguard.adaptive versions
& $py -m modelguard.adaptive rollback --version 1 --reason 'Restore experimental baseline'
& $py -m pytest tests/test_adaptive.py
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///artifacts/day02/tracking.db --host 127.0.0.1 --port 5000
```

Start the comparison with version 1 active. Only request rollback when a different approved version is active. New replay executions append history. Disposable fault tests create a separate database and registry under Pytest's temporary path. No reset deletes shared history.

## N. Git checkpoint

`8534c37` implements point-in-time adaptive retraining and the journaled model lifecycle. The executable real experiments started at this revision. Follow-up changes include schema-compatible recovery, matched-run validation and tests. Added retraining TOML, four implementation modules, tests, lifecycle documents and this report. Updated monitoring, modeling and README. Branch is `main`, with a clean working tree after the report checkpoint and no remote configured. Generated artifacts and databases remain ignored.

## O. Acceptance criteria

1. **PASS** — Starting state verified.
2. **PASS** — Existing tests pass.
3. **PASS** — Version 1 preserved.
4. **PASS** — Final holdout protected.
5. **PASS** — Retraining policy works.
6. **PASS** — Insufficient labels defer.
7. **PASS** — Quality restrictions verified.
8. **PASS** — Future labels excluded.
9. **PASS** — Runs isolated.
10. **PASS** — Temporal windows disjoint.
11. **PASS** — Candidate training executed.
12. **PASS** — Paired evaluation executed.
13. **PASS** — Trivial baselines included.
14. **PASS** — Gates configured in TOML.
15. **PASS** — Rejection verified.
16. **PASS** — Promotion verified.
17. **PASS** — Rollback verified.
18. **PASS** — Failed lifecycle operations preserve or recover champion.
19. **PASS** — Lifecycle events persisted.
20. **PASS** — MLflow runs recorded.
21. **PASS** — Versions preserved.
22. **PASS** — References managed.
23. **PASS** — Chronological adaptive replay executed.
24. **PASS** — Promotion affects only later predictions.
25. **PASS** — Development experiments executed.
26. **PASS** — Matched comparison generated.
27. **PASS** — Required tests passed.
28. **PASS** — Ruff lint passed.
29. **PASS** — Formatting passed.
30. **PASS** — Documentation updated.
31. **PASS** — Generated databases, datasets and secrets excluded.
32. **PASS** — Local checkpoint created.
33. **PASS** — Execution report generated.

## P. Limitations and blockers

The restored version 1 has weak discrimination and flags most validation observations. Version 2 demonstrated a pooled real-data development gain with deterioration in most individual post-switch F1 cohorts. Continued recovery cannot be inferred from a repeatedly inspected replay or the deterministic fixture. No paired uncertainty interval was computed. Rollback is local and synchronous, and coordination assumes a shared lock and recoverable artifacts. OpenBLAS hit a transient allocation error during an early concurrent command; limiting OpenBLAS and OpenMP threads in the shell resolved it. The final holdout remained untouched.

## Q. Day 5 readiness

The project exposes eligibility evidence, jobs and comparisons, pinned champion loading and reference retrieval, version and lifecycle history, manual retraining, controlled rollback and simulation status. FastAPI and React integration can begin after authorization. An API will need to own worker coordination and surface recovery errors explicitly.
