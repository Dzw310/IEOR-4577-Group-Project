# Workbench implementation contract

Status: implementation baseline, 2026-12-02. The owner authorized final review, cleanup and rebuilding. The confirmed product design is in `docs/discovery/`; this contract resolves interface choices for the first working application.

## Scope and defaults

- English-only React/TypeScript workbench, registration before use, editable versioned investment profile, separate account layout, actual/target/proposal, Markdown advisor, real streaming and tool activity.
- Real OpenAI, A2A specialists and MCP->yfinance. Demo identity has invented holdings and real authentication. Never substitute a replayed model response.
- Docker images -> GCP Artifact Registry -> GKE. Keycloak OIDC, PostgreSQL, Redis are implementation choices. First slice stores bounded structured artifacts in PostgreSQL and uploads on a protected PVC, avoiding an extra object-store service until larger exports warrant one.
- Stock universe and supported crypto are configuration data. Long-only, no leverage, USD first. Other currencies or unsupported instruments must produce coverage errors, not implicit conversion. Preferences are user-editable, not inferred defaults.
- Quant baseline: adjusted-price daily rebalanced hypothetical backtest; explicit common-session calendar and coverage; reproducible historical-return resampling scenarios with 10/50/90 sample percentiles, not calibrated predictions. No false account P&L curve. Later model forecasts need separate evaluation.
- Account current value uses quantities and matching unadjusted/latest valuation data. Synthetic trade ledger prices are marked demo; preserved legacy course CSV is an offline test fixture, not a live data source.
- Monthly/quarterly review preferences drive on-visit review reminders. Allocation-drift notices compare fully valued invested assets with the accepted target, excluding cash on both sides, using the user's threshold; partial quotes never become invented zero weights. Manual review execution is supported. Automatic external notifications and order execution are outside this course build.

## Backend modules and commands

Python package `src/riskdesk`. Root owns `config.py`, `store.py`, `api.py`, `auth.py`, `seed.py`, `quant.py`, `profiles.py`, tests and pyproject. Agents worker owns `agents.py`, `worker.py`, `mcp_server.py`, `providers.py`, `agent_client.py` and its focused tests. Frontend owns `apps/web/`. Infrastructure owns `infra/`, root Dockerfile/compose.yaml/.dockerignore and container deployment notes.

- API: `uvicorn riskdesk.api:app --host 0.0.0.0 --port 8000`.
- Worker: `python -m riskdesk.worker`.
- Specialists: `python -m riskdesk.agents planner|research|quant`, default ports 8101/8102/8103.
- MCP: `python -m riskdesk.mcp_server`, port 8200, Streamable HTTP `/mcp`.
- Migration and demo: `python -m riskdesk.seed migrate` then `python -m riskdesk.seed demo`.
- HTTP roles expose health checks without secrets. The web `/healthz` verifies the API/database path; it is not a static nginx success. Initialization jobs and startup ordering establish database prerequisites. These probes do not promise upstream provider availability. Internal HTTP authenticated with configured `INTERNAL_TOKEN`; browser never sees it.

Configuration from `riskdesk.config.settings`: `database_url`, `redis_url`, `internal_token`, `openai_api_key`, `openai_model`, `openai_base_url`, `planner_url`, `research_url`, `quant_url`, `mcp_url`, `data_dir`, `keycloak_url`, `keycloak_public_url`, `keycloak_realm`, `keycloak_client_id`, `keycloak_client_secret`, `app_url`, `session_secret`. Values derive from matching uppercase env vars. No paid model request is required to import/start services.

## Browser API

Same-origin `/api`, cookie session, mutations require `X-CSRF-Token` returned by `/api/me`. Errors: `{detail: string}` with meaningful 400/401/403/409/422/503 status.

