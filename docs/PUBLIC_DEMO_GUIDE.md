# Public portfolio demo

ModelGuard AI has two builds. The default Vite build keeps the existing FastAPI workflow. The `public-demo` build uses the same React shell, navigation and charts with a read-only data provider. It has no Python web service and makes no backend requests. [Full source](https://github.com/Aashrith16/modelguard-ai-platform)

## Explore the demo

- **Overview** presents recorded replay, lifecycle history, Day 4 development metrics and the Day 7 final benchmark.
- **Live Monitor** plays recorded batches at selectable speeds. Choose a scenario or batch and filter aggregate predictions by version or released measurement. Manual uncertainty scoring requires Docker.
- **Drift Intelligence** compares recorded stable, natural, gradual, sudden, categorical, quality and delayed-label runs. Synthetic controls and natural observations keep their original labels.
- **Model Registry** compares historical Windows versions. The displayed champion is a recorded alias. Rollback is available locally.
- **Retraining** shows recorded eligibility summaries, original gate outcomes and shadow evidence. The demo cannot start jobs, promote models or create shadow sessions.
- **Explainable AI** compares recorded global SHAP importance and six selectable examples from development. The signed contributions, score and base are retained. Original individual feature values and arbitrary manual inputs are omitted.
- **System Health** reports successful loading of the static demo and links hosted tests and historical local verification.

The versioned evidence bundle projects aggregates from copied historical Windows monitoring and registry data. It includes the existing Day 4 and Day 7 aggregate artifact and the Day 4.1 SHAP report with original inputs withheld. The exporter queries read-only development endpoints. Do not regenerate it against the final holdout. [Evaluation and limitations](FINAL_BENCHMARK_REPORT.md)

## Build and verify locally

From `frontend`, run:

```powershell
npm ci
npm run build:demo
npx vite preview --outDir dist-demo --port 15180 --strictPort
```

From another frontend shell, run `node tests/public-demo-smoke.mjs` with Playwright Chromium installed or standard Chrome on Windows. To test a hosted deployment, set `MODELGUARD_DEMO_URL` to its actual HTTPS origin. [Native installation](FRESH_INSTALL.md) · [Docker installation](DOCKER_SETUP.md)

## Deploy with Render

1. Sign in to the [Render Dashboard](https://dashboard.render.com/) using your own account.
2. Choose **New → Blueprint** and connect the GitHub repository `Aashrith16/modelguard-ai-platform`. Select branch `main` and the repository-root `render.yaml`.
3. Review the plan. The blueprint should create one **Static Site** named `modelguard-ai-demo`. Use an account/workspace with free included usage and confirm there are no paid resources.
4. Alternatively choose **New → Static Site**. Set **Root Directory** to `frontend`, **Build Command** to `npm ci && npm run build:demo`, **Publish Directory** to `dist-demo`, and `NODE_VERSION` to `24.19.0`. Add the **Rewrite** `/*` → `/index.html` and the response headers from `render.yaml`.
5. Deploy, copy the actual HTTPS URL from Render, and verify it in an anonymous browser. Run the smoke test against that URL before adding it to the README or resume guide.

The static build requires no application credentials. Render static hosting uses the workspace's included bandwidth and pipeline minutes. [Render Static Sites](https://render.com/docs/static-sites) · [Blueprint reference](https://render.com/docs/blueprint-spec) · [SPA rewrites](https://render.com/docs/redirects-rewrites)
