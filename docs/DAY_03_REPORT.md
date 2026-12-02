# Day 3 execution report

1 December 2026

## A. Overall status

**COMPLETE.** Day 2.1 diagnostics and Day 3 monitoring were exercised on the approved partitions. Seven SQLite-backed scenarios covered drift, data quality, delayed labels and performance. The initial champion version and final holdout were preserved.

## B. Starting repository state

Clean `main` at `0c68e94`, with no remote. Windows 11 Home, Python 3.12.6, MLflow 3.5.1, scikit-learn 1.7.2, SciPy 1.18.1, NumPy 2.5.5, Git 2.46.2.windows.1, Ruff 0.11.13 and Pytest 8.3.5. All 26 pre-existing tests passed before implementation. The starting registry check retrieved seven original runs and matched 16 predictions.

## C. Model diagnostic findings

Initial validation prevalence was 5.293%. Majority accuracy was 0.9471 with zero F1. The always-positive rule yielded F1 0.1005. A random ranking has expected ROC-AUC 0.5 and prevalence as the no-skill precision reference.

| Day 2 model | Contract | Validation F1 | Average Precision | ROC-AUC |
| --- | --- | ---: | ---: | ---: |
| Dummy prior | conservative | 0.0000 | 0.0529 | 0.5000 |
| Logistic Regression | conservative | 0.1004 | 0.0592 | 0.5122 |
| Logistic Regression | full | 0.0848 | 0.0461 | 0.4086 |
| Random Forest | conservative | 0.1011 | 0.0518 | 0.4984 |
| Random Forest | full | 0.0839 | 0.0417 | 0.4065 |
| XGBoost | conservative | 0.1011 | 0.0484 | 0.4805 |
| XGBoost | full | 0.0868 | 0.0400 | 0.3833 |

Threshold 0.40 flags 95.97% of validation. Counterfactual thresholds changed precision and recall with unchanged ranking metrics. One exploratory unweighted Logistic Regression with a training-fold threshold of 0.04 produced F1 0.1021, Average Precision 0.0577 and Brier 0.0502. Its flag rate remained 89.22% and the ranking evidence did not warrant a change. The UCI metadata lacks event-time schedule snapshots and economic release vintages. All nine uncertain features and duration stay excluded. See the [diagnostic checkpoint](DAY_02_MODEL_DIAGNOSTICS.md).

Frozen registry version 1, run `1405c23f922746edafe924034e428d50`, threshold `0.40`, remains an experimental monitoring baseline.

## D. Monitoring reference

- Initial training only, 20,594 observations and ten production features. Partition SHA-256 `ec57d210d570ea567c9fc972e22eff36908c6b16db9e8ceb4338fa6d7646d9c0`.
- Version 1 reference identifier and canonical payload SHA-256 `6103ce2f0a78ab807b0bbf451ca8c0d9b9682823d29df368c16b73ffa9ec8d33`.
- Score range 0.1944–0.6593, mean 0.4958, median 0.5033, 5th–95th percentile 0.3988–0.5573. Reference positive rate 94.97%.
- Quantile edges, frequencies and in-sample scores were frozen before replay. These scores describe the initial distribution. They cannot estimate generalization.

## E. Monitoring methods

Numerical drift uses fixed-edge smoothed PSI and KS with within-batch Benjamini–Hochberg adjustment. Categorical drift uses base-2 Jensen–Shannon divergence. Score drift uses PSI. Defaults require 100 valid observations and two consecutive significant windows. Quality gates reject malformed inputs, missing keys, non-finite or nonintegral numbers, out-of-domain ages or counts, blank categories and duplicate IDs. Unseen levels and valid outliers remain scorable. See the [drift methods](DRIFT_DETECTION.md) and [policy](MONITORING_POLICY.md).

## F. Actual experiment results

All runs used version 1, the same reference, seed 42 and 500-record batches, including partial tails. Alerts include quality and feature warnings, failures and sustained detections. F1 and Average Precision are pooled from all released labels. A dash indicates unavailable or inapplicable values.

