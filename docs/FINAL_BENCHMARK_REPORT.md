# Final benchmark

The frozen comparison scored all 4,119 chronological holdout observations. Both replay systems received them in the same order. The original full-population replay endpoint failed because the existing age rule rejected five records. A documented amendment reports the paired operational result on the 4,114 valid predictions. The amendment preceded inspection of outcome metrics. It retained the model, monitoring, retraining, and shadow policies. [Frozen protocol](FINAL_EVALUATION_PROTOCOL.md)

## Frozen models

| Model | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | AP | Brier | Positive rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial v1, threshold 0.40 | .4613 | .4981 | .4584 | .9514 | .6187 | .4980 | .4674 | .2549 | 95.34% |
| Previously approved v2, threshold 0.60 | .5868 | .5795 | .5572 | .4894 | .5211 | .6049 | .5677 | .2523 | 40.35% |
| Development majority negative | .5407 | .5000 | Undefined | .0000 | .0000 | .5000 | .4593 | .4593 | 0% |
| Always positive | .4593 | .5000 | .4593 | 1.0000 | .6295 | .5000 | .4593 | .5407 | 100% |

Actual prevalence and random-ranking AP reference both equal 0.4593 (1,892 positives). Confusion cells are TN, FP, FN, TP. Initial v1: 100, 2,127, 92, 1,800. Version 2: 1,491, 736, 966, 926. Majority negative: 2,227, 0, 1,892, 0. Always positive: 0, 2,227, 0, 1,892.

V1 single-record inference took 18.81 ms median and 28.92 ms p95. V2 took 12.05 ms median and 18.25 ms p95. Each timing used 128 evenly spaced inputs after warm-up. Timings include preprocessing and scoring and describe this local Windows run. V1's F1 trails the always-positive baseline, and its ROC-AUC is close to 0.5. V2 improved ranking and balanced accuracy relative to v1 with lower recall and F1. Neither result selected a new production model.

## Prequential replay

| Matched population | n | Static F1 | Adaptive F1 | Static AP | Adaptive AP | Balanced accuracy for both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pooled overall, also the initial-version window | 4,114 | .6187 | .6187 | .4683 | .4683 | .4981 |
| Post-switch | 0 | — | — | — | — | — |

Both systems had accuracy .4614, precision .4584, recall .9513 and positive prediction rate 95.33%. The matched population had 1,890 positives (45.94%). Prediction coverage was 99.88% of received observations; label coverage was 100% of predictions after the terminal flush. The pooled F1 and AP differences were both 0.0000 absolute and 0% relative. Every predicted score, class and serving version matched.

| Cohort | Matched n | F1, both | Balanced accuracy, both | AP, both |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 497 | .4850 | .5079 | .3555 |
| 2 | 499 | .5400 | .5002 | .3685 |
| 3 | 499 | .5630 | .5054 | .4407 |
| 4 | 500 | .6335 | .4993 | .5217 |
| 5 | 500 | .6975 | .4890 | .5624 |
| 6 | 500 | .6720 | .4933 | .5050 |
| 7 | 500 | .6915 | .4922 | .5423 |
| 8 | 500 | .6329 | .5013 | .4742 |
| 9 | 119 | .6199 | .4896 | .4841 |

The nine cohort F1 differences are unchanged, with zero improvements, deteriorations or undefined pairwise differences. Pooled results use individual predictions. The chronological windows and short horizon prevent a dependable temporal confidence interval. The equal paired predictions are an observed result, and the experiment cannot establish how adaptation would perform on a longer horizon.

![Per-cohort F1, balanced accuracy, AP and serving model](assets/final-chronological-metrics.webp)

[Frozen and adaptive precision–recall curves](assets/final-precision-recall.webp)

## Lifecycle

Six feature drift alerts occurred at batch 2 (age, default, job, pdays, poutcome and previous), alongside a score drift alert. Score drift recurred at batch 6. One point-in-time retraining job ran at batch 6. Candidate v4 passed 12 gates and failed the F1 baseline gate, so it never entered shadow. There were zero promotions, deferred jobs or rollbacks. Eligibility was recorded as no qualifying alert on five batches, insufficient labels on two, eligible on one and cooldown on one. Version 1 served every batch. The candidate's audited maximum label arrival for each window was no later than its decision sequence.

| Timing | Static | Adaptive |
| --- | ---: | ---: |
| Batch inference median | 10.98 ms | 11.81 ms |
| Batch inference p95 | 12.52 ms | 16.44 ms |
| Entire replay | 0.72 s | 3.93 s |

The adaptive retraining attempt consumed 2.94 seconds, including fit, evaluation and registry operations. No shadow overhead was incurred. The latency differences are small-sample local measurements.

## Development robustness evidence

The earlier development replays are preserved separately. Stable control emitted no alerts. Controlled gradual age, sudden age and categorical shifts were detected in two, one and one batches respectively. The quality scenario rejected 3,130 malformed observations. The monitoring audit verified 17,118 released labels across experiments. Development v2 passed all 13 gates, served from batch 9, and rolled back to v1. Historical v3 failed balanced accuracy, F1 and precision. The later controlled shadow test matched 4,000 labels and preserved v1 serving during the trial. A short shadow window deferred with no released labels. Grouped SHAP effects reproduced log odds for v1 and v2. The opt-in policy abstained on 226/3,707 and increased accepted error from 91.26% to 92.76%. Drift contributor analysis identified controlled age and job changes and natural prior-contact shifts. The causes of those natural shifts remain unknown. [Monitoring](DAY_03_REPORT.md) · [Lifecycle](DAY_04_REPORT.md) · [Advanced diagnostics](DAY_04_1_REPORT.md)

## Reproduction and artifacts

Use the original Day 1–4.1 local Windows artifacts with their paths intact. Run these commands from a clean checkout. The rewritten commit identifies the identical frozen protocol tree and configuration. Initialize fresh evaluation output paths for each run. The evaluator verifies the checked-in protocol, code and configuration, plus original artifacts and holdout digests.

```powershell
git switch --detach 6e54c86f9e606df997b2c58ada81746b740f3062
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
.\.venv\Scripts\python.exe scripts/final_evaluation.py --protocol-commit 6e54c86f9e606df997b2c58ada81746b740f3062 --authorize-final-holdout --state artifacts/day07/reproduction --output reports/generated/day07/reproduction
git switch main
```

The completed run's directory is `reports/generated/day07/final/`. It contains the full aggregate JSON, model comparison and cohort CSVs, and five chart files covering pooled metrics, three chronological metrics, version changes, drift, precision–recall, confusion, latency and lifecycle. See the [publication-safe aggregate](FINAL_METRICS_SUMMARY.json). The isolated SQLite databases and access logs remain local.

This is a chronological split from one retrospective dataset. Aggregate holdout prevalence was visible in the Day 1 manifest. Per-row calendar dates and customer identifiers were unavailable. The setup assumes its ten pre-call features are point-in-time valid and simulates label delivery. The observed scores do not support commercial banking deployment.
