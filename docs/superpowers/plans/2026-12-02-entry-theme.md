# Unified entry theme implementation plan

> **For agentic workers:** Execute the approved tasks with the existing native collaboration tools. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the approved cohesive landing, login, registration and questionnaire with consistent button motion.

**Architecture:** Shared public entry assets feed React and the Keycloak image. React retains application state; Keycloak retains authentication forms. No new dependencies or model requests.

**Tech Stack:** React/TypeScript, plain shared JavaScript/CSS, Keycloak FreeMarker theme, Docker, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-02-entry-theme-design.md`

## Global constraints

- Initial scramble 5,000 ms; hover-leave restoration at most 1,000 ms.
- Decorative amounts $1,000–$999,999 inclusive; no Demo badge on the preview.
- English-only; preserve real authentication, portfolio data and the current provider configuration.
- Shared contract: `.entry-page`, `.entry-top`, `.entry-grid`, `.entry-content`, `.entry-preview`, `.entry-footer`; canvases use `[data-finance-field]`, preview hosts `[data-portfolio-preview]`, title spans `[data-scramble-text]` inside `[data-scramble-group]`.

## Review focus

- Native authentication validation and password reveal continue working after changing the theme shell.
- Pointer re-entry, disabled controls and reduced motion never leave translated buttons or scrambled text stuck.
- Long amounts/registration forms do not overflow narrow screens.
- Five-second animation does not defer interaction or show an initial clear-text flash.
- Existing authenticated accounts, question choices and saved answers remain intact.

## Tasks

- [x] Shared motion: `apps/web/public/entry/motion.js`, `motion.css`, bundled font assets; adapt `components/effects.tsx`, `ui.tsx`, `main.tsx`/`index.html` and retire conflicting motion styles. Verify actual timing, dollar formatting and all control families with browser instrumentation.
- [x] Layout and preview: shared `public/entry/layout.css`, `preview.js`; React entry component, App entry integration and ProfileEditor presentation. Verify all target viewports, immediate CTA usability and no fabricated live/account claims.
- [x] Keycloak: custom shared theme shell and theme-specific CSS/scripts, copied shared assets in `infra/keycloak/Dockerfile`. Preserve inherited native form internals. Verify actual login, registration, validation and password visibility.
- [x] Build/deploy only web and Keycloak after coordination; preserve volumes and environment files. Inspect rendered results, run focused browser fixtures and meaningful actual flows without model calls; repair failures and repeat affected checks.
- [x] Write an evidence report, screenshots and button/motion inventory; finish with healthy local runtime and an explicit completion record.

Execution is already authorized by the user; no additional approval or commit is requested.

## Completion record

Completed locally on 2026-12-02. The final web bundle builds successfully; both
Docker images are rebuilt and running, with the Keycloak theme release token
`entry-20261202-2`. All 18 deployment configuration tests passed. The running
stack has 10 services, including all nine defined health checks passing.

Browser evidence: [entry verification](../../../reports/entry-theme/README.md)
and [native theme verification](../../../reports/entry-theme-validation/README.md).
There are 130 passing final browser assertions across the recorded phases, plus
80 retained initial native-flow assertions. Release 2's glyph-fit adjustment was
followed by the focused 35-assertion landing rerun; unrelated account flows were
not repeated. Measured intro 4,989 ms; pointer-leave restore 895 ms.

Root visually inspected final landing, scrambled title, desktop authentication,
mobile registration and questionnaire captures. A review found and repaired
stale hover after visibility/input changes, narrow-cell glyph clipping, native
submit width mismatch, and the identity provider's 30-day stale-style cache.
The replaced entry CSS and independent React motion handlers were removed.

No model calls, existing-account changes, environment edits, commits or pushes
were made in this UI task. Existing backend/OKX/GKE validation scope is unchanged.
