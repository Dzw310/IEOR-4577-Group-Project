# Target Chart Persistence Implementation Plan

> **For agentic workers:** Root owns the store fix and regression tests; native collaborators review identity boundaries and isolated browser behavior. Leave changes local.

**Goal:** Editing actual holdings preserves the accepted target's existing analysis charts and restores their visibility for accounts already affected.

**Architecture:** Resolve immutable target artifacts using owner, target version/source run and account generation. Use this resolver when retaining artifacts on holdings save and when reading dashboard state. Do not regenerate charts, reinterpret actual holdings as target, or start model/provider calls.

**Tech Stack:** Existing Python/SQLAlchemy store, React rendering and Docker.

**Design:** Accepted target weights are independent from actual holdings. Current code clears all artifact references on holdings saves, although original target records remain intact. Selective retention fixes future saves; read-time recovery repairs existing views without changing user account inputs or stored chart data. Re-running an analysis would be unnecessary and currently evaluates actual holdings rather than restoring accepted target charts.

## Constraints and review focus

- Preserve immutable chart IDs, numerical data, snapshots, accepted weights, and independently resolvable Drawdown/Correlation views.
- Never recover another owner, a superseded target, wrong source run, or prior account generation.
- Accepted charts keep acceptance-time profile/holdings context; current input versions do not change their fixed target allocation.
- Actual and draft analysis still invalidate after actual holdings change. No broad history resurrection, migration, dependencies, model run or account reset.
- A late pre-edit Review must not replace current charts or remove the target.

## Tasks

- [x] Add failing tests covering preservation, read-only recovery, identity exclusion, new target replacement, late worker completion and Ask AI references.
- [x] Implement the shared target resolver and selective retention; run affected/full Python tests and Ruff.
- [x] Run an isolated browser save/Target regression and visually inspect its screenshot.
- [x] Rebuild Docker, verify the existing account reads all five target charts unchanged without any user-data mutation, and document results.

## Results

203 Python tests passed, including nine new persistence/recovery cases; Ruff and diff checks passed. Independent review found no blocking issue. Docker rebuilt with existing volumes retained. Isolated desktop browser checks verified saved Target rendering, exact Drawdown/Correlation references for context-menu and drag-to-advisor actions, and independent layout persistence. See `reports/target-chart-persistence/` for fixture evidence.

Read-only calls in the rebuilt API container verified that the existing affected account now returns performance, scenario, risk, drawdown and correlation. All three saved parent payloads and the correlation matrix were unchanged; all five artifact references resolve. Account fields and saved chart history remained identical. No model/provider request or synthetic login session was used. This verifies actual server state; browser screenshots use isolated fixtures, not the user's authenticated session.