- `GET /api/health`: health only.
- `GET /api/auth/login`, `/api/auth/register`: redirect to Keycloak authorization code flow. `/api/auth/callback` validates state, exchanges code server-side and sets HttpOnly session. `POST /api/auth/logout`.
- `GET /api/me` -> `{id,email,name,is_demo,csrf_token}`; 401 means show login.
- `GET /api/questionnaire` -> `{sections:[{id,title,questions:[{id,title,type,options:[{value,label}],required,show_if?}]}]}`. Types `single`, `multi`, `number`, `boolean`. `show_if` is `{field,value}`. Question IDs are flat strings.
- `GET /api/profile` -> `{version,answers:{[question_id]:value},summary:{...},complete,updated_at}`. Unknown answers omitted/null. `PATCH /api/profile` body `{expected_version,answers}` validates allowed answers, creates version, returns same envelope. Summary contains normalized fields for agents.
- `GET /api/dashboard` -> Dashboard below.
- `PUT /api/layout` body `{widget_order:string[]}`; returns same. Never affects profile or runs.
- `PUT /api/holdings` body `{positions:[{symbol,quantity}],cash:number}` replaces manual holdings snapshot, USD. Root validates finite/nonnegative quantities and asset allowlist; event source manual. Actual/draft chart references invalidate, while the accepted target's fixed-allocation charts remain. Dashboard reads also recover accepted target charts if an earlier save cleared their references, matching owner, target version/source run and account generation without rewriting chart history. Demo reset doesn't affect other accounts.
- `POST /api/holdings/refresh` body `{expected_holdings_version:number,refresh?:boolean}` returns the updated Dashboard. Retrieves latest available closing prices through real market MCP, without an advisor/model run. Quotes are applied only while the holdings version and account generation still match; quantities, cash and portfolio preferences remain unchanged. Cache/upstream/snapshot provenance is recorded separately from the Manual/OKX holding source. A failed lookup preserves existing values and allows retry. The browser automatically attempts valuation once per unpriced holdings version, including after save; the refresh control explicitly retries or updates quotes.
- `POST /api/analysis/window` body `{years:1|3|5,expected_version,expected_holdings_version,expected_profile_version,expected_portfolio_version}` returns Dashboard after recomputing every eligible Actual/Target/current Proposal analysis through market MCP and deterministic Quant A2A. The separate workspace preference defaults to `{years:3,version:0}` and advances only after atomic success. The operation freezes allocation weights and preserves business inputs; stale generation/input/proposal/preference state rejects publication. Provider/Quant failure leaves the prior window and charts intact. No model or conversation Run is created; MCP/A2A activity is retained in account version audit. Empty portfolios can save the preference without querying data.
- `POST /api/demo/reset` only demo identity; cancels old tasks and reseeds its workspace with new generation.
- `POST /api/runs` body `{question,context_refs:ContextRef[],attachment_ids:string[],intent?:"auto"|"review"|"generate"|"explain"}` -> `{run_id,status:"queued"}`. Default `auto` uses a bounded semantic route to distinguish snapshot explanations from research or portfolio changes. Explicit button actions may bypass routing. Context/attachment ownership and versions verified. No fake model fallback.
- `GET /api/runs/{id}` -> `{id,status,result?,error?}`.
- `GET /api/runs/{id}/events?after=0` -> SSE with `id: integer`, `event: type`, `data: JSON payload`. Events saved first, server resumes by cursor. Native EventSource cookie auth.
- `POST /api/runs/{id}/cancel` -> `{status:"cancelled"}`.
- `POST /api/proposals/{id}/accept` body `{expected_profile_version,expected_holdings_version}` -> updated target. Reject stale context with 409. Does not change positions/cash.
- `POST /api/uploads` multipart `file` -> `{id,name,url,mime_type}`; PNG/JPEG/WebP only, bounded; no SVG/HTML. Authorized `GET /api/uploads/{id}`.
- `POST /api/transcribe` multipart `file` -> `{text}` from real OpenAI transcription; no sample text. Errors explicit.
- `POST /api/connections/okx` body `{api_key,secret_key,passphrase,region}`; store encrypted server-side, never return secret. `POST /api/connections/okx/sync` -> import balances and available history with coverage, never orders. APIs may return explicit unavailable until validated, not a fake connected state.

