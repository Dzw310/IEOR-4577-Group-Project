# Independent Chart Cards Implementation Plan

> **For agentic workers:** Use native collaboration for the user-authorized implementation; backend and frontend have separate file ownership.

**Goal:** Give Drawdown and Correlation matrix independent layout and exact Ask AI context.

**Architecture:** Derive versioned, independently addressed artifacts on the server from existing immutable parent records. Expose the same views through dashboard reads, references and SSE; render each as an ordinary dashboard widget.

**Tech Stack:** Existing Python/FastAPI/SQLAlchemy, React/TypeScript, Docker and Playwright; no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-07-independent-chart-cards-design.md`

## Global Constraints

- English UI; current styling and gestures; no extra subtitles.
- Preserve accounts, stored artifacts, preferences and existing layout order.
- New IDs end in `:drawdown:v1` / `:correlation:v1`; new widget/analysis kinds are `drawdown` / `correlation`, with line / correlation render kinds.
- No schema migration, automatic market/model requests, commit, push or merge.

## Review Focus

- Old artifacts lack correlation: omit that card without inventing a matrix.
- Missing, zero or invalid backtest points: preserve aligned gaps and a finite nonpositive series.
- Forged/foreign/stale derived references: reject before creating messages or runs.
- Saved layouts and proposal acceptance: stable independent identities and correct target provenance.
- Streaming completion and refresh: identical independent cards with no duplicates.

## Tasks

- [x] Backend: add `src/riskdesk/chart_views.py` with `expand_chart_views(artifact)` returning parent plus available derived views; integrate dashboard/reference/read/SSE/layout paths in `store.py`. Add numerical and ownership/compatibility/event regression tests.
- [x] Frontend: update `types.ts` render/analysis kinds; remove appended subcharts in `Charts.tsx`, render standalone drawdown and correlation widgets. Reuse ordinary card interactions in `App.tsx`, verify default/persisted layout and metadata in Method dialog.
- [x] Integration: update implementation contract, run affected regressions and frontend build; review the combined diff independently and fix concrete issues.
- [x] Delivery: rebuild local services, inspect desktop/mobile rendered states and independent gestures with isolated fixtures; save truthful browser evidence, verify health and report the running result.

## Verification outcome

- 178 Python tests passed after the correlation numeric-count regression fix; Ruff, TypeScript/Vite build and whitespace checks passed.
- Independent review accepted the change after fixing transient stale-child SSE replacement.
- Rebuilt Docker services; all configured health checks and four public health/discovery/page probes passed. Account-state hash was unchanged.
- Browser fixtures verified independent right-click/drag contexts, mouse/keyboard sorting with reload, SSE state isolation, null gaps, legacy records, reduced motion and contained mobile table scrolling. No real API mutation or market/model request occurred.
- Root inspected dedicated desktop Drawdown/Correlation screenshots and the 390px matrix capture. The rendered evidence checker passed.
- Existing local backtests expose 25 derived Drawdown views. Correction after the user's missing-card report: one Proposal already has a matrix with an A2A-decoded `750.0` observation count. Accepting integral JSON floats restores it without regenerating analysis; genuinely absent matrices remain omitted.
- Evidence: `reports/independent-chart-cards/README.md`, `evidence.json`, and `runtime-validation.md`.

Changes remain local on `feat/independent-chart-cards`; no commit, push or merge was performed.
