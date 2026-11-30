# Monitoring engine

The CLI pins the registry name, version, source run and threshold. Reference preparation reads only verified initial training data. It fingerprints the canonical profile JSON, including lineage, fixed bins, numeric arrays for exact KS inputs, category counts, null and unknown counts, score distribution, positive rate and validation performance baseline. The reference's score distribution is in-sample and is a comparison point for subsequent populations. It does not estimate generalization. Loading a changed profile or mismatched reference configuration fails before replay.

The monitoring partition reader verifies exact file hashes, schema, targets and row counts. It authorizes train, validation and replay. The Day 2 reader retains its original train/validation boundary. Holdout is rejected before file access.

## Persistence

`artifacts/day03/monitoring.db` contains profiles, runs, batches, predictions, labels, events and performance. UUID run IDs establish namespaces for logical batch and record IDs. Valid predictions carry source row, class, threshold, score and validated inputs. Batches persist quality and distribution measurements. Performance rows carry cohort and arrival identifiers. Registry version and reference hash join through the run. Foreign keys, composite primary keys and separate inference and label transactions enforce attribution and prevent duplicate labels. MLflow uses its original separate database.

Performance reads persisted scores and permits only label rows that have arrived by the evaluation sequence. The rolling window pools eligible prediction records from the most recent three original cohorts. Undefined ranking metrics use JSON null. Insufficient labels withhold cohort metrics. Coverage is released labels divided by predictions. The rolling balanced accuracy alert compares against initial validation balanced accuracy and records the underlying metrics. Track prevalence alongside F1 and Average Precision.

The module's summary and report commands read persisted results and can filter by run ID. UTC timestamps denote actual event processing time. Historical observation ordering uses source row and cohort sequence.