## Dashboard and artifacts

- `GET /api/artifacts/{artifact_id}/benchmark?symbol=SPY` returns a display overlay for an owned backtest as `{series:{id,label,values},snapshot_id,source,delivery_source}`. Values use adjusted prices indexed to 100 on the backtest start date. Missing observations remain null on the backtest date grid. The endpoint reuses the backtest price snapshot when it contains the ticker and otherwise requests the original historical window from the market provider. The chart keeps its selected benchmark overlays locally and lets users add and remove each ticker independently.

Dashboard = `{user:{name,email,is_demo},profile_version,holdings_version,portfolio_version,analysis_window:{years:1|3|5,version:number},currency:"USD",cash,valuation_as_of,holdings:Holding[],metrics:Metric[],target:Allocation|null,proposal:Allocation|null,artifacts:Artifact[],layout:{widget_order:string[]},messages:Message[],active_run_id:string|null,connections:[],capabilities:{dictation:boolean,uploads:boolean,okx:boolean},coverage:{status,notes:string[]}}`.

Holding = `{symbol,name,asset_class:"stock"|"etf"|"crypto",sector,quantity,price:number|null,value:number|null,weight:number|null,change_pct:number|null,source,valuation_source?:string,data_as_of}`. `source` preserves the holding origin (for example Manual, Demo or OKX); `valuation_source` identifies the provider of the latest applied price and is absent before market valuation. Missing numeric data is null.

Metric = `{id,label,value:number|null,format:"currency"|"percent"|"number",status}`. Percent is a fraction (0.12 = 12%).

Allocation = `{id,version,state:"target"|"proposal",weights:{[symbol]:fraction},rationale,profile_version,holdings_version,source_run_id?}`.

New analysis artifacts also retain `analysis_window:{years,version,start,end}`, `analysis_weights` and `holdings_version`. Recomputed allocations include `allocation_id`, `allocation_version` and `allocation_source_run_id`; their `run_id` identifies the new numerical operation, not the original acceptance run. Legacy artifacts without window metadata belong to default 3Y/version 0. Target recovery, proposal promotion, dashboard selection and advisor publication respect the selected window; late old-window events cannot replace current charts. Previously attached artifacts remain immutable and resolvable. Dates use calendar-year subtraction with leap-day clamping. Scenario history/metrics use the selected sample; its existing 63-session future horizon is unchanged.

Artifact = `{id,widget_id,title,kind:"line"|"allocation"|"scenario"|"risk"|"correlation",portfolio_state:"actual"|"target"|"proposal",analysis_kind:"valuation"|"backtest"|"scenario"|"risk"|"drawdown"|"correlation",snapshot_id,run_id,revision,profile_version,portfolio_version,source_artifact_id?:string,unit,currency,data_as_of,source,status:"ready"|"partial",method:{name,version,assumptions:string[]},data:{dates?:string[],series?:[{id,label,values:(number|null)[],color?}],rows?:[{symbol,actual,target?,proposal?}],historical_count?:number,performance?:PerformanceMetrics,correlation?:CorrelationMatrix}}`.

`PerformanceMetrics` is included on new backtests. It contains `annualized_return`, `annualized_volatility`, `sharpe_ratio`, `max_drawdown`, `beta` and `sortino_ratio`. Annualized return compounds the observed growth over 252 equity or 365 crypto sessions per year. Volatility uses the sample standard deviation. Sharpe and Sortino annualize the arithmetic mean and assume a 0% risk-free rate and downside target. Sortino uses root mean squared downside across all observations. Beta uses at least 60 pairs of portfolio and SPY returns over matching equity-session intervals, including for crypto-only portfolios.

