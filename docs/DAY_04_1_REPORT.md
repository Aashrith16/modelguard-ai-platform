# Day 4.1 execution report

1 December 2026

## A. Overall status

**COMPLETE.** The checkpoint implemented the four approved enhancements and ran them against registered models and eligible development observations. Version 1 remains the experimental champion. The seven-page frontend specification is documented for Day 5.

## B. Repository and environment

Started from clean `main` at `6aa19f9` with no remote. Python 3.12.6 on Windows 11, NumPy 2.5.5, scikit-learn 1.7.2, XGBoost 3.0.5 and MLflow 3.5.1. The existing 48 tests passed before implementation. SHAP 0.51.0 was added as an optional extra and installed with Numba 0.68.1, llvmlite 0.50.0, slicer 0.0.8 and tqdm 4.70.1. Core dependency versions were retained.

## C. Explainable AI

Registered versions 1 and 2 used LinearExplainer in log odds. Each report explained 128 validation records globally, plus three representative local records, using 64 training background records. Both aggregate encoded columns within each source feature using signed sums. Global importance is the mean absolute grouped value. Local reports retain original values and the model artifact source.

| Version | Top mean absolute contributions in log odds | Largest global additivity residual | Global evaluation ms |
| --- | --- | ---: | ---: |
| 1 | education 0.0649, job 0.0481, marital 0.0454 | 1.25e-16 | 23.87 |
| 2 | default 0.3324, age 0.1668, job 0.1392 | 2.22e-16 | 25.75 |

TreeExplainer passed additivity tests on actual fitted Random Forest and XGBoost fixtures. Random Forest output is positive-class probability and XGBoost output is raw binary log odds. The two actual registry plots use the native logistic score scale. Results depend on the bounded background and do not establish causation. [Methods](EXPLAINABLE_AI.md)

## D. Shadow deployment

Champion 1 generated every served prediction in the three diagnostic runs. Version 2 starts at batch 9, after the last original selection label could have arrived at batch 8 and beyond source row 29,771. Version 3 starts at batch 14, after batch 13 and beyond source row 32,271. The following comparison excludes labels with arrivals after the stated evaluation sequence.

| Candidate | Session | Batches scored | Predicted / matched | Agreement | Extra median batch ms | Shadow verdict |
| --- | --- | --- | --- | ---: | ---: | --- |
| 2 | `784e3d7800dc4c50b1085927c47d2268` | 9–16 | 4000 / 4000 | 10.72% | 13.00 | SHADOW_PASSED |
| 2 | `63b04caf0ba24418bf60516a642f8bd0` | 9–9 | 500 / 0 | 10.20% | 9.58 | SHADOW_DEFERRED |
| 3 | `4a7319bee604457693b144b1fb258555` | 14–21 | 3797 / 3000 | 61.71% | 12.65 | SHADOW_PASSED |

| Candidate experiment | Model | F1 | Precision | Recall | Balanced accuracy | ROC-AUC | Average Precision | Positive rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v2 full | champion | 0.1281 | 0.0686 | 0.9745 | 0.5005 | 0.5324 | 0.0747 | 0.9735 |
| v2 full | shadow | 0.1198 | 0.1101 | 0.1314 | 0.5266 | 0.5702 | 0.0879 | 0.0818 |
| v3 full | champion | 0.1998 | 0.1113 | 0.9701 | 0.5000 | 0.5017 | 0.1143 | 0.9700 |
| v3 full | shadow | 0.2117 | 0.1267 | 0.6437 | 0.5439 | 0.5665 | 0.1569 | 0.5657 |

Version 2 had 6.85% actual prevalence and 100% overall label coverage. Version 3 had 11.13% prevalence and 79.01% overall label coverage at the last production batch, with all matured predictions labeled. Evidence for the short version 2 run was insufficient to calculate performance. The version 3 supplemental pass could not overwrite its original rejected status. An isolated full lifecycle test verified rejection of an indistinguishable shadow, isolation of a scoring failure, and promotion of a valid candidate only after delayed evidence passed the supplemental gate. The persisted production-score joins had zero mismatches. [Shadow policy](SHADOW_DEPLOYMENT.md)

## E. Prediction uncertainty

Sigmoid and isotonic score mappings fitted on the first 2,471 initial validation records and evaluated on the following 3,707. Raw thresholds and versions remained operationally unchanged. The mapping comparison is exploratory because validation was involved in prior model selection.

| Score | Brier | Log loss | ECE, ten equal-width bins |
| --- | ---: | ---: | ---: |
| raw | 0.2537 | 0.7003 | 0.4465 |
| sigmoid | 0.0530 | 0.2169 | 0.0081 |
| isotonic | 0.0544 | 0.2200 | 0.0106 |

The 0.05 margin around version 1's 0.40 threshold accepted 3,481 and abstained on 226 records. Coverage was 93.90%, with negative and positive coverage 93.94% and 93.27%. Accepted precision was 0.0559, accepted recall 0.9845, accepted F1 0.1058, and whole-population recall 0.9183. Accepted error was 92.76% versus 91.32% with equal-coverage random abstention and 91.26% with full coverage. Every nonzero tested margin had higher accepted error than the no-abstention baseline. The diagnostic policy remains opt-in and confers no observed reliability benefit. [Calibration and risk–coverage](PREDICTION_UNCERTAINTY.md)

## F. Drift diagnostics

