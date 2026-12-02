# Day 8 portfolio deployment report

The [ModelGuard AI public demo](https://modelguard-ai-demo.onrender.com) is deployed on Render as a static site. The reported deployment commit is `01de816`. Anonymous Chrome verified all seven public routes, direct navigation and refreshes, desktop and mobile layout, historical playback, drift feature exploration, benchmark values and recorded SHAP selection. Network monitoring observed only same-origin static requests, with no API calls, localhost dependencies or write requests. [Source repository](https://github.com/Aashrith16/modelguard-ai-platform)

## Architecture and evidence

The separate Vite `public-demo` mode swaps the live API provider for a versioned static bundle. Both builds share the dashboard shell, palette, typography, navigation, tables and charts. The normal production build continues using the local FastAPI stack and excludes the demo data.

Publication data came from read-only requests to a dashboard attached to copies of the historical Windows tracking and monitoring databases, the existing benchmark aggregate endpoint, and the saved Day 4.1 SHAP report. The export was allowlisted and contains eight development run recordings, historical registry details, two early challenger outcomes, shadow sessions, pooled and cohort-level benchmark metrics, and six SHAP explanations with feature input values removed. No final holdout, raw customer records, executable model artifacts, SQLite files, user paths, private backup references or credentials were bundled.

Day 4 retains pooled F1 0.2180 static and 0.2441 adaptive, AP 0.1412 and 0.1960, and improvement in two of thirteen post-switch cohorts. Day 7 retains 4,119 frozen and 4,114 matched valid observations. Frozen v1 scored ROC-AUC 0.4980 and F1 0.6187 against always-positive F1 0.6295. The matched replay had no adaptive gain or promotions. The local registry, model thresholds, promotion gates and historical outcomes were preserved.

## Seven pages

- **Overview** reuses the performance history, registry and events components with historical labels and distinct Day 4 and Day 7 sections.
- **Live Monitor** plays recorded aggregate batches with start, pause, stop, speed, batch navigation, and model and measurement filters. Manual scoring is a local feature.
- **Drift Intelligence** displays recorded synthetic controls and natural data with feature, batch, distribution and contributor views.
- **Model Registry** shows the historical Windows registry, allows inspection and comparison, and leaves rollback to the local application.
- **Retraining** presents real eligibility summaries, candidate outcomes, comparisons and shadow metrics. It cannot create jobs or promote.
- **Explainable AI** uses recorded signed local contributions and global SHAP rankings. Visitors can select examples. Arbitrary inference remains local.
- **System Health** presents static availability, hosted CI links and recorded events, with historical local test results identified separately.

## Verification

Windows passed 64 Python tests. Ruff lint and formatting, TypeScript, ESLint, and both production builds passed. All three existing native Playwright workflows passed on an isolated Windows backend. The static Chrome smoke exercised all seven routes, direct navigation and refresh, playback, benchmark values, drift feature selection, read-only administrative controls, SHAP example selection and mobile layout. Its network guard observed no API calls, external requests or write methods. Updated local screenshots are under `artifacts/day08/screenshots/`. The existing Docker API passed live inference and SHAP smoke checks.

On `01de816`, [repository checks](https://github.com/Aashrith16/modelguard-ai-platform/actions/runs/46863400057) and [container integration](https://github.com/Aashrith16/modelguard-ai-platform/actions/runs/46863398958) passed. The closure changes only documentation and the repository's About link. [Current hosted runs](https://github.com/Aashrith16/modelguard-ai-platform/actions)

## Hosting configuration

`render.yaml` defines one static site with root `frontend`, build command `npm ci && npm run build:demo`, publish directory `dist-demo`, Node 24.19.0 and an SPA rewrite. The configured security policy denies connections, form submissions and embedding. The unrestricted FastAPI backend and live model operations remain local. Render Static Sites use free included bandwidth and pipeline minutes when used in a free workspace. Closure created no hosting resources. [Deployment steps](PUBLIC_DEMO_GUIDE.md) · [Render static hosting](https://render.com/docs/static-sites)