`CorrelationMatrix` is included on new risk artifacts. It contains `symbols:string[]`, `values:(number|null)[][]` with both axes in symbol order, and `observations:number`. Pearson coefficients use the same common-session asset returns as risk contribution. Undefined ratios and correlations are `null`. Previously saved artifacts may omit both fields.

Observation counts are finite, nonnegative integer-valued JSON numbers. A2A's Protobuf representation can decode `750` as `750.0`; both are valid. View validation preserves the stored matrix and must not require the Python `int` type.

Backtest, Drawdown, Risk contribution and Correlation matrix are independent dashboard widgets. The server expands immutable backtest/risk records into derived views with IDs `<parent-id>:drawdown:v1` and `<parent-id>:correlation:v1`, widget IDs `drawdown` and `correlation`, and `source_artifact_id` pointing to the parent. Drawdown is calculated on the server from the stored portfolio index and running peak; missing or invalid values remain null on the parent's date grid. Correlation copies the saved matrix exactly and is omitted when an older record has no matrix. This read-time expansion does not rewrite historical artifacts or request new prices/models. Completed-run events expose the same derived views. Proposal acceptance derives target views from the promoted target parent and its new identifier.

Each card uses ordinary sorting, right-click Ask AI and drag-to-chat interactions. Its artifact reference resolves to that card's precise data and method, retaining the parent's source, snapshot and version provenance. Derived IDs are resolved only through an owned parent; unknown derivations and mismatched snapshot/revision are rejected before a run is created. Saved layouts support `drawdown` and `correlation` independently; old layouts gain missing child widgets beside their parent while retaining the relative order of existing widgets.

ContextRef = `{kind:"artifact"|"holding"|"allocation"|"metric"|"selection"|"image",id,snapshot_id?:string,revision?:number,text?:string}`. Allocation references carry the selected target/proposal ID and allocation version as `revision`; stale selections are rejected. Image references carry an owned upload ID; the server resolves its actual image bytes for vision, merges it with new attachments and deduplicates IDs. The combined limit is four images. Browser-generated labels are not proof of ownership. Server resolves references from authorized data. Message = `{id,role:"user"|"assistant",content,created_at,context_refs?:ContextRef[],attachment_ids?:string[]}`.

Selections may match either the raw owned message or its canonical CommonMark/GFM visible text, with whitespace normalized. Formatting removal preserves numbers and signs. The worker receives the selected text together with the original surrounding message and source role; arbitrary browser text is not trusted.

For a remote Markdown image, an image reference uses the owned message ID and exact HTTPS image source in `text`. It must be an actual image token in that message, use a public hostname without embedded credentials, and pass the combined four-image limit. The server does not download arbitrary URLs: it forwards the validated source to provider vision. Owned upload references pass stored bytes. Merely referencing a message's text never pretends to have supplied its image pixels. Provider-inaccessible remote images fail explicitly.

Dashboard also includes `notices:[{id,kind:"allocation_drift"|"review_due",title,basis?,data_as_of?,max_drift?,symbols?,changes?,due_at?}]`. Drift and the allocation comparison use invested-asset weights, excluding cash, on both sides; no cash target is inferred. Missing prices or zero invested value produce no drift calculation and unknown actual comparison weights. The preference threshold is in percentage points. Holdings-table weights and account value retain their account-total basis including cash. Review due dates use calendar months from the last completed numerical review, or the account/profile anchor when no such review exists. These notices do not run models, send external messages or execute rebalancing.

Events: `run_started {run_id}`; `agent_status {agent,status,activity}`; `tool_started/tool_completed/tool_failed {agent,tool,arguments?,source?,cache_hit?,data_as_of?,elapsed_ms?,error?}`; `text_delta {delta,source?}`; `artifact_ready {artifact}`; `proposal_ready {proposal}`; `suggestion {text}`; `run_completed {run_id}`; `run_failed {error}`; `run_cancelled {run_id}`. These are application events, not claims about protocol SDK field names. `source=validated_proposal` identifies an exact rendered draft; `source=validated_review` identifies the standard numerical report. Neither is an LLM token stream.

