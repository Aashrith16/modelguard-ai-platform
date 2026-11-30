# Project blueprint

ModelGuard AI demonstrates how a deployed binary classifier can be observed and maintained as incoming records, label availability and model performance change. The use case is pre-call term deposit subscription prediction using UCI Bank Marketing records.

## Scope and requirements

- Prepare and validate official data, enforce pre-call features, and reserve a chronological final holdout.
- Compare a simple baseline, Logistic Regression, Random Forest and XGBoost. Register the initial champion and serve single and batch predictions.
- Replay historical records, simulate delayed labels, expose statistical, prediction and performance drift, and track data quality and latency. Clearly label controlled scenarios.
- Trigger retraining only when policies, data quality, available labels, resources and cooldown allow it. Compare on a disjoint chronological window and retain both accepted and rejected decisions.
- Maintain one active champion, inventory archived and rejected versions, and support audited rollback after artifact and compatibility validation.
- Expose a documented local REST API and seven operational dashboard pages.

Run on Windows 11 using CPU and within 16 GB RAM. Use isolated reproducible dependencies, structured logs, safe concurrent state changes, and explicit unavailable states. Keep the application local and free of paid services. A public deployment would require authentication, authorization, rate limits and hardened infrastructure.

## Stack and responsibilities

- Data and ML use Python, NumPy, Pandas, scikit-learn, XGBoost, SciPy and Joblib. Day 1 uses Python's standard library for ingestion.
- Monitoring uses PSI, KS and categorical distribution tests with sample-size and effect-size gates. Evidently supports reporting where compatible.
- MLflow tracks experiments and registers versions. SQLite stores lifecycle, replay and monitoring events. FastAPI, Pydantic and Uvicorn expose validated endpoints and job status.
- React, TypeScript, Vite, Recharts, Lucide and local Inter Variable assets provide the dashboard. Pytest, Ruff, GitHub Actions and Docker Compose support verification and packaging.

The data flow runs from official download to schema checks and chronological partitions. Training fits the initial model and preprocessing on training data, tunes thresholds from chronological out-of-fold training scores, compares candidates on initial validation, and registers artifacts. Replay predicts before receiving labels. Monitoring classifies changes and evaluates retraining eligibility. Candidate validation drives promotion or rejection and monitoring continues. See [architecture](ARCHITECTURE.md).

## Evaluation

Track accuracy, precision, recall, F1, ROC-AUC, average precision, confusion matrices, latency, training time and artifact size. Select for imbalance-aware metrics using chronological validation. Compare a fixed original champion against the adaptive system on equivalent prequential streams, including drift outcomes, measurable false alarms and delay, recovery, job outcomes and overhead. Freeze decisions before final holdout evaluation. Report unsuccessful scenarios and measured results.

## Assumptions and deliverables

Documented source order substitutes for dates. Scheduled contact and economic data require availability verification before any production use. The historical dataset lacks entity IDs and may include repeated contacts. Replay, controlled drift and delayed labels represent demonstration scenarios.

Final deliverables include reproducible source and tests, API and dashboard, registry and lifecycle records, Docker Compose and CI, static-versus-adaptive results, documented limitations, screenshot/demo materials and portfolio notes. The local repository can be published to GitHub after authorization.
