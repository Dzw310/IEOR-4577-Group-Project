# Analysis window verification

The shared `1Y / 3Y / 5Y` control changes the historical sample and recalculates available allocations through MCP and Quant A2A. It stores a workspace preference independently of investment answers. Publication is atomic; failed or stale requests retain the last successful window and charts.

## Automated and rendered checks

- **222 Python tests passed**, including 17 new window tests and parameterized worker checks for 1Y/3Y/5Y. Tests cover true numerical recomputation, frozen weights, all three portfolio states, original target profile, recalculated proposal acceptance, exact chart references, incomplete results, provider failure, ownership/CSRF, strict input, concurrent edits/reset, and late worker events.
- **18 deployment tests passed**, including API-to-Quant configuration in Compose/GKE.
- Ruff, frontend production build, Docker build/start and independent review passed. Existing persistent volumes were retained.
- **Eight isolated browser scenarios passed**, including pending/atomic replacement, persisted selection, retry, conflict reload, stale replies/SSE, empty portfolio, expired session, keyboard interaction and mobile/reduced-motion behavior.
- Desktop 1440×900 and mobile 390×844 screenshots were visually inspected; the frontend evidence checker passed.

Browser API responses, dates and numbers in `evidence.json` and screenshots are explicitly synthetic fixtures. They establish frontend behavior, not live numerical correctness or authenticated access to the user's account. See the adjacent browser-only README for those checks.

## Real local integration

The rebuilt API container invoked the new service against the existing account using genuine market MCP and Quant A2A. It calculated both Actual and Target scopes at 1Y, 5Y, then restored the original 3Y selection. No model requests or synthetic login sessions were involved.

| Window | Price observations | Return observations |
| --- | ---: | ---: |
| 1Y | 251 | 250 |
| 5Y | 1,255 | 1,254 |
| 3Y, restored | 752 | 751 |

Performance metrics and target correlation coefficients changed with the selected historical sample. Allocation weights, quantities, cash, investment answers, business versions, target/proposal and chat/model-run history stayed unchanged. Old artifact payloads retained identical structured values; every newly displayed parent/derived chart resolved through the owned artifact reader.

All three market requests in this verification reached upstream successfully; six Quant A2A completions were recorded. Later requests may legitimately use provider cache. Detailed account-specific metrics and operation evidence are kept in ignored local verification output. Real Proposal behavior was covered with isolated backend/browser tests because the saved account had no current proposal.

The forward scenario length remains 63 sessions; only its historical calibration sample changes. A failed data/Quant request keeps the previous complete result and offers Retry. Actual GKE deployment and the user's authenticated browser session are outside this verification.
