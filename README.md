# Risk Desk

An English portfolio workbench for investors who want a complete allocation and periodic review. The current application replaces the retired Langflow and Streamlit prototypes. It combines editable investment preferences, actual holdings, candidate allocations, deterministic charts and one streaming advisor backed by three A2A specialists.

## Pitch film

The 90-second film below is built from the real application UI: every dashboard number, chart and activity line is transcribed from captured stack state — no invented figures. The two product journeys it covers are the drift-review flow and the generate-then-accept flow, ending with the rule the app enforces: accepting a proposal updates the target only, never trades.

<video src="docs/pitch-film.mp4" controls muted playsinline width="100%" title="Risk Desk pitch film (90 s)"></video>

## Run locally

Install and start Docker with Compose. On a **fresh checkout**, generate private configuration:

```bash
python3 infra/bootstrap.py env
```

This creates `.env.local` and refuses to replace an existing file. Configure your school's `OPENAI_API_KEY` and permitted `OPENAI_MODEL` there. An optional `OPENAI_BASE_URL` supports an OpenAI-compatible school gateway. Keys belong only in this ignored private file; `.env.example` contains no credentials.

```bash
docker compose --env-file .env.local up --build -d
docker compose --env-file .env.local ps
```

Open **http://localhost:8080**. Sign in using `DEMO_EMAIL` and `DEMO_PASSWORD` from `.env.local`, or create an account. The demo uses normal Keycloak authentication and a fictional investor's holdings. It never substitutes prerecorded AI answers. Missing model configuration produces an explicit error.

To populate the demo's first charts using real Yahoo prices, MCP and Quant A2A without a model call:

```bash
docker compose --env-file .env.local exec -T worker python -m riskdesk.warmup
```

Then refresh the dashboard. Use **Review** for a factual report from current data or **Build portfolio** on the Proposal tab. Chat can explain attached content and refine a draft. Accepting a proposal updates the target allocation only; the application does not place orders. Preferences remain editable in Settings; card order is saved separately.

Saving manual holdings automatically retrieves the latest available closing prices through MCP and fills Price, Value and Account weight. **Refresh prices** retries a failed lookup or updates quotes without running the AI advisor. Cash is included in account value and account weights; it is not sent to the market provider.

**Analysis window** selects `1Y`, `3Y` or `5Y` and remembers the last successful choice separately from investment preferences. Switching retrieves the selected historical sample through MCP and recalculates available Actual, Target and Proposal charts through Quant A2A, preserving their allocation inputs. It makes no model calls. Existing charts remain visible until the complete replacement succeeds; failures leave the previous window intact. Future advisor analyses use the saved window. Scenario calibration follows the historical window, while the forward scenario length remains 63 sessions.

```bash
docker compose --env-file .env.local stop
docker compose --env-file .env.local start
```

These preserve data. Do not use `down -v` as a normal stop command. The original `.env`, `.venv` and legacy local databases were preserved during cleanup.

## Runtime

```mermaid
flowchart LR
    Browser[React workbench] --> Web[Same-origin web proxy]
    Web --> API[FastAPI and SSE]
    Web --> Identity[Keycloak OIDC]
    API --> DB[(PostgreSQL)]
    Worker[LangGraph coordinator worker] <--> DB
    Worker --> Planner[Portfolio Planner A2A]
    Worker --> Research[Research Analyst A2A]
    Worker --> Quant[Quant and Forecast A2A]
    Planner --> MCP[MCP tools]
    API --> MCP
    API --> Quant
    Research --> MCP
    Quant --> MCP
    Worker --> MCP
    MCP --> Yahoo[Yahoo Finance via yfinance]
    MCP --> Cache[(Redis)]
    MCP --> DB
    Planner --> OpenAI[School OpenAI API]
    Research --> OpenAI
    Worker --> OpenAI
```

