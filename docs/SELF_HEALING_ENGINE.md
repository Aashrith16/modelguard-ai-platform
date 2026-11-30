# Self-healing engine

Day 4 extends the monitoring database with retraining decisions, jobs, approved versions, active state and a lifecycle operation journal. Day 3 tables and records are preserved. A synchronous hook runs after the current batch's inference transaction and eligible label release. It evaluates policy, trains and evaluates a candidate when eligible, then returns the model and reference for the next batch. A post-run logical label flush updates performance only.

Each prediction remains linked to its original batch and decisions use only persisted predictions. New batch metadata stores the exact serving version and reference. Rolling performance uses the threshold originally attached to each prediction. Ranking across model versions may combine score scales and should be interpreted cautiously.

`adaptive.attempt` is the bounded request interface, `retraining.assess` returns eligibility and evidence, `adaptive.inspect_rows` retrieves jobs, gate payloads and history, and `monitor_store.read_summary` retrieves simulation status. `Lifecycle.active` returns the serving model and its reference. `Lifecycle.transition` handles explicit rollback and approved promotion. A CLI is available through `python -m modelguard.adaptive`. Use `--help` to see path overrides. [Execution and command examples](DAY_04_REPORT.md)