- **Gradual age**, batch 6. PSI 1.0727. The below-28 bin fell from 7.45% to zero and contributed 0.3178 PSI. Age ranked fourth for version 1. The controlled upward age shift explains the test intervention. Labels are unavailable.
- **Categorical job**, batch 5. Jensen–Shannon divergence 0.2307. The synthetic job category increased by 37.00 percentage points and contributed 0.1850 divergence. Job ranked second. Labels are unavailable for the feature-mutation run.
- **Natural previous contacts**, batch 2. PSI 1.6483. Nonzero previous contacts were 18.00% of incoming observations and contributed 1.6083 PSI. Previous contacts ranked tenth. Performance was unavailable at batch 2. At sequence 4 the original cohort showed F1 0.2099, balanced accuracy 0.4989, Average Precision 0.1689 and prevalence 11.80%. The source of the natural distribution change remains unknown.

The JSON records full bin/category decompositions, thresholds, model context and evidence-based investigation text. [Diagnostic methods](DRIFT_DIAGNOSTICS.md)

## G. Regression and lifecycle integrity

Fresh SQLite queries matched the starting registry alias, all three version/run/state tuples, both original lifecycle rows and the SHA-256 of the archived Day 4 cohort comparison. The regression suite also exercises legacy promotion, rejection and rollback, while the new required-shadow test uses a separate registry. The historical comparison digest remained `e2af4c7c81fe182aaabb3c655bbadb47e9f7a8176619941325400ea39c2ddb86`. The supplemental required gate applies only to new candidates and preserves the original 13 checks.

## H. Data integrity

SHAP used initial train and validation. Calibration used two disjoint chronological validation segments. Shadow scored a fresh run over the verified replay partition, after the original candidate boundaries, using same-run prediction-label joins with explicit eligible arrival sequences. Drift diagnostics read stored Day 3 evidence. Neither the commands nor the test fixtures read the final holdout. Its path remains rejected before I/O.

## I. Testing and quality

- `.\.venv\Scripts\python.exe -m pytest` before implementation passed the 48 existing tests.
- `.\.venv\Scripts\python.exe -m pytest --tb=short` after implementation collected and passed 55 tests in 22.67 seconds, with zero failures and zero skips.
- `.\.venv\Scripts\python.exe -m ruff check .` passed. `.\.venv\Scripts\python.exe -m ruff format --check .` verified 27 formatted files.
- `.\.venv\Scripts\python.exe -m pip check` reported no broken requirements. Fresh SQLite integrity and foreign-key checks passed.

## J. Reproduction commands

```powershell
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[dev,training,explain]'
& $py -m modelguard.enhancements explain --versions 1 2
& $py -m modelguard.enhancements uncertainty --versions 1
& $py -m modelguard.enhancements drift
& $py -m modelguard.enhancements shadow --candidate 2
& $py -m modelguard.enhancements shadow --candidate 2 --batches 1
& $py -m modelguard.enhancements shadow --candidate 3
```

JSON and PNG artifacts are in `reports/generated/day04_1/`. Shadow reproduction appends a separate simulation with the same configuration and fresh IDs.

## K. Git checkpoint

Implementation commit `245f730e3c104877618d7894aa305325282251da`, **Add SHAP, prospective shadow gates, abstention and drift diagnostics**. Added five Python modules, enhancement and legacy configuration, four technical documents and new tests. Updated the existing adaptive and monitoring hooks, lifecycle guard, package extras, blueprint, roadmap, README and design specification. The report is a follow-up commit. Staged whitespace, credential-pattern and ignored-artifact checks passed. The working tree is clean on `main`, with no remote configured.

## L. Acceptance criteria

1. **PASS** — Existing regressions pass.
2. **PASS** — Original model registry and lifecycle intact.
3. **PASS** — Final holdout protected.
4. **PASS** — Local SHAP verified.
5. **PASS** — Global importance generated.
6. **PASS** — Original feature grouping verified.
7. **PASS** — Shadow output separate from serving.
8. **PASS** — Prospective boundaries verified.
9. **PASS** — Delayed-label shadow comparison verified.
10. **PASS** — Original and supplemental gates enforced.
11. **PASS** — Calibration diagnostics generated.
12. **PASS** — Selective decisions work.
13. **PASS** — Original binary output preserved.
14. **PASS** — Risk–coverage evaluated.
15. **PASS** — Abstention limitations reported.
16. **PASS** — Numerical contributors verified.
17. **PASS** — Categorical contributors verified.
18. **PASS** — Evidence-based summaries generated.
19. **PASS** — Actual experiments executed.
20. **PASS** — Existing self-healing remains operational.
21. **PASS** — Required suite passes.
22. **PASS** — Ruff lint passes.
23. **PASS** — Formatting passes.
24. **PASS** — Documentation updated.
25. **PASS** — Seven-page specification updated.
26. **PASS** — Generated data and secrets excluded.
27. **PASS** — Local checkpoint exists.
28. **PASS** — Completion report generated.

## M. Limitations and blockers

Shadow findings use previously inspected replay. Agreement and gains can change by horizon and version. SHAP dependence on the chosen background and limited sample constrains interpretation. Calibration was exploratory and does not qualify a replacement version. Abstention worsened reliability in the tested grid. Drift contributions and performance are observational. The synchronous local shadow stage has a finite horizon and can defer without enough labels. No Day 4.1 implementation blocker remains.

## N. Day 5 readiness

`ModelExplainer.local` and `global_importance`, `SelectivePolicy.evaluate`, `evaluate_uncertainty`, `start_shadow`, `cancel_shadow`, `get_shadow`, `evaluate_shadow` and `diagnose` provide application interfaces. Day 5 can wire these into Overview, Live Monitor, Drift Intelligence, Model Registry, Retraining, Explainable AI and System Health. It must retain the three-colour palette and Inter Variable, present uncertainty as diagnostic, and handle missing evidence and recoverable errors explicitly.