## Worker storage contract

Sync functions in `riskdesk.store` (async services use `asyncio.to_thread` for blocking I/O):

- `claim_run(worker_id: str) -> dict | None`: atomic short transaction, reclaim expired leases, at most configured attempts. Envelope `{id,user_id,question,intent,context_refs,attachments,profile,holdings,cash,target,proposal,holdings_version,portfolio_version,analysis_window,revision,lease_token,history,checkpoint}`. `holdings` is list of Holding; `profile` is profile envelope. Target and current valid proposal are frozen with the request for conversational refinement. All persistent commits require current lease token; visible chart/proposal publication additionally requires the saved analysis-window version to remain current.
- `append_event(run_id: str, event_type: str, payload: dict, lease_token: str | None = None) -> int`: monotonic event ID, owner state and cancellation check when worker token supplied.
- `heartbeat(run_id: str, lease_token: str) -> bool`; false means stop. `is_cancelled(run_id: str, lease_token: str) -> bool`.
- `checkpoint_run(run_id: str, lease_token: str, checkpoint: dict) -> None`: durable stage checkpoint and run manifest. Throws on lost lease/cancel.
- `complete_run(run_id: str, lease_token: str, result: dict) -> None`: save validated artifacts/proposal and final assistant text, append terminal event atomically. Result `{content,artifacts:[],proposal?:Allocation,suggestion?:str,usage?:dict,presentation?:str}`. `presentation=validated_review` identifies the factual standard report. Proposal bound to submitted profile/holdings versions.
- `fail_run(run_id: str, lease_token: str, error: str) -> None`: visible sanitized error, terminal event. Preserve prior ready artifacts.
- `get_user_portfolio(user_id: str) -> dict`: profile/holdings/cash/version for internal MCP portfolio tool. User ID comes from authenticated internal task, not raw model args.

Internal A2A services independently persist task/operation state; don't rely on in-memory-only task stores. Fixed role tools and bounded OpenAI calls. Worker routing and ordinary advisory streaming use real models. A validated draft's weights, exposure summary and acceptance boundary are rendered from checked data, without a second model restating arithmetic. An explicit Review action with actual Quant artifacts and no attached/reference content also renders a factual report: hypothetical metrics, account cash, invested-weight limits and accepted-target differences. Auto-routed chat and selected/image questions retain ordinary model streaming. Selected dated headlines and source links are rendered from retrieved records. Use structured JSON roles for planner/research; quant invokes root pure function.

## Quant and data interface

`riskdesk.quant.analyze_market(market: dict, weights: dict[str,float], profile: dict, metadata: dict) -> dict` returns `{artifacts: list[Artifact],metrics:dict,warnings:list[str]}`. Market `{dates:[ISO],prices:{symbol:[number|null]},snapshot_id,data_as_of,source,coverage?,latest_prices?:dict}`; adjusted prices for hypothetical return analysis, latest prices for matching valuation separately. Metadata `{run_id,revision,profile_version,portfolio_version,portfolio_state}`. At least 60 aligned daily returns; explicit coverage failures. Scenario seed derived from snapshot, never invented sample chart values.

`riskdesk.quant.validate_weights(weights, profile) -> dict` validates long-only sum=1, allowed universe, exclusions, crypto opt-in/cap, max asset concentration; returns normalized weights or raises ValueError. No silently violating a preference to make optimizer succeed.

`riskdesk.profiles.asset_catalog()` returns list `{symbol,name,asset_class,sector}` from versioned config. `riskdesk.profiles.questionnaire()` returns browser schema. Stock-led candidate generation with ETFs/crypto optional; interests do not bypass diversification/exclusions. Infeasible preferences return a request for clarification.
