# Continuous integration

`.github/workflows/checks.yml` runs Python quality checks and tests with portable fixtures, frontend dependency installation, TypeScript, ESLint, the production build and Compose validation. Run the complete native Python suite locally with the Day 5 artifacts if available. The API regression suite uses a copy of those artifacts, and the container smoke uses a freshly trained registry instead.

`.github/workflows/container-smoke.yml` is manually dispatched. It builds both images, bootstraps an isolated volume, starts both services, exercises real predictions and SHAP, restarts the backend, verifies persistence and checks seven routes in a browser. Hosted runs require publication and dispatch. Both workflows use a read-only repository token. There is no automatic publication or deployment.

Equivalent checks are listed in [testing and reliability](TESTING_AND_RELIABILITY.md).
