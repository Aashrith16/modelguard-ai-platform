# Day 2 training methodology

The training command reads only the initial training and validation CSVs. It checks exact SHA-256, ordered schema, row count, and target counts against the Day 1 manifest. Replay and holdout are rejected before file resolution. Run `verify-data` under the training module for a Day 2-safe integrity check.

Each learned model gets two hyperparameter configurations and three expanding folds from the initial training partition. Both classes must occur on both sides of every fold. If a fold fails that check, the program reports the event and tries a two-thirds chronological split with the same representation requirement. Hyperparameters maximize pooled out-of-fold Average Precision. The selected model's threshold maximizes pooled out-of-fold F1 over the configured grid, breaking ties by precision then higher threshold. The OOF predictions serve both selection steps, so these metrics are tuning diagnostics. Only the single final fit uses all initial training records. The original 0.5 threshold is retained in the diagnostics. The Dummy prior classifier uses 0.5 and supplies the floor for validation.

Each complete pipeline validates inputs, imputes numerical medians and categorical unknowns, then one-hot encodes categorical inputs. Logistic Regression scales numerical features and uses class weights, as does Random Forest. XGBoost uses the negative-to-positive ratio computed anew for each fit. Both trees use bounded CPU threads. Preprocessing fits inside each chronological training fold. Compare the two feature contracts independently using the same folds and validation window.

## Champion policy

Only a learned conservative-contract pipeline is eligible. It must beat the Dummy on both validation F1 and Average Precision, make at least one correct positive prediction, and pass serialization equivalence. Rank eligible candidates by F1, Average Precision, precision, recall, lower median single-record latency, then algorithm name. Full-contract models remain diagnostic. Validation is used for selection and does not provide an unbiased final estimate. A repeat run preserves the existing initial champion alias. Day 4 will own promotion and rollback.

Average Precision is the non-interpolated precision–recall summary reported by scikit-learn. Calibration curves and Brier scores diagnose uncalibrated scores. Undefined measures are recorded as JSON null and omitted from MLflow's numeric metrics. Reported fit time is the final fit. Steady-state latency uses three warmups, then 25 calls to the full input-to-score pipeline for one or 256 validation records. It excludes data loading and model loading. Joblib size is for the compressed standalone bundle. See the [execution report](DAY_02_REPORT.md) for measured results.

## Commands

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[dev,training]'
& $py -m modelguard.training verify-data
& $py -m modelguard.training eda
& $py -m modelguard.training train
& $py -m modelguard.training verify
& $py -m modelguard.training predict --record configs/sample_record.json
```

The training command performs comparison, tracking and initial registration. The verify command runs independently, checks persisted runs and artifact entries, and compares a registered version's scores and labels with the original fit. Use distinct `--output` and `--tracking` paths when reproducing against a fresh registry.
