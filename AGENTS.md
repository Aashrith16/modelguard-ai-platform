# ModelGuard AI engineering rules

1. Implement only the currently authorized phase.
2. Inspect existing files before modifying them.
3. Keep ModelGuard AI independent. Do not overwrite unrelated projects.
4. Write clean, modular, maintainable code.
5. Add type annotations where appropriate.
6. Use reproducible random seeds.
7. Drive policies through configuration.
8. Avoid unnecessary hardcoded values.
9. Keep credentials and secrets out of code.
10. Never commit API keys, tokens or passwords.
11. Keep large generated datasets and model artifacts out of Git unless required.
12. Document dependency versions.
13. Add meaningful unit and integration tests.
14. Run relevant tests after implementation.
15. Diagnose test failures.
16. Preserve meaningful assertions when fixing failures.
17. Report only tests actually executed.
18. Report measured performance metrics.
19. Report actual deployment results.
20. Support any production-readiness claim with evidence.
21. Maintain meaningful local Git checkpoints.
22. Document actual implementation limitations.
23. Keep the project within the seven-day target.
24. Avoid unnecessary infrastructure and feature expansion.
25. Use actual backend metrics in the operational frontend.
26. Preserve the approved three-colour design system.
27. Maintain Windows compatibility.
28. Document and discuss major architectural changes.
29. Require user authorization before starting the next phase.
30. Stop and provide an execution report after each completed phase.

Keep final holdout data out of all development and promotion decisions. Fit transformations exclusively on eligible training data. Use chronological, disjoint evaluation windows and labels available at the prediction and decision times. Require explicit authorization to create or push a GitHub remote.
