# Holdings valuation verification

The save endpoint previously cleared valuation but the browser only reloaded account state. Missing prices now trigger a separate authenticated MCP valuation request. Explicit refresh/retry uses the same route without starting an advisor run.

## Automated checks

- Python suite: **194 passed**, including 16 valuation cases covering arithmetic, batching, malformed/missing quotes, failure preservation, authentication/CSRF, account ownership and stale version/generation results.
- Deployment checks: **18 passed**, including API-to-MCP configuration for Compose and GKE manifests.
- Ruff and production frontend build passed; Docker Compose rebuilt successfully with persistent volumes retained.
- Independent code review found no blocking issue.

## Browser checks

Five scenarios passed using intercepted API fixtures: initial automatic lookup and save-triggered lookup, failure/retry without looping, cash-only behavior, late old response after a new save, and mobile table containment. There were no model-run requests or unexpected API calls. Desktop and mobile screenshots were visually inspected.

The fixture prices in `evidence.json` and screenshots are synthetic. These browser tests do not authenticate as the real user, call MCP or modify real accounts. See `README.md` in this directory for browser-only evidence.

## Real local integration

In the rebuilt API container, the new valuation service ran for the existing matching saved account through the genuine market MCP transport. Price, Value, Account weight and account total were checked against the retrieved quote and persisted. The operation preserved quantity, cash, preferences, business versions, targets/proposals, layout and analysis/chat counts. No synthetic login session or model run was created.

The preceding quote query reached the upstream provider successfully. The valuation operation then used that provider cache through a new MCP invocation; it did **not** make another upstream request. Its audit records distinguish both facts. Detailed account values remain in ignored local verification output rather than this report.

The provider supplies the latest available Close, not a guaranteed real-time tick. Its existing fallback may return an older stored snapshot when upstream is unavailable; original quote dates and cache provenance remain attached. UI `Ready` describes complete valuation coverage. Actual authenticated user-browser rendering and live GKE/OKX checks are outside this verification.
