# Holdings valuation browser verification

All API routes were intercepted. The $200/$250 prices are synthetic test fixtures, not live market data. No real account mutations, MCP requests, or model runs occurred.

These captures record the holdings-valuation verification before the later removal of chart metadata captions and the temporary hiding of Connections. Those UI elements are no longer shown in the current build.

- PASS: initial-load-and-save
- PASS: failure-and-keyboard-retry
- PASS: cash-only-no-market-request
- PASS: late-version-1-response-does-not-overwrite-version-2
- PASS: mobile-contained-table

See `evidence.json` for requests, assertions and rendered screenshots.
