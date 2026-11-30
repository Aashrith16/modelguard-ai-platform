# Day 2.1 model diagnostics

The comparison uses the original seven Day 2 runs. Development data is confined to the verified initial training and validation partitions. The diagnostic command does not write to MLflow or the registry.

| Algorithm | Contract | OOF F1 | OOF Average Precision | Validation F1 | Validation Average Precision | Validation ROC-AUC | Validation Brier |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dummy prior | conservative | — | — | 0.0000 | 0.0529 | 0.5000 | 0.0502 |
| Logistic Regression | conservative | 0.1005 | 0.0531 | 0.1004 | 0.0592 | 0.5122 | 0.2523 |
| Logistic Regression | full | 0.1032 | 0.0513 | 0.0848 | 0.0461 | 0.4086 | 0.3157 |
| Random Forest | conservative | 0.1009 | 0.0568 | 0.1011 | 0.0518 | 0.4984 | 0.2419 |
| Random Forest | full | 0.1092 | 0.0599 | 0.0839 | 0.0417 | 0.4065 | 0.2841 |
| XGBoost | conservative | 0.1016 | 0.0558 | 0.1011 | 0.0484 | 0.4805 | 0.2491 |
| XGBoost | full | 0.1054 | 0.0582 | 0.0868 | 0.0400 | 0.3833 | 0.3201 |

Initial validation has 327 positives of 6,178, or 5.293%. The prevalence is the no-skill precision reference for a random ranking. An uninformative ranking has expected ROC-AUC 0.5. Finite random rankings can vary around these references. The majority rule achieved accuracy 0.9471, balanced accuracy 0.5000 and F1 zero. The always-positive rule achieved F1 0.1005 and balanced accuracy 0.5000. Both assign constant scores and have Average Precision 0.0529. Champion Average Precision exceeds prevalence by 0.0063 absolute. Both other conservative models and all full-contract models are below prevalence.

The three expanding folds used 15,444 pooled out-of-fold records at 5.251% prevalence. The selected conservative Logistic Regression had OOF F1 0.1005 and Average Precision 0.0531. Hyperparameters used OOF Average Precision and a fixed grid selected the threshold by OOF F1. The 0.40 threshold flagged 95.97% of validation. The following counterfactuals use already-observed validation data for interpretation.

| Threshold | Precision | Recall | F1 | Flagged fraction |
| --- | ---: | ---: | ---: | ---: |
| 0.30 | 0.0529 | 0.9969 | 0.1004 | 0.9977 |
| 0.40 | 0.0530 | 0.9602 | 0.1004 | 0.9597 |
| 0.50 | 0.0543 | 0.5872 | 0.0994 | 0.5725 |
| 0.60 | 0.1538 | 0.0061 | 0.0118 | 0.0021 |

ROC-AUC and Average Precision stay fixed when the threshold alone changes. Threshold 0.40 is useful for reproducible monitoring and produces too many positives for credible campaign targeting. Threshold 0.60 flags thirteen records and captures just two positives. The positive score's validation median was 0.5062 with 5th–95th percentile 0.4208–0.5562, against a 5.29% target prevalence. The weighted model's Brier score of 0.2523 and the existing calibration plot indicate poor absolute probability interpretation. From initial training to validation, target prevalence increased from 4.68% to 5.29%; age PSI was 0.273 and prior contact count PSI was 0.752, partly because the latter was constant in training. Score quantiles moved modestly. These observations support distribution change without proving a causal explanation for weak ranking.

## One exploratory alternative

An unweighted conservative Logistic Regression reuses the already selected regularization and the original expanding fold boundaries. Its threshold 0.04 was developed on chronological training-only OOF scores. On the already-observed validation partition it yielded F1 0.1021, Average Precision 0.0577, ROC-AUC 0.5127, Brier 0.0502, and 89.22% positive predictions. Lower Brier reflects closer probability scale under this prevalence. Average Precision fell and the flag rate remained high. The result does not justify a champion change.

## Feature decision and freeze

A deployment with an independently logged, point-in-time contact schedule could use intended channel, planned month and weekday. A campaign event log could provide prior attempts plus the prospective attempt. UCI documents realized contact attributes and a count including the observed contact. Those definitions do not verify comparable pre-call snapshots. The series frequencies do not establish publication or revision times for economic values. All nine uncertain features stay excluded from the frozen champion. Duration remains excluded as post-call information. [Official UCI Bank Marketing documentation](https://archive.ics.uci.edu/dataset/222/bank+marketing)

The version-1 logistic champion and threshold 0.40 were preserved and pinned by registered model name, version and run ID. The quantile reference configuration was written and verified before streaming replay access. The model remains an experimental monitoring baseline.

Run `.\.venv\Scripts\python.exe -m modelguard.model_diagnostics` to regenerate the JSON, precision–recall curves and score histograms in `reports/generated/day03/`.
