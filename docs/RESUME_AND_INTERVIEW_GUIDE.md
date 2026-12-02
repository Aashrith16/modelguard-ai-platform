# Resume and interview guide

[Public read-only demo](https://modelguard-ai-demo.onrender.com) · [ModelGuard AI source repository](https://github.com/Aashrith16/modelguard-ai-platform)

[Portfolio demo build and walkthrough](PUBLIC_DEMO_GUIDE.md)

## Resume entry

**ModelGuard AI — Self-Healing ML and Model Observability**

Built a reproducible local MLOps system that monitors delayed-label prediction quality and evaluates retraining candidates before deployment.

**Stack:** Python, scikit-learn, XGBoost, MLflow, SQLite, SHAP, FastAPI, React, TypeScript, Docker Compose, GitHub Actions configuration.

- Implemented numerical, categorical and score drift monitoring, input validation, and chronological replay with delayed ground truth.
- Built an MLflow champion–challenger lifecycle with 13 promotion gates, prospective shadow evaluation, journaled recovery and tested rollback.
- Integrated seven React monitoring views with FastAPI and verified model inference, explainability and restart persistence in Docker.
- Benchmarked 4,119 holdout observations. The matched operational replay covered 4,114, and the adaptive system rejected one challenger and matched static F1 and AP across nine cohorts.

**Concise option:** Built a Dockerized MLOps observability platform with delayed-label drift monitoring, MLflow model approval, shadow gates, rollback and seven React views. Evaluated on a frozen chronological holdout and reported the candidate rejection and unchanged adaptive metrics.

## One minute

I built ModelGuard to study what should happen after a model starts behaving differently. The service collects predictions and uses a versioned feature reference to track distribution drift. Labels are released later, so the system can separate observed performance from missing evidence. A challenger has to pass chronological evaluation and shadow scoring before a registry alias can change. I verified the workflow with real local data and synthetic controls. The initial model was weak on the final holdout, and the final adaptive run rejected its only candidate, so tracking and safeguards worked without producing an artificial improvement.

## Three minutes

The system serves a conservative, ten-feature bank marketing pipeline through FastAPI. MLflow stores fitted pipelines, lineage and the champion alias. SQLite stores replay events, predictions, delayed labels and a model lifecycle journal. React displays operational data through the API. Docker Compose uses Nginx and a separate backend with a named state volume. A fresh volume builds its own model lineage from development data.

I used chronological windows because random splitting could introduce future information through preprocessing, threshold calibration or label timing. The model excludes post-call duration and inputs whose decision-time availability is uncertain. Class imbalance and shifting prevalence make accuracy alone misleading. I report ranking and decision metrics, compare against trivial baselines, and separate pooled results from the cohort evidence.

Numeric monitoring uses PSI and the KS statistic, with thresholds and minimum batch sizes. Categorical monitoring uses Jensen–Shannon divergence. Drift alerts indicate a change in observed inputs or probabilities. Delayed outcome labels are needed to verify degraded performance, and the available data rarely establishes causality. Eligible retraining uses disjoint fit, calibration and validation windows with labels already released. Shadow receives later observations and cannot change serving until it passes. The journal checks state transitions and supports rollback. SHAP explains model log odds, and the attempted abstention policy worsened accepted error.

The final holdout compared v1 and historically approved v2 separately. V1 had ROC-AUC about .498 and predicted positive about 95% of the time. V2 ranked better but predicted under a different fixed threshold, and it was retained only as a comparison. The adaptive replay rejected its candidate and stayed on v1 for all nine cohorts. Engineering functionality and predictive readiness are separate conclusions.

## Interview prompts

- **Why not tune on the holdout?** Freeze thresholds, gates, reference and algorithm first. Only the prespecified prequential learner can consume eligible earlier labels. Any change to a reporting endpoint is recorded, and outcomes remain described within that endpoint.
- **PSI and KS?** PSI compares reference and incoming bin proportions. KS measures the largest difference between empirical cumulative distributions. Report an effect threshold and minimum support alongside a significance cutoff.
- **Can drift identify concept drift?** Changes in input or score distributions do not establish a change in the conditional label relationship. Verify performance using matching, released labels and investigate external causes separately.
- **Why a shadow gate and rollback?** Offline advancement can fail on later data. Shadow scores future matched rows without changing production; rollback uses an approved version and verifies it before updating the serving alias.
- **What did SHAP and calibration show?** SHAP contributions reproduced model log odds. Calibration and risk–coverage measured uncertainty separately. Distance-based abstention removed 226 observations and increased accepted error, so it remained opt-in.
- **What trade-offs remain?** One worker and SQLite simplify a reproducible local workflow. The public static demo uses recorded evidence. Hosting the full ML backend would require access controls, broader dependency migration, operational safeguards and prospective model validation. [Hosted CI](https://github.com/Aashrith16/modelguard-ai-platform/actions)
