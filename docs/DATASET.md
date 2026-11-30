# UCI Bank Marketing

Moro, S., Rita, P., & Cortez, P. (2014). Bank Marketing [Dataset]. UCI Machine Learning Repository. [Dataset DOI](https://doi.org/10.24432/C5K306).

Credit the creators and UCI, link the license, and indicate changes when redistributing derived data. The local outputs select the full additional dataset, project the pre-call schema and split rows by source order. [Official dataset and license](https://archive.ics.uci.edu/dataset/222/bank+marketing) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The official archive contains `bank-additional.zip`, which contains `bank-additional-full.csv`. The file uses semicolons, 41,188 observations, 20 input fields and binary target `y`, where `yes` indicates subscription to a term deposit. The repository page describes multiple variants, including an older 45,211-row file. This project uses the full additional variant ordered from May 2008 to November 2010. Complete per-record dates and customer identifiers are unavailable. Replay uses source row order.

## Verified feature contract

- Client snapshot fields are `age`, `job`, `marital`, `education`, `default`, `housing`, and `loan`. They require a point-in-time snapshot.
- Scheduled call fields are `contact`, `month`, and `day_of_week`. They are eligible when the scoring instant is immediately before a scheduled call and these values are known at that instant.
- Campaign fields are `campaign`, `pdays`, `previous`, and `poutcome`. The current call is included in `campaign`, so the production equivalent is prior contacts in the campaign plus the call about to be placed. Keep `pdays=999` as the source sentinel for no prior contact, with interpretation documented in preprocessing. Prior outcomes need point-in-time provenance.
- Economic indicators are `emp.var.rate`, `cons.price.idx`, `cons.conf.idx`, `euribor3m` and `nr.employed`. Their publication time and vintage are unverified. The 19-feature dataset treats them as available in this retrospective demonstration. Confirm availability or exclude them before a real pre-call deployment.
- `duration` is post-call and excluded from every prepared partition. The target remains in CSVs for evaluation or simulated label delivery and is absent from the model-feature list.
- Numerical source fields comprise `age`, `duration`, `campaign`, `pdays`, `previous` and the five economic indicators. The other ten source inputs are categorical. Literal `unknown` is preserved as its own category. Blank inputs fail schema validation. Exact duplicate rows are counted and retained because repeated records may be valid.

## Integrity and isolation

Both archive and extracted CSV SHA-256 values are pinned to the retrieved official copy in [data configuration](../configs/data.toml). ZIP CRC verification and exact member allowlists supplement the SHA-256 and schema checks. The first successful run can cache the official archive locally. If a cached archive is damaged, preserve or remove the damaged local archive and rerun preparation to fetch a replacement.

The 50/15/25/10 split uses cumulative percentages rounded down to zero-based exclusive boundaries. Every partition has both target classes, so the proposed boundaries are retained. Subscription prevalence shifts from 4.68% in train to 45.93% in final holdout, which limits direct cross-window metric comparisons. Treat this shift as a dataset property and report it with the eventual results.

Training, threshold tuning and promotion must use development paths and eligible data only. Fit transformations on the relevant training window. The final holdout lives outside the processed directory and requires explicit final evaluation access from the partition resolver. This is an accidental-use safeguard. The original archive still contains every row, and aggregate counts are inspected for ingestion acceptance. Use the manifest feature allowlist to form inputs, release replay labels only when scheduled, and use the raw CSV solely for data preparation and verification. Source-level distributions are descriptive summaries.
