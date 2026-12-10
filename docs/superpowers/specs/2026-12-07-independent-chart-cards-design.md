# Independent analytical chart cards

The user approved splitting Backtest, Drawdown, Risk contribution and Correlation
matrix into independently sortable, persistent, Ask AI-enabled cards. Retain the
English dark financial workspace, existing gestures and exact numerical context.

## Approach

Use server-derived, independently addressed chart views over the existing
immutable saved artifacts. This preserves old records, their identifiers and
their provenance without a database migration or another model/market request.
Pure frontend wrappers would still send the wrong parent context. Persisting a
second copy of all historical artifacts would add migration and duplication that
are unnecessary for this change.

- Backtest and risk contribution keep their existing widget identities.
- `drawdown` and `correlation` become separate widget identities, titles, drag
  handles, context menus and layout entries across actual/target/proposal views.
- Derived artifact IDs are `<parent-id>:drawdown:v1` and
  `<parent-id>:correlation:v1`. Their snapshot, revision, portfolio state, source
  and input versions remain tied to the parent; `source_artifact_id` identifies it.
- Backend drawdown is value / running historical peak - 1 using the persisted
  portfolio series and matching dates. Missing/invalid points remain unavailable.
- Correlation uses the saved matrix unchanged; absence in an older artifact does
  not justify fabricated values or an automatic data fetch.
- Derived references resolve only through owned parent records and validated
  snapshot/revision. They send their own data and method to AI. They are included
  in dashboard reads and completion SSE events.
- Old saved ordering keeps its existing relative order; new widgets are placed
  beside their parent by default, then persist independently after user sorting.
- Backtest retains its benchmark controls and performance metrics. Scenario,
  holdings and allocation behavior stay intact. No extra explanatory subtitles.

## Verification contract

Inspect 1440x900 and 390x844. Exercise independent mouse/keyboard sorting,
refresh persistence, right-click and chat drops, narrow correlation tables,
existing records without a matrix, missing drawdown points and reduced motion.
Verify backend data equality, ownership, forged/stale references, SSE and target
promotion. Test fixtures are isolated from user accounts; no paid model call is
needed to verify the exact advisor input.
