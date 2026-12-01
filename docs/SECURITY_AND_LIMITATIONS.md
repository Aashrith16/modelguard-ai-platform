# Security and limitations

Compose publishes only loopback ports. The backend runs as an unprivileged user and Nginx serves static assets as an unprivileged user. Vite and Nginx use same-origin API requests. The API's explicit write-origin allowlist can be configured via `MODELGUARD_ORIGINS`, a comma-delimited list. This protects the local browser deployment against unlisted cross-origin writes. A local client without an Origin header can still operate the API.

Treat the named volume and its MLflow artifacts as trusted. Python model deserialization can execute code from model artifacts, so restrict write access to the volume. Public deployment would require authentication, authorization, TLS, rate limits, audit logging and a review of resource limits. SQLite with a single API worker is intended for a single local instance. Background work and health reporting remain local to that instance.

Use `pip-audit -r runtime-requirements.txt` and `npm audit` from the frontend directory. See the [execution report](DAY_06_REPORT.md) for the observed results and unresolved advisories, including scope and verification limits.
