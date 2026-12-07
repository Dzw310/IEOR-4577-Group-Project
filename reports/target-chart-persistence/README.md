# Target chart persistence browser verification

All API calls use isolated fixtures. Quotes, holdings and target charts are synthetic; no real account, MCP or model calls occur.

- PASS: Target weights and four independent chart cards remain present while saved holdings await valuation.
- PASS: Target chart IDs, snapshots and numeric data remain unchanged after fixture valuation.
- PASS: Actual analysis is invalidated; switching back to Target preserves its charts.
- PASS: Drawdown and Correlation each support right-click Ask AI and pointer drag to the advisor, with exact target artifact references.
- PASS: Correlation sorts independently of Risk and layout survives reload in fixture state.
- PASS: No unexpected API requests or browser page errors.

The browser checks the fixed response contract; backend recovery requires separate tests. See `evidence.json` and the captured screenshots.
