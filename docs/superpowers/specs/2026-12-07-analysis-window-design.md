# Analysis window

The user approved a persistent `1Y / 3Y / 5Y` historical-analysis selector that recomputes metrics rather than cropping a chart. This is a workspace preference, separate from the investor's investment horizon. It never changes quantities, cash, accepted allocation weights or investment answers.

## Approach

Use a shared dashboard selector, defaulting to `3Y`. Retrieve the selected historical window through existing MCP, then invoke deterministic Quant through the existing A2A transport for each eligible Actual, Target and Proposal allocation. Commit all successful results and the preference together. A display-only crop would leave risk/correlation and performance statistics inconsistent with the selected period; separate per-card analysis windows would make side-by-side comparisons harder. The user approved the shared recalculation approach.

Freeze actual invested weights from saved complete valuation when available, otherwise value quantities from the requested market snapshot. Accepted target and valid proposal weights remain exact. Use the accepted profile context when computing a historical accepted target. Preserve immutable old artifacts for existing Ask AI references; new artifacts include their exact window, weights, allocation identity and source snapshot. The future scenario horizon remains 63 sessions; its historical calibration sample follows the selected window.

## UI contract

- Existing English dark finance workbench, teal segmented buttons beside the portfolio-state tabs. Use shared button/motion primitives, typography, borders and focus states.
- Primary action: choose `1Y`, `3Y` or `5Y`. Clearly identify the group as `Analysis window`; no explanatory subtitle.
- At 1440×900, keep the controls compact in the existing toolbar. At 390×844, wrap without page overflow or hiding controls.
- While pending: retain the previous selection and complete chart set; show compact computation feedback and prevent duplicate choices. Failure: keep the previous successful result and offer Retry. Success: replace the complete chart set and saved selection together.
- Empty portfolio: save the preference without inventing charts or market requests. Partial data retains the numerical engine's coverage behavior; insufficient data fails without relabeling old charts. Authentication/CSRF boundaries stay unchanged.
- Older in-flight responses or advisor SSE must not replace the currently selected window. New Ask AI references resolve to the selected window's immutable data.

## Backend contract

`Dashboard.analysis_window = {years:1|3|5,version:number}` defaults to 3/0. A small account-owned preference table avoids altering old account columns. `POST /api/analysis/window` accepts `{years,expected_version,expected_holdings_version,expected_profile_version,expected_portfolio_version}` and returns Dashboard. New metadata includes `analysis_window:{years,version,start,end}`, `analysis_weights`, and allocation identity where applicable.

Use calendar-year subtraction, clamping leap-day anniversaries. Snapshot the account and release database transactions before network work. Commit under the account lock only if preference version, generation, holdings/profile/portfolio versions and proposal identity still match. Preserve old results on failure; distinguish MCP invocation, cache and upstream facts in audit storage. No model, fake run/message, new dependency, cloud provisioning or order execution.

New advisor analyses and demo warm-up must use the saved preference. Accepted-target recovery must select the current window, avoiding duplicate historical sets or old-window resurrection. All existing actual/target/proposal, valuation, context and reset boundaries remain in effect.
