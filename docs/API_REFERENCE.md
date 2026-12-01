# Local API reference

FastAPI exposes the machine-readable contract at `/openapi.json` and interactive Swagger at `/docs`. The validated prediction schemas require the ten conservative feature inputs and reject extra columns, including duration and the target. Batch prediction accepts at most 200 records. Paged routes accept offset and a maximum limit of 200. State changes are local and explicit.

- **Service and overview** use `GET /health`, `GET /api/overview`, `GET /api/system/health`, and `GET /api/events`.
- **Prediction and monitoring** use `POST /api/predict`, `POST /api/predict/batch`, `GET /api/predictions?run=...`, `GET /api/monitoring/metrics`, and `GET /api/monitoring/history?run=...`. Predictions optionally filter by batch or version.
- **Replay** uses `GET /api/simulation/{status,runs,scenarios}` and `POST /api/simulation/{start,stop}`. Start accepts scenario, batch size, inter-batch pause and explicit adaptive opt-in.
- **Drift** uses `GET /api/drift/{status,features,history,diagnostics}` and `GET /api/drift/distributions/{feature}`. Drill-down uses a selected run and batch. Diagnostics optionally accept an as-of sequence.
- **Registry** uses `GET /api/models`, `GET /api/models/active`, `GET /api/models/{version}`, `GET /api/models/{version}/metrics`, and `POST /api/models/{version}/rollback`. Rollback requires an approved version, reason and literal confirmation.
- **Retraining** uses `GET /api/retraining/{eligibility,jobs,comparisons}`, `GET /api/retraining/jobs/{job_id}` and `POST /api/retraining/trigger`. Trigger requires the current eligible batch from an adaptive run. It uses the existing cohort and promotion gates.
- **Shadow** uses `GET /api/shadow/{sessions,status,metrics}` and `POST /api/shadow/{start,cancel}`. Diagnostic start accepts an archived compatible version with prospective metadata. It never changes the serving alias. Cancellation stops the local worker or a specified session.
- **Explanations** use `GET /api/explanations/models`, `GET /api/explanations/global?version=...` and `POST /api/explanations/local`. Local requests take a version and validated feature record. Global returns the saved report when available.
- **Uncertainty** uses `GET /api/uncertainty/{policy,metrics,risk-coverage,calibration}` and `POST /api/uncertainty/evaluate`. The evaluation preserves the original class alongside the separate opt-in policy decision.
- **Experiments** use `GET /api/experiments` and `GET /api/experiments/comparison`. The latter loads the saved Day 4 cohort comparison and calculates pooled results from the same stored predictions.

Accepted background changes return 202 and a local operation ID. Busy workers, disallowed shadow versions and unapproved rollback targets return 409. Request validation returns 422. Missing details return 404 where a singular resource is requested. Unavailable services return sanitized 503 responses. The dashboard treats unavailable metrics and pending labels explicitly.
