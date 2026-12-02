# Day 2 execution report

30 November 2026

## A. Overall status

**COMPLETE.** The development-only data reader, feature audit, reproducible EDA, temporal tuning, evaluation, MLflow tracking and versioned inference were exercised on the official UCI data. Seven runs persisted and the eligible demonstration champion reloaded successfully. Its modest validation performance limits the claims that can be made about pre-call targeting. [Official UCI data](https://archive.ics.uci.edu/dataset/222/bank+marketing)

## B. Repository verification

- Started on clean `main` at `d299496`. RouteIQ AI was untouched.
- The initial Day 1 regression run passed all 13 tests.
- Windows 11 Home, Python 3.12.6, Git 2.46.2.windows.1, Pytest 8.3.5 and Ruff 0.11.13.
- MLflow 3.5.1, SQLAlchemy 2.0.44, scikit-learn 1.7.2, XGBoost 3.0.5, Matplotlib 3.10.7, NumPy 2.5.5, SciPy 1.18.1, Pandas 2.3.3 and Joblib 1.6.0. The complete resolved environment is in the generated `environment.txt` and each MLflow run.

## C. Feature availability audit

The source has 20 candidate inputs before leakage exclusions. The diagnostic configuration uses 19 after removing completed call duration. Both configurations exclude the target. The production contract uses 10 fields after also excluding five economic series with unverified release times and vintages, plus the realized contact channel, month, weekday and current-campaign call count. The retained client and prior-campaign attributes still depend on point-in-time source snapshots. See the [field-by-field audit](FEATURE_AUDIT.md).

## D. EDA findings

Training has 963 positives and 19,631 negatives, or 4.68% positive. There are no blanks. The most common missing-value marker is `default=unknown` in 5,984 rows. Median age is 39 and the current campaign contact count ranges from 1 to 56. The three retained campaign history fields are constant in training. Euribor and employment count correlate at approximately 0.890. These findings support explicit category handling and performance metrics sensitive to imbalance. All 940 duplicates counted after projection were kept. See the [EDA report](DAY_02_EDA.md).

## E. Training methodology

Final fits used 20,594 initial training records. Comparison used 6,178 initial validation records at source rows `[20594, 26772)`. All three planned expanding folds contained both classes, so no fallback ran.

- Fit [0, 5150) with 152 positives. Score [5150, 10298) with 199 positives.
- Fit [0, 10298) with 351 positives. Score [10298, 15446) with 286 positives.
- Fit [0, 15446) with 637 positives. Score [15446, 20594) with 326 positives.

The three learned families each tried two settings per feature contract. Pooled out-of-fold Average Precision selected parameters. Pooled out-of-fold F1 selected a threshold on the fixed grid, with ties resolved by precision and higher threshold. Thresholds were frozen before scoring validation. The prior Dummy uses 0.5. Logistic and Random Forest use balanced class weights. XGBoost uses the per-fit negative-to-positive ratio. Numeric medians, categorical encoding and logistic scaling were fitted within each fold, then refitted on the complete training window. Seed 42, CPU settings and the grid are in [training configuration](../configs/training.toml).

## F. Actual model comparison

All quality metrics below are on the same initial validation partition. Latencies are single-record steady-state medians and 95th percentiles in milliseconds. Artifact size is the compressed Joblib bundle. Fit time is the final full-window refit. The dash indicates undefined precision because the Dummy predicted zero positives.

| Model | Contract | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | Average Precision | Threshold | Fit seconds | Median ms | p95 ms | KiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dummy (prior) | conservative | 0.9471 | 0.5000 | — | 0.0000 | 0.0000 | 0.5000 | 0.0529 | 0.500 | 0.183 | 9.335 | 11.799 | 1.8 |
| Logistic Regression | conservative | 0.0890 | 0.5003 | 0.0530 | 0.9602 | 0.1004 | 0.5122 | 0.0592 | 0.400 | 0.204 | 9.641 | 10.401 | 2.4 |
| Logistic Regression | full | 0.2417 | 0.4408 | 0.0453 | 0.6636 | 0.0848 | 0.4086 | 0.0461 | 0.500 | 0.338 | 12.413 | 13.381 | 3.0 |
| Random Forest | conservative | 0.0618 | 0.5033 | 0.0533 | 0.9969 | 0.1011 | 0.4984 | 0.0518 | 0.300 | 0.606 | 37.074 | 40.114 | 233.7 |
| Random Forest | full | 0.3534 | 0.4507 | 0.0454 | 0.5596 | 0.0839 | 0.4065 | 0.0417 | 0.500 | 0.715 | 38.851 | 43.088 | 293.8 |
| XGBoost | conservative | 0.0785 | 0.5034 | 0.0533 | 0.9786 | 0.1011 | 0.4805 | 0.0484 | 0.300 | 0.325 | 9.280 | 10.369 | 35.7 |
| XGBoost | full | 0.1345 | 0.4377 | 0.0459 | 0.7768 | 0.0868 | 0.3833 | 0.0400 | 0.500 | 0.419 | 11.820 | 13.033 | 13.5 |

The validation prevalence is 5.29%. The highest full-contract F1 was 0.0868 from XGBoost. It was below all three conservative alternatives. The machine-readable comparison includes Brier scores, confusion matrices, prediction rates, default-threshold results, training diagnostics and batch timings for every run.

## G. Champion selection

- **Logistic Regression** with the conservative feature contract and threshold **0.40**. Registered name `modelguard-production`, version `1`, alias `champion`, run `1405c23f922746edafe924034e428d50`.
- Contract fields are `age`, `job`, `marital`, `education`, `default`, `housing`, `loan`, `pdays`, `previous`, `poutcome`.
- The documented policy first requires conservative features, verified serialization, and both F1 and Average Precision above the prior Dummy. It ranks eligible models by F1, Average Precision, precision, recall, median latency and algorithm name. Conservative Forest and XGBoost scored slightly higher on F1 and fell below the baseline on Average Precision.
- The champion's 0.1004 F1, 0.0592 Average Precision and 0.5122 ROC-AUC indicate weak discrimination. At threshold 0.40, it flagged 5,929 of 6,178 validation rows (95.97%) and produced 5,615 false positives. Always predicting positive yields F1 0.1005, slightly above the champion's value. At the default 0.5 threshold the champion's F1 was 0.0994. The modest ranking result and near-universal positive flag rate support using the model only as a local monitoring demonstration. The held-out evaluation policy remains unchanged.
- An independent Python process reloaded the pinned version. All 16 reference scores matched within relative tolerance `1e-7` and absolute tolerance `1e-9`, with identical classes. Observed load time was 14.67 ms. The separate synthetic CLI sample returned class 1, score 0.486470, and the stored threshold 0.40.

## H. MLflow integration

MLflow 3.5.1 recorded **7 finished runs** in `modelguard-baseline-training` (experiment 1). A fresh process retrieved all 7 expected runs, their validation metrics and required artifact entries. SQLite is at `artifacts/day02/tracking.db`, with experiment files under `artifacts/day02/runs/`. The alias resolves to an immutable version that retains the threshold, feature list, lineage and validation metrics. The MLflow UI flags were verified with the installed CLI.

```powershell
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///artifacts/day02/tracking.db --host 127.0.0.1 --port 5000
```

## I. Evaluation artifacts

- `reports/generated/day02/eda/` contains `summary.json` and five PNGs for the target, numerical features, categorical frequencies, correlations and selected feature–target relationships.
- `reports/generated/day02/` contains `comparison.json`, `comparison.png`, `environment.txt`, `verification.json`, `resource.json` and `sample-inference.json`.
- Seven run directories contain a fitted pipeline bundle, evaluation JSON, lineage JSON and a four-panel validation PNG with confusion, ROC, precision–recall and calibration. The six learned runs include training out-of-fold threshold PNGs. The EDA and evaluation directories contain 19 PNGs in total.
- Per-run evaluation plots, lineage, resolved dependencies and artifacts were logged to MLflow. The selected run also contains `selection.json`.

## J. Testing results

- `.\.venv\Scripts\python.exe -m pytest` before Day 2 collected 13 tests and passed all 13.
- `.\.venv\Scripts\python.exe -m pytest --tb=short --show-capture=no` after fixes collected 26 tests and passed all 26 in 8.30 seconds, with zero failed and zero skipped.
- `.\.venv\Scripts\python.exe -m ruff check .` passed, `.\.venv\Scripts\python.exe -m ruff format --check .` confirmed all nine Python files were formatted, and `pip check` reported zero broken requirements.
- The first full suite exposed SQLAlchemy 2.1's incompatible pool-class import. Pinning 2.0.44 restored SQLite initialization. A second run exposed how this MLflow release reports a missing alias. The registry now checks the registered model's alias map before alias resolution. Both issues were fixed before the official training run.
- Executed `modelguard.training verify-data`, `eda`, `train`, `verify` and `predict --record configs/sample_record.json`. The Windows resource measurement invoked the same `train` entry point through Python's `runpy`.

## K. Resource usage

The training command recorded **36.47 seconds** for data loading, tuning, final fits, reports, tracking and registration. The measured Python process used 45.64 CPU seconds and peaked at 453.4 MiB working set. Hardware was Intel Core i9-13900HX (24 cores, 32 logical processors), with about 15.70 GiB visible RAM. Fit and steady-state inference benchmarks used a two-thread limit. GPU training was disabled. The champion's 256-record batch median was 11.59 ms and p95 was 13.65 ms over 25 repetitions after three warmups.

## L. Data integrity and holdout protection

- **Initial training accessed.** 20,594 records. SHA-256 `ec57d210d570ea567c9fc972e22eff36908c6b16db9e8ceb4338fa6d7646d9c0`.
- **Initial validation accessed.** 6,178 records. SHA-256 `75a4df4c6b99ecef7b9a64388031ce50e399b782ea87c9b1a1e200d843d17096`.
- **Streaming replay unused.** Reserved for Day 3. The development loader rejects this name before I/O.
- **Final holdout untouched.** The partition CSV was never opened or evaluated in Day 2. The development loader rejects this name before I/O.

## M. Git checkpoint

- `2d9052b` — Implement temporal model training and MLflow registry.
- `7e663b2` — Pin SQLAlchemy for the MLflow SQLite backend.
- `d78dd7c8d353382ee5245145e6cf128de5f2501f` — Handle a missing initial champion alias. This exact revision was recorded in all seven runs.
- Created five Python modules, training tests, two configuration files, and five Day 2 documentation files including this report. Updated the README, training dependencies, blueprint, architecture and roadmap.
- The training checkpoint was clean on `main`. This report follows in a documentation checkpoint so it can cite the immutable training revision. No remote is configured. Generated datasets, models, reports and tracked SQLite data stay ignored.

## N. Acceptance checklist

1. **PASS** — Day 1 regression tests pass.
2. **PASS** — Training and validation verified.
3. **PASS** — Final holdout untouched.
4. **PASS** — Streaming replay reserved.
5. **PASS** — Feature audit complete.
6. **PASS** — Unverified availability documented.
7. **PASS** — EDA executed on eligible data.
8. **PASS** — Reusable preprocessing implemented.
9. **PASS** — Dummy evaluated.
10. **PASS** — Logistic Regression evaluated.
11. **PASS** — Random Forest evaluated.
12. **PASS** — XGBoost evaluated.
13. **PASS** — Chronological model selection documented.
14. **PASS** — Class imbalance addressed.
15. **PASS** — Thresholds selected using training alone.
16. **PASS** — Actual metrics generated.
17. **PASS** — Evaluation plots generated.
18. **PASS** — MLflow runs and artifacts recorded.
19. **PASS** — MLflow persistence verified.
20. **PASS** — Eligible initial champion registered.
21. **PASS** — Separate-process model load and inference verified.
22. **PASS** — Lineage and contracts persisted.
23. **PASS** — Required tests executed.
24. **PASS** — Ruff lint passed.
25. **PASS** — Formatting check passed.
26. **PASS** — Documentation updated.
27. **PASS** — Staged scope excludes generated datasets, models, and secrets.
28. **PASS** — Meaningful local checkpoint created.
29. **PASS** — Execution report generated.

## O. Limitations and blockers

Initial validation doubles as the model-selection window. The score is a development estimate, the probabilities are uncalibrated, and the limited ranking and low precision cannot justify real campaign targeting. The official metadata lacks customer identifiers and precise event and economic publication times. The training window has no variation in prior campaign history. MLflow emitted a missing-signature advisory. The embedded Python contract and saved metadata enforce the input schema for the verified consumer. There are no remaining Day 2 engineering blockers.

## P. Day 3 readiness

The local champion, approved feature list, stored threshold, validation reference metrics and prediction interface are available for authorized drift detection and monitoring work. Replay remains reserved for that phase. Model weakness and constant training features are part of the starting baseline.