- **Frontend:** React/TypeScript, dark financial workspace, sortable charts, contextual Ask AI, Markdown/images, capsule composer, Tab-completed follow-up and microphone recording. Help is behind `?`; decorative motion respects reduced-motion preferences.
- **API:** OIDC code + PKCE, private cookie sessions, CSRF, ownership checks, versioned preferences/holdings/targets, bounded image uploads and read-only OKX imports.
- **Agents:** bounded model/tool loops in the Planner and Research roles; deterministic numerical computation in Quant; a LangGraph coordinator and official A2A transport. Public progress consists of task activity and analysis summaries, not private model reasoning.
- **Answers:** ordinary chat and image explanations stream from the real model. Validated draft tables and the standard Review report render directly from checked data, so a second model cannot rewrite weights or turn a hypothetical return into account profit. Their events identify the server-rendered source; no simulated token stream is used.
- **MCP:** authenticated market, news, portfolio and immutable snapshot tools. Events distinguish an MCP invocation, a provider-cache hit and an actual upstream network request.
- **Durability:** PostgreSQL stores business versions, tasks, leases, events, artifacts, specialist state and LangGraph checkpoints. Redis is disposable provider caching. Models receive stable prompt prefixes, versioned account facts and explicit content references; raw old conversations remain in audit storage. Actual cached-token usage is recorded when reported by OpenAI. A cache-hit rate is not guaranteed.
- **Deployment:** Docker images → Artifact Registry → GKE. Kubernetes configuration, initialization jobs, persistence, network policy and HTTPS/SSE release rendering are included. See [deployment instructions](docs/deployment.md).

## Data and scope

The initial allowlist contains US stocks, ETFs and opt-in BTC/ETH/SOL spot assets. Unsupported currencies are not silently converted to USD. OKX imports supported balances and a bounded recent transaction window using read-only credentials; this is not a complete lifetime trading ledger.

The OKX Connections entry and dialog are temporarily hidden for the course presentation. The integration remains available in the backend; the frontend switch is `SHOW_OKX_CONNECTION` in `apps/web/src/App.tsx`.

Graphs come from versioned numeric artifacts, not generated pictures. Adjusted historical prices produce a fixed-weight hypothetical backtest, covariance risk contribution and reproducible bootstrap scenario bands. Actual-portfolio analyses cover invested assets and exclude cash; valuation cards include cash. Scenario percentiles are samples, not calibrated forecast probabilities. Every artifact retains its snapshot, date, method and input versions.

The dashboard evaluates monthly/quarterly review reminders and allocation-drift notices using editable preferences, complete prices and the accepted target. Allocation comparisons and drift exclude cash on both sides; holdings-table weights and account value include cash. These checks make no model calls. Automatic external notifications, trade execution, complete tax-lot accounting, a validated predictive model and high-availability deployment are not implemented in this course baseline. Registration currently has no SMTP verification/reset flow. Live OKX credentials and the eventual GCP environment need their own integration checks.

## Development and evidence

```bash
UV_PROJECT_ENVIRONMENT=.venv-workbench uv sync --python 3.11 --locked
.venv-workbench/bin/pytest
.venv-workbench/bin/ruff check src tests
npm --prefix apps/web ci
npm --prefix apps/web run build
```

Python 3.11 and Node 22.12+ are the local development baselines; runtime dependencies are also locked inside Docker images. Tests use isolated databases and mocked external model responses only in test code. Runtime services never load these fixtures as successful AI answers.

| Location | Purpose |
| --- | --- |
| `apps/web/` | Browser application and isolated browser-state tests |
| `src/riskdesk/` | API, state, agents, tools and quantitative computations |
| `infra/` | Identity bootstrap, container proxy and Kubernetes/GKE delivery |
| `tests/` | Numerical, API, ownership, concurrency-boundary and protocol checks |
| [Implementation contract](docs/implementation-contract.md) | Current APIs and artifact semantics |
| [Implementation ledger](docs/superpowers/plans/2026-12-02-workbench-rebuild.md) | Execution status and verification boundaries |
| [Cleanup record](docs/migration/2026-12-02-cleanup.md) | Verified backup and retired paths |
| [Systematic validation](reports/system-validation/README.md) | Current local acceptance results, real-provider cases, failures/fixes and visual evidence |
| [Rebuild baseline](reports/rebuild-validation.md) | Preserved initial implementation checks, superseded by systematic validation |
| `reports/frontend-validation/` | Rendered screenshots and browser observations; fixtures explicitly labeled |
| `archive/legacy-evidence/` | Historical course evidence, not active application code |
| `docs/pitch-film.mp4` | Committed delivery copy of the pitch film embedded above |
