# Obsidian Emerald Chrome Edition

Use CSS tokens for the three approved colour families. Obsidian Black `#08080A` anchors the shell, sidebar and surfaces. Chrome Silver `#C0C0C0` serves typography, borders, icons and neutral chart marks. Emerald Green `#34D399` indicates active navigation, positive operational states, primary actions and chart highlights. Use opacity variants and neutral shades derived from these tokens. Blue, purple, orange, yellow and red accents and multicolour gradients are prohibited.

Use packaged or locally hosted Inter Variable with CSS `"Inter", Arial, sans-serif`. Page titles use 28–32 px at 600, section headings 18–22 px at 600, metrics 28–36 px at 600, body 14–16 px at 400, sidebar 13–14 px at 500 and supporting labels 12–13 px. Use consistent line heights and tabular numerals for metrics.

Use a desktop-first responsive shell with generous spacing, clear hierarchy and a fixed or collapsible sidebar. Include the ModelGuard AI logo, consistent Lucide icon sizes and actual service availability in its footer. Cards use translucent Obsidian surfaces, restrained frosted glass, subdued metallic borders, minimal shadows and consistent radii. Keep transitions subtle. Avoid heavy blur, neon glow, decorative illustrations and animations.

Charts use quiet neutral gridlines, silver context series and emerald highlights. Use labels, line patterns, icon shapes and border styles to distinguish warnings and failures. Support keyboard controls, visible focus, sufficient contrast, reduced motion and text alternatives for important charts. Every page needs accessible navigation, responsive layout, a loading state, an empty state, actionable errors and actual API values.

1. **Overview.** F1, prediction count, champion version, availability, performance trends with drift and promotion markers, lifecycle events and champion–challenger comparison.
2. **Live Monitor.** Incoming records, scores, original classes, latency, quality failures, processing statistics, replay progress, delayed labels and start/stop, speed and scenario controls. Show opt-in selective decisions including explicit abstention, with ambiguity and calibration status.
3. **Drift Intelligence.** Numerical and categorical statistics, reference and incoming distributions, affected features, thresholds, quality alerts and history. Show bin or category contributors, version-matched model relevance and label availability. Identify synthetic scenarios.
4. **Model Registry.** Active, archived and rejected versions, metrics, metadata, lineage and history. Require explicit confirmation for rollback.
5. **Retraining.** Eligibility, trigger reasons, actual job stages, cooldown, manual trigger, comparisons, shadow deployment status, matched label coverage, validation decisions, history and failure details.
6. **Explainable AI.** On-demand local SHAP contributions, global importance, version comparison, actual output scale and representative sample size.
7. **System Health.** Measured availability across API, SQLite, MLflow, registry, prediction, monitoring and retraining. Display runtime, errors, API latency and resource metrics where available.

The Day 5 reference guided the sidebar, four Overview metrics, wide trend panel, lifecycle column and paired activity and registry panels. The dashboard uses stored cohort points and actual annotations. Native controls and chart series follow the same three families. Local screenshots are in `reports/generated/day05/screenshots/`.
