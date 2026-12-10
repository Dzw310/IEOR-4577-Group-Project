# Local runtime and backend verification

Verified on 2026-12-07 after rebuilding the local Docker Compose application.

- Full Python suite after the correlation numeric-count fix: **178 passed**. Three pre-existing A2A/SQLAlchemy warnings remain.
- Ruff (`src tests`), TypeScript/Vite production build, and whitespace checks passed.
- Independent code review found no outstanding blocking issue. Parent SSE updates now invalidate only their own state's previous derived card before receiving replacements.
- Docker: all nine configured health checks passed; the worker was running. `/`, `/healthz`, `/api/health` and the Keycloak discovery endpoint returned HTTP 200.
- A private before/after hash of account rows was unchanged across the rebuild. Accounts, holdings, preferences, targets and saved layout state were preserved.
- Read-only expansion of existing persisted artifacts produced 25 Drawdown views from 25 backtests. **Correction:** one saved Proposal risk record already contained an 8×8 matrix with `observations: 750.0`; the initial check incorrectly conflated a rejected matrix with an absent one. The other 24 risk records lack matrices. The strict Python `int` check was fixed to accept finite, nonnegative, integer-valued JSON numbers while preserving the saved matrix unchanged. This existing Proposal does not require regeneration.

## Correlation numeric-count regression

The user reported the missing matrix after the first delivery. The actual A2A path uses Protobuf `Value`, which decodes JSON numeric counts such as `750` as `750.0`. The initial fixtures used Python integers and missed this incompatibility. Before the fix, three new regressions failed: `0.0`, `750.0`, and a full artifact result passed through the real `data_part`/`part_data` serializer. All now pass, including persisted dashboard, SSE and advisor-reference resolution. Invalid fractional, negative, boolean, nonfinite and nonnumeric counts remain rejected.

After rebuilding, a read-only check inside the running API confirmed that the existing Proposal now returns its 8×8 Correlation widget, `750.0` observations, an unchanged matrix and a matching resolvable reference; its layout includes `correlation`. A fresh capture from the user's authenticated browser was not available: the native browser connection was unavailable and the saved QA session returned HTTP 401. Earlier isolated browser-rendering evidence remains separate from this real stored-data check.

Backend tests cover numerical gaps, unchanged matrix precision, source metadata, owned references, forged/stale reference rejection, dashboard/SSE agreement, legacy layout insertion, independent saved order and proposal-to-target promotion. The advisor regression inspects the actual model-request payload with a mocked model transport, confirming that it contains only the selected view's data and provenance.

Browser interaction results are recorded separately in `evidence.json` and `README.md`. Browser fixtures never reach the real API; they test the built UI, not live authentication or database writes. This verification made no new market, model, OKX or GCP calls.
