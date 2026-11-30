# Model lifecycle

The retraining experiment logs its seed, parameters, lineage, evaluation and candidate through the existing SQLite-backed MLflow instance. Candidates have a separate version and lifecycle tag. Rejected versions stay in the registry. Version 1 remains available for reproducible static replay and as a rollback target after bootstrap.

Promotion requires the orchestrator's gate approval, candidate load, matching production features, valid stored threshold and representative prediction verification. It checks the expected champion under the lifecycle operation lock. SQLite records the previous version, target, reference, run, logical sequence and runtime before the MLflow alias changes. The next batch adopts the resulting version. Original predictions and references remain in the database.

An approved model receives a versioned score reference by rescoring the verified original training observations. Those rows are excluded from adaptive fitting, which uses only the replay labels. The original feature distributions stay fixed and score PSI uses the currently deployed model's reference. Rollback restores the previously approved target's stored reference. Prediction drift streaks reset when the score reference changes. [Recovery](ROLLBACK_AND_RECOVERY.md)
