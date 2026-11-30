# Architecture

Day 1 implements official source verification, schema validation, profiling, partitioning and integrity verification. Day 2 adds a development-only partition reader, fold-local preprocessing, chronological threshold tuning, validation, SQLite-backed MLflow tracking, initial champion registration and a versioned Python inference interface. Day 3 pins the experimental champion and reference, simulates chronological replay, validates records before scoring, and persists distribution metrics, alerts and delayed-label performance in a separate SQLite database. Day 4 extends that monitoring database with point-in-time retraining, disjoint challenger evaluation, lifecycle decisions, and journaled MLflow alias and reference changes. The API and frontend remain planned.

```mermaid
flowchart LR
  Train[Verified train partition] --> Fold[Expanding folds with fold-local pipelines]
  Fold --> Tune[Select hyperparameters and threshold]
  Tune --> Fit[Refit on initial training]
  Validation[Verified validation partition] --> Compare[Evaluate and compare]
  Fit --> Compare --> Tracking[(MLflow and SQLite)]
  Compare --> Registry[Register eligible conservative champion]
  Registry --> Predict[Load pinned version and apply stored threshold]
```

## Overall system

```mermaid
flowchart LR
  UCI[Official UCI archive] --> Data[Day 1 data pipeline]
  Data --> Train[Training and evaluation]
  Data --> Replay[Historical replay]
  Train --> Registry[MLflow registry]
  Registry --> API[FastAPI prediction service]
  Replay --> API --> Monitor[Monitoring]
  Monitor --> Worker[Retraining worker] --> Registry
  Monitor --> DB[(SQLite events and metrics)]
  Worker --> DB
  DB --> API --> UI[React dashboard]
```

## Data processing

```mermaid
flowchart LR
  Download --> Cache[Verify archive and member hashes]
  Cache --> Parse[Validate schema and profile in source order]
  Parse --> Project[Exclude duration from model inputs]
  Project --> T[Training]
  Project --> V[Validation]
  Project --> R[Replay]
  Project --> H[Isolated final holdout]
  Project --> M[Manifest and hashes]
```

## Prediction

```mermaid
flowchart LR
  Record --> Check{Valid input?}
  Check -->|No| Error[Record quality failure]
  Check -->|Yes| Snapshot[Resolve active model snapshot]
  Snapshot --> Score[Preprocess and score]
  Score --> Result[Record version, probability, class and latency]
```

## Drift detection

```mermaid
flowchart LR
  Window --> Quality{Quality passes?}
  Quality -->|No| Quarantine[Record quality incidents]
  Quality -->|Yes| Compare[Compare reference and incoming distributions]
  Compare --> Gate[Apply sample, effect and alert thresholds]
  Labels[Arrived labels] --> Performance[Compute verified performance]
  Performance --> Gate --> History[Persist monitoring results]
```

## Automated retraining

```mermaid
flowchart LR
  Alert --> Policy{Policy, labels, quality, cooldown and resources pass?}
  Policy -->|No| Record[Record ineligibility]
  Policy -->|Yes| Job[Start guarded job]
  Job --> Data[Select past eligible labeled records]
  Data --> Fit[Fit challenger]
  Fit --> Evaluate[Evaluate on untouched recent window]
```

## Champion–challenger evaluation

```mermaid
flowchart LR
  Window[Same untouched window] --> Champion[Score champion]
  Window --> Challenger[Score challenger]
  Champion --> Compare[Compare F1, precision, recall, ranking and latency]
  Challenger --> Compare
  Compare --> Gates[Evaluate compatibility and configured improvement gates]
```

## Promotion and rejection

```mermaid
flowchart LR
  Verdict{Gates pass and artifact loads?}
  Verdict -->|No| Reject[Retain champion and record rejection or failure]
  Verdict -->|Yes| Switch[Switch champion safely]
  Switch --> Archive[Archive prior champion and record promotion]
```

## Rollback

```mermaid
flowchart LR
  Request[Confirm approved version and reason] --> Check{Artifact present and compatible?}
  Check -->|No| Keep[Retain champion and record error]
  Check -->|Yes| Restore[Restore approved version safely]
  Restore --> Log[Record reason, timestamp, previous and restored versions]
```