| Scenario | Batches | Records | Sustained drift features | Alerts | Rejected | Detection delay, batches | Label coverage | F1 / AP | Seconds |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- | ---: |
| stable | 42 | 20594 | — | 0 | 0 | — | 0.00% | — | 1.239 |
| natural | 21 | 10297 | age, default, pdays, poutcome, previous | 44 | 0 | — | 100.00% | 0.2466 / 0.1658 | 0.932 |
| gradual | 21 | 10297 | age, default, pdays, poutcome, previous | 44 | 0 | 2 | 0.00% | — | 0.717 |
| sudden | 21 | 10297 | age, default, pdays, poutcome, previous | 45 | 0 | 1 | 0.00% | — | 0.783 |
| categorical | 21 | 10297 | age, default, job, pdays, poutcome, previous | 46 | 0 | 1 | 0.00% | — | 0.706 |
| quality | 21 | 10297 | age, pdays, poutcome, previous | 44 | 3130 | — | 0.00% | — | 0.637 |
| delayed | 21 | 10297 | age, default, pdays, poutcome, previous | 44 | 0 | — | 66.24% | 0.2102 / 0.1375 | 0.907 |

- **stable** `0661fb3b8b45444ca4d0bc2fbf8cb352` · 20,594 valid · median/p95 batch prediction 5.33/6.14 ms · peak age PSI 0.048, job divergence 0.009, score PSI 0.076.
- **natural** `c19c7e55251242d7bccccc0dcb17469c` · 10,297 valid · median/p95 batch prediction 5.67/6.34 ms · peak age PSI 0.574, job divergence 0.106, score PSI 0.360.
- **gradual** `686bf8296f66455bb71beaa24953705e` · 10,297 valid · median/p95 batch prediction 5.80/6.77 ms · peak age PSI 6.111, job divergence 0.106, score PSI 1.795.
- **sudden** `919cd7ddfea84f3fb61c3f5f08d43fa0` · 10,297 valid · median/p95 batch prediction 6.08/8.87 ms · peak age PSI 5.387, job divergence 0.106, score PSI 0.635.
- **categorical** `575baf7727ec43f5987421c57f3f8f0c` · 10,297 valid · median/p95 batch prediction 6.07/6.73 ms · peak age PSI 0.574, job divergence 0.294, score PSI 0.388.
- **quality** `0bceedba2c4e4243a51a653f627b28b1` · 7,167 valid · median/p95 batch prediction 5.64/7.05 ms · peak age PSI 0.586, job divergence 0.101, score PSI 0.387.
- **delayed** `0579089f10cd47b5b828c153cca2805e` · 10,297 valid · median/p95 batch prediction 5.88/7.97 ms · peak age PSI 0.574, job divergence 0.106, score PSI 0.360.

Stable had zero alerts. There were zero pre-onset alerts for the injected target features. Other alerts can reflect the changing replay population. Quality rejected 3,130 records and emitted 18 failure events. Feature-mutation scenarios suppress labels across the experiment. Duration excludes partition and registry loading.

## G. Natural replay findings

Replay used 10,297 ordered rows and partition SHA-256 `8639887ce483c337ba30617369cf1c5dd890295bb14c5d207a2114d595a23e14`. Peak PSI was 3.831 for previous contacts, 0.968 for days since prior contact and 0.574 for age. Peak categorical divergence was 0.221 for previous outcome and 0.135 for default. Peak score PSI reached 0.360 without a sustained score alarm. Released-label prevalence was 14.16%, predicted positive rate 96.97%, and balanced accuracy 0.4989.

Selected saved rolling windows pooled eligible labels from up to three original cohorts.

| Cohort ending | Arrival | Records | Prevalence | F1 | Average Precision | Balanced accuracy |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3 | 500 | 0.0620 | 0.1165 | 0.0774 | 0.4999 |
| 10 | 12 | 1500 | 0.1320 | 0.2345 | 0.1470 | 0.5047 |
| 21 | 23 | 1297 | 0.3146 | 0.4767 | 0.3347 | 0.5042 |

F1 rises with prevalence while balanced accuracy stays near 0.5. The data provides no confirmed concept drift annotations or independent measure of detection accuracy.

## H. Delayed labels

Natural replay persisted 10297 predictions and released 10297 labels with a two-batch delay, including a logical end flush. No labels remained pending. The delayed run used four batches, seeded 80% availability and no flush. It persisted 10297 predictions, released 6821, left 1462 scheduled but pending and withheld 2014 by design. An independent query verified source target, cohort and exact logical arrival for all 17,118 released labels. Tests rejected duplicates, early labels and unknown IDs.

## I. Persistence

Fresh processes reopened `artifacts/day03/monitoring.db`, exported all seven runs and passed SQLite integrity and foreign-key checks. Stored row counts were profiles 1, runs 7, batches 168, predictions 79,246, labels 17,118, performance 164, events 812. Events and predictions link to the model and reference via the run. MLflow retains a separate database.

## J. Evidently integration

