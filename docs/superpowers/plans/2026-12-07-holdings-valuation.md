# Automatic Holdings Valuation Implementation Plan

> **For agentic workers:** Use native collaboration for this authorized bug fix. Backend and frontend have separate ownership; root verifies the combined implementation.

**Goal:** Saved holdings automatically receive Price, Value and Account weight without starting an AI analysis.

**Architecture:** A session/CSRF-protected POST `/api/holdings/refresh` retrieves quotes through the existing market MCP and commits only to the same holdings version and account generation. The frontend requests this once when loaded holdings lack prices and exposes explicit retry/refresh. Existing pricing data remains authoritative; no invented prices or model calls.

**Tech Stack:** Existing FastAPI, SQLAlchemy, MCP, React/TypeScript and Docker; no new dependencies or schema migration.

**Design:** The previous save endpoint correctly stores symbols/quantities but clears valuation and never fetches it. A dedicated valuation operation repairs that flow; running a complete advisor review for prices would add unnecessary model work. Keep PUT holdings behavior and versioning separate from quote refresh.

## Contract and constraints

- POST body: `{expected_holdings_version: number, refresh?: boolean}`. Use the authenticated account; reject an already stale version before querying. Automatic calls use cache policy, explicit refresh may request upstream.
- Read holdings and generation, release DB transaction, then call `market_get_prices` with up to 24 owned symbols per batch and a 90-day lookback. No cash, quantity or preference data goes to the market provider.
- Require finite positive prices and per-symbol dates, keep source/snapshot/cache metadata, and reject malformed or incomplete data without wiping saved holdings or previous quotes.
- Commit under the account lock after checking holdings version and generation. Compute `value = quantity * price`; account weights use invested value plus cash. Preserve holdings/profile versions, quantities, cash, target/proposal, analysis records and messages. Avoid replacing a newer quote with an older one.
- Persist truthful MCP audit metadata using existing version records; no artificial AI activity or conversation run.
- Frontend automatically refreshes missing valuation once per holdings version, including after saving and on initial load. Show a compact updating status, retain latest user edits during late responses, and expose a retry after failures without retry loops. Pure-cash accounts need no quote call.
- UI stays English with current design; no provider-brand labels or explanatory subtitles.

## Tasks

- [x] Backend: implement valuation orchestration and version-fenced persistence; add API/store tests for successful computation, batching, ownership/CSRF, empty holdings, failures and stale writes.
- [x] Frontend: connect automatic valuation after load/save and explicit refresh, loading feedback and retry; verify no extra AI run and no repeated automatic calls after failure.
- [x] Integration: run affected/full checks and production build, review changes, rebuild Docker, inspect desktop/mobile behavior with isolated browser fixtures.
- [x] Runtime: use the user's saved AAPL holding to verify real MCP valuation without changing quantities/cash or starting a model run; report any provider failure honestly. Leave changes local.

## Verification

194 Python tests passed, including 16 valuation tests; 18 deployment tests passed. Ruff and production frontend/Docker builds passed. Independent review found no blocking issue. Five isolated browser scenarios passed at desktop/mobile sizes; screenshots were visually inspected. Real API-container valuation used the genuine MCP transport and the provider cache created by the preceding successful upstream query. The existing holding now has Price, Value and Account weight; quantity, cash, preferences, business versions and analysis/chat records stayed unchanged. No model run was started. See `reports/holdings-valuation/verification.md` for boundaries.
