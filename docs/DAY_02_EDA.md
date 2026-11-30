# Day 2 exploratory data analysis

All summaries and charts use the initial training partition, source rows `[0, 20594)`. It has 20,594 records and 20 columns after excluding call duration, including the target. There are 963 positives (4.68%) and 19,631 negatives. A majority strategy can appear accurate in this dataset, so the experiment uses Average Precision for tuning and F1 for threshold and champion selection.

- The median age is 39 years (19–61). Current-campaign counts range from 1 to 56 with a median of 2. The long tail has valid counts and remains in the diagnostic contract.
- There are 5,984 `default=unknown` records. The most frequent occupation is `blue-collar` with 5,572 records. Preserve unavailable categorical values as explicit levels.
- Every training row has `pdays=999`, `previous=0` and `poutcome=nonexistent`. These are documented pre-call history inputs, and their lack of variation limits what the initial model can learn. Category-risk plots are descriptive. There is no evidence in this partition that prior-outcome differences discriminate subgroups.
- Pearson correlation between `euribor3m` and `nr.employed` is approximately 0.890. Constant numerical fields give undefined correlations, so the heatmap leaves those cells blank. Economic inputs have unverified point-in-time availability and remain diagnostic-only.
- The 940 duplicate rows counted after feature projection include the label in the comparison. Removing duration makes many more records identical than in the raw archive. Keep rows in chronological order because repeated calls are plausible and there is no customer identifier. IQR flags summarize tails and are sensitive to discrete or concentrated data. They do not trigger clipping or deletion.

Run `.\.venv\Scripts\python.exe -m modelguard.training eda` to regenerate `reports/generated/day02/eda/summary.json` and five PNGs for the target, numerical distributions, category frequencies, correlation heatmap and selected feature–target relationships. The JSON lists per-column missing and unknown counts, quantiles, categories, IQR flags and defined Pearson pairs.
