# Portfolio Workbench Rebuild Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Retire both legacy runtimes and deliver a runnable English portfolio workbench with authenticated demo data, live OpenAI/A2A/MCP analysis and Docker/GKE deployment assets.

**Architecture:** React frontend, Python API and durable PostgreSQL worker, independently addressable A2A specialists, MCP data service, Keycloak identity and Redis cache. Docker images deploy through Artifact Registry to GKE; no cloud resources are provisioned by this local implementation.

**Tech Stack:** React, TypeScript, Vite, FastAPI, SQLAlchemy/PostgreSQL, Redis, Keycloak, LangGraph, official OpenAI/A2A/MCP SDKs, yfinance, NumPy, Docker/Kubernetes.

**Spec:** `docs/discovery/containerized-demo-agent-architecture.md`, `docs/discovery/dashboard-interactions-and-streaming.md`, `docs/discovery/chart-language-and-data-contract.md`, `docs/implementation-contract.md`.

## Global Constraints

- English-only product. No explanatory subtitles; help behind `?`.
- GCP, Docker and cloud Kubernetes are confirmed. No replayed AI responses.
- Actual holdings, target and proposal are separate; accepting a target never places trades.
- Every graph and AI reference retains snapshot/version provenance.
- Preserve `.env`, `.venv`, local databases, user files, project skills and design records.
- User authorized final review followed by cleanup and execution; routine implementation decisions do not require repeating approval.

## Review Focus

- Another user's artifact/session/run ID must never grant access.
- Profile updates or demo resets invalidate pending proposal acceptance and late worker commits.
- Partial market data must not become zero prices or invented curves.
- MCP cache hits must not be presented as new upstream network requests.
- Missing API credentials or external failures must surface errors without scripted success.

## Task 1: Preserve and retire legacy runtime

Files: migration report, external backup; remove old frontend/custom_components/flows/langgraph_demo/launchers/Compose; move historical evidence into archive and course CSV into tests/fixtures.

- [x] Create private external Git/working-tree backup including untracked design assets; verify archive hashes.
- [x] Verify 14 reference extracts and course CSV hash before removing their sources.
- [x] Remove only explicit legacy paths; preserve local state. Update root AGENTS and README entrypoints.
- [x] Verify active tree has no old imports/launchers and historical evidence links resolve.

## Task 2: Persistent account and data API

Files: `src/riskdesk/{config,store,profiles,auth,api,seed}.py`, `config/assets.json`, `tests/test_store.py`, `tests/test_api.py`.

Interfaces: exact API and worker signatures in implementation contract. Keycloak authorization code+PKCE -> HttpOnly session. Versioned profiles, holdings, proposals, uploads, events and durable leased jobs.

- [x] Test ownership isolation, stale acceptance, cancel/reset lease fencing, idempotent seed and independent layout edits.
- [x] Implement schema/bootstrap/seed, profile choices, session/CSRF, dashboard, chat/events, bounded uploads and OpenAI dictation.
- [x] Run focused API/state tests; check that all model-disabled conditions produce honest errors.

## Task 3: Reproducible numerical artifacts

Files: `src/riskdesk/quant.py`, `tests/test_quant.py`, fixture provenance.

- [x] Test weight sum/finite/negative/exclusions/crypto caps, missing prices, known return/drawdown, reproducible scenario outputs.
- [x] Implement `analyze_market` and `validate_weights` per contract. Use explicit session calendar and resampling assumptions; no claim of calibrated prediction.
- [x] Verify output artifacts share the input snapshot/revision and numeric constraints.

## Task 4: Real agents, tools and streaming

Files: `src/riskdesk/{agents,worker,mcp_server,providers,agent_client}.py`, focused tests.

- [x] Use current official SDKs and pin resolved dependencies; validate real MCP and A2A transports without paid model calls.
- [x] Implement bounded role loops, durable task state and worker checkpoints, fixed tool allowlists, cache/source metadata and cancellation.
- [x] Implement real OpenAI calls for new analysis; never replay. Stream actual deltas/events and persist terminal content/artifacts; mocked SDK boundary tests passed.
- [x] Execute real OpenAI generation, refinement, selected-chart explanation, image analysis and transcription using the existing school credential subsequently authorized by the user. No replacement credential is required for this authorized local round; see the systematic validation ledger for response-quality retries and final runtime cleanup.
- [x] Verify missing credentials, provider failure, cache provenance, cancellation, lease loss and partial data.

## Task 5: English workbench

Files: `apps/web/` React app and frontend quality evidence.

- [x] Build login motion, onboarding/settings, holdings/targets/proposals, chart templates, sortable cards and capsule Markdown chat against the exact API contract.
- [x] Implement contextual right-click/drag/selection, ghost Tab suggestion, attachment and dictation draft flow; preserve reduced motion and keyboard alternatives.
- [x] Build/typecheck and inspect 1440x900 + 390x844; exercise loading, empty, partial, error, permission and success.

## Task 6: Reproducible containers and GKE assets

Files: Dockerfile, compose.yaml, infra/docker, infra/kubernetes, infra/keycloak, runtime configuration script, deployment documentation.

- [x] Containerize all roles with pinned dependencies, runtime secrets, health checks and durable volumes; initialize Keycloak realm/demo identity.
- [x] Deliver Kubernetes base and local/GKE overlays, migrations/seed Jobs, resource limits and access boundaries.
- [x] Validate Compose and Kustomize output; build/start locally when Docker is available. Do not create billed GCP resources.

## Task 7: End-to-end integration and completion record

- [x] Test seeded login, profile/layout persistence, holding/target separation, chat error handling and live protocol flows.
- [x] Run focused Python tests, frontend build and container/config checks; inspect rendered screens and repair integration failures.
- [x] Record what ran, what needs external credentials and remaining model/data evaluation work. Update README and this task ledger to reflect observed results.

Independent UI, backend and deployment reviews found no scope blocker. Auth/storage specifics, initial stock allowlist and resampling baseline are implementer choices recorded in the contract. Work proceeds with parallel file ownership and a final integration review; no new skill installation or global configuration change is required.

## Initial rebuild completion status

Local cleanup and replacement implementation are complete. The Python suite passed 51 tests with 81% statement coverage; real Docker/OIDC/browser/MCP/Yahoo/Quant flows passed. See [validation record](../../../reports/rebuild-validation.md) for separate real versus test-fixture evidence, external credential prerequisites and GKE deployment boundaries. No paid model calls, exchange account calls or GCP deployments were performed.

Those counts and provider boundaries describe the initial rebuild only. The subsequent [systematic validation ledger](2026-12-02-system-validation.md) and [current report](../../../reports/system-validation/README.md) supersede them with real paid-provider tests, additional repairs, visual evidence and the user-confirmed deferral of personal OKX synchronization and actual GKE deployment.