Evidently 0.7.20 ran through its supported Dataset, Report and DataDriftPreset API. Its extra packages were installed into a separate prefix under `artifacts/day03/evidently-env`. The core project environment retained its existing versions and passed `pip check`. The last natural batch yielded both an HTML snapshot and JSON. The preset flagged 9 of 11 columns and selected normalized Wasserstein for age, pdays and score, and Jensen–Shannon distance for the remaining columns. The custom engine uses different statistics and requires consecutive windows for sustained alerts. The constant training history also produced correlation warnings and an extreme normalized pdays distance in the optional report. Its outputs are diagnostic and do not drive policy. [Evidently Data Drift preset](https://docs.evidentlyai.com/metrics/preset_data_drift)

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --prefix artifacts/day03/evidently-env evidently==0.7.20
& $py -m modelguard.evidently_report --run-id c19c7e55251242d7bccccc0dcb17469c --batch 21
```

Artifacts are `reports/generated/day03/evidently-c19c7e55251242d7bccccc0dcb17469c-batch-21.html` and the matching JSON. Substitute a newly generated run ID when reproducing.

## K. Testing and quality

- `.\.venv\Scripts\python.exe -m pytest --tb=short` collected and passed 43, with zero failures or skips.
- `.\.venv\Scripts\python.exe -m ruff check .` passed. `.\.venv\Scripts\python.exe -m ruff format --check .` reported 16 formatted files.
- `.\.venv\Scripts\python.exe -m pip check` reported no broken core requirements.
- Separate processes verified registry reload, exported monitoring results and independently checked label association and database integrity.

## L. Reproduction commands

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m modelguard.model_diagnostics
& $py -m modelguard.monitoring reference
foreach ($scenario in @('stable','natural','gradual','sudden','categorical','quality','delayed')) {
    & $py -m modelguard.monitoring run --scenario $scenario
    if ($LASTEXITCODE) { throw "Scenario $scenario failed" }
}
& $py -m modelguard.monitoring summary
& $py -m modelguard.monitoring report
```

See [simulation settings](STREAM_SIMULATION.md) for overrides. Pass the natural run's printed UUID to `--run-id` to retrieve it alone.

## M. Git checkpoint

Implementation commit `83da1bffff38180c5c6332d675f6a6b70a240f45`, **Add frozen-model drift monitoring and delayed-label replay**, on `main`. Added monitoring TOML, six Python modules, monitoring tests and five technical documents. Updated the partition reader, README and architecture. This report is a follow-up checkpoint. Staged-file review passed. Generated datasets, reports, databases and optional packages are ignored. No remote is configured.

## N. Acceptance criteria

1. **PASS** — Repository state verified.
2. **PASS** — Prior regressions passed.
3. **PASS** — Initial champion weakness investigated.
4. **PASS** — Trivial baselines compared.
5. **PASS** — Champion frozen.
6. **PASS** — Holdout protected.
7. **PASS** — Reference generated.
8. **PASS** — Chronological replay verified.
9. **PASS** — Quality validation verified.
10. **PASS** — Numerical drift measured.
11. **PASS** — Categorical drift measured.
12. **PASS** — Score drift measured.
13. **PASS** — Delayed labels verified.
14. **PASS** — Future labels prevented.
15. **PASS** — Performance uses eligible labels.
16. **PASS** — Unavailable metrics handled.
17. **PASS** — Controlled replay reproducible.
18. **PASS** — Natural replay executed.
19. **PASS** — Actual drift measurements persisted.
20. **PASS** — Policy configurable.
21. **PASS** — Events generated.
22. **PASS** — SQLite reopened and audited.
23. **PASS** — Evidently disposition documented.
24. **PASS** — Seven experiments executed.
25. **PASS** — Required suite passed.
26. **PASS** — Ruff lint passed.
27. **PASS** — Formatting passed.
28. **PASS** — Documentation updated.
29. **PASS** — Generated data and secrets absent from staging.
30. **PASS** — Local checkpoint created.
31. **PASS** — Execution report generated.

## O. Limitations and blockers

The champion's weak discrimination, uncalibrated scores and high flagged fraction constrain interpretation. The fixed training reference uses in-sample scores. Small samples withhold drift or performance. KS p-values are approximate for tied, ordered rows. Synthetic changes share a changing historical backdrop and have no validated outcome mechanism. Unflushed labels remain withheld and cannot be resumed from the stored count alone. No remaining Day 3 blocker.

## P. Day 4 readiness

The recorded predictions, eligible labels, quality and drift events, version pins and reference identifiers are available for authorized Day 4 work. Day 4 needs its own retraining eligibility gates, temporal assessment windows, challenger validation and explicit reference renewal.
