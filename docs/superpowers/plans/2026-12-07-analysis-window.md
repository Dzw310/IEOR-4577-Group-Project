# Analysis Window Implementation Plan

> **For agentic workers:** Native collaborators own backend, frontend and browser verification; root integrates worker/deployment changes and independently verifies the combined result. Leave changes local.

**Goal:** Add the approved persistent 1Y/3Y/5Y selector with genuine consistent recomputation.

**Architecture:** Authenticated API → existing market MCP → deterministic Quant A2A, then atomic account/version-fenced publication of immutable artifacts and separate workspace preference. Advisor runs inherit the selected window.

**Tech Stack:** Existing FastAPI/SQLAlchemy, React/TypeScript, MCP/A2A and Docker/GKE configuration.

**Spec:** `docs/superpowers/specs/2026-12-07-analysis-window-design.md`

## Constraints and review focus

- No changes to investment preferences, business allocation weights, quantities or cash; no model calls from the selector.
- Failure or concurrent edits cannot relabel/rewrite previous charts; both database commits and SSE need window fencing.
- Accepted target recovery and promotion must resolve the selected window without duplicate or foreign-history artifacts.
- Changed date windows must change numerical samples and metrics; saved-window persistence, exact context references, date boundaries and insufficient history need tests.
- Production-style desktop/mobile review must cover loading, error/retry, empty, partial, success, permission and reduced-motion/focus behavior where applicable.

## Tasks

- [x] Backend: add preference table/defaults and strict endpoint; red/green tests for numerical recalculation, state/identity boundaries, failure and audit. Implement legacy-compatible artifact selection, promotion, reset and worker completion fencing.
- [x] Frontend: shared-style compact selector, persistent response handling, atomic chart transition, busy/retry and stale SSE/response guards. Build TypeScript/Vite.
- [x] Integration: use selected-window dates and metadata in worker/warm-up; connect API to Quant in Compose/GKE and update deployment assertions and contracts.
- [x] Verification: independent review, Python/Ruff/build checks and isolated browser tests at desktop/mobile sizes; rebuild Docker with volumes retained.
- [x] Real local verification: exercise genuine MCP + Quant A2A on the existing account without changing investment inputs, confirm 1Y/5Y data/metrics and restore its original window. Record truthful cache/upstream provenance and no model history changes.

## Results

222 Python tests, 18 deployment tests, Ruff and production frontend/Docker builds passed. Eight isolated browser scenarios passed at desktop/mobile sizes, including retry, expired session, late edits/SSE and exact context references. Rendered screenshots were inspected and the evidence checker passed. Independent review found no blocking issue.

Real API-container service calls used genuine market MCP and Quant A2A for the existing Actual and Target scopes: 251 price observations for 1Y, 1,255 for 5Y and 752 for restored 3Y. Correlation coefficients and performance metrics changed with the sample; weights, account inputs, model/chat history and original immutable artifacts remained unchanged. Three upstream market requests and six Quant completions were recorded accurately. The original 3Y preference was restored. See `reports/analysis-window/verification.md` for scope and evidence boundaries.
