# Analysis window browser verification

All API traffic is intercepted. Dates, metrics, matrix values and account state are synthetic response fixtures. No real account, MCP or model calls occur.

These captures record the analysis-window verification before the later removal of chart metadata captions and the temporary hiding of Connections. Those UI elements are no longer shown in the current build.

- PASS: legacy-default-atomic-recompute-all-scopes-persistence-context
- PASS: failure-keeps-window-and-keyboard-retry
- PASS: conflict-reloads-newer-server-window
- PASS: late-window-response-cannot-replace-edited-holdings
- PASS: late-sse-from-other-window-or-version-is-ignored
- PASS: empty-portfolio-saves-preference-without-inventing-charts
- PASS: expired-session-returns-to-sign-in
- PASS: mobile-control-fit-and-reduced-motion

Backend tests verify actual recomputation separately. See `evidence.json` and screenshots for frontend evidence.
