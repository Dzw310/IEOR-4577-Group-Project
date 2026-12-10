# Independent chart cards — focused browser verification

Browser-only API fixtures against the locally served production frontend. Layout changes were held in test memory; `/api/runs` submissions were intercepted and rejected before any real model request. This does not claim live authentication, database persistence, backend authorization, market/provider or model verification.

Four separate sibling chart widgets, each with one drag handle; parent charts contain no appended child chart. Drawdown has three path segments for two null gaps.

Right-click Ask AI and real pointer drag to advisor each submit only the chosen derived artifact ID, exact snapshot and revision. All four POST /runs requests were fulfilled locally with 409 before any real run.

Pointer sorting moves Correlation independently of Risk; keyboard actions move Drawdown independently of Backtest. Both order changes survive reload using intercepted GET dashboard / PUT layout state. No database writes occurred.

Four browser-only artifact_ready events verify SSE replacement: fresh actual Risk/Backtest removes its stale actual child, retains target/proposal children with their original snapshots, and later child events restore the actual cards with replacement snapshots. No EventSource request, model reply, or agent progress was sent to a server.

Legacy fixture without a saved matrix renders Risk normally and omits Correlation, even with its old layout entry present; no additional API request was made.

At 390x844 the matrix scrolls horizontally inside its keyboard-focusable region without document overflow. Right-click Ask AI opens the mobile advisor with Drawdown attached. Reduced motion leaves drag-ghost rotation at zero.

See `evidence.json` for captured references, fixture layout writes, requests and screenshot links.
