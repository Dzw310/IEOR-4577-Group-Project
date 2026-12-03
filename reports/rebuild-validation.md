# Rebuild validation — 2026-12-02

**Historical implementation baseline.** The later [systematic validation](system-validation/README.md) supersedes the test counts and live-model status below. The user subsequently authorized the current school key and explicitly deferred personal OKX access and actual GKE deployment; no replacement-key prerequisite remains.

The legacy runtimes have been retired and the replacement workbench is running locally at `http://localhost:8080`. This record separates implementation from checks requiring external accounts or cloud resources.

## Cleanup and implementation

The cleanup preceded new runtime implementation. The external Git bundle, working-tree archive and 115 file hashes were verified; 14 reusable reference extracts were checked before their original sources were removed. The legacy course CSV retains its original hash in `tests/fixtures/`. Old environment files, databases and personal local data were preserved. See [cleanup details](../docs/migration/2026-12-02-cleanup.md).

The active source is `apps/web/`, `src/riskdesk/` and `infra/`. The new Python environment is `.venv-workbench`; the original `.venv` was not replaced. Runtime images use locked Python/npm dependencies. Historical course evidence is clearly separated in `archive/legacy-evidence/`.

Review corrections included five-widget layout persistence, exact target/proposal Ask AI context, separate actual/target/proposal chart state, cancellation/reset fencing, account-first PostgreSQL lock ordering, stale OKX imports, blank transcription base URLs, A2A self-advertised service URLs and shared upload access. Ordinary conversation can create/refine a validated proposal without changing actual holdings. Market reviews respect the provider TTL.

## Executed checks

| Layer | Result and boundary |
| --- | --- |
| Python behavioral suite | **51 passed**, **81% statement coverage**. Includes numerical constraints, real protocol round-trips, ownership, OIDC signature/issuer/audience/nonce checks, revocable sessions, CSRF, cancellation/reset, exact selected allocation context and stale imports. |
| Model-boundary tests | Test-only mocked OpenAI responses exercise role tools, conversational refinement, streamed text, budgets, recovery, empty output and cancellation. These are not evidence of live model quality. |
| Lint | `ruff check src tests` passed. |
| Frontend build | TypeScript and Vite production build passed; production npm audit reported zero vulnerabilities at execution time. |
| Actual browser flow | Real Keycloak login, profile persistence, five-card layout persistence, context attachment, capsule input, 390px layout, unavailable dictation/model errors and logout passed with no page errors. |
| Browser state fixtures | Separate test-only fixtures exercise streaming Markdown/images, follow-up Tab completion, proposal acceptance, partial/null charts, negative risk contribution, drag-to-chat, selected allocation identity and recovery. Screenshots explicitly identify fixture data. |
| Real market pipeline | Real Yahoo requests through MCP, official Quant A2A delegation, immutable snapshot retrieval and three deterministic chart artifacts published to the authenticated demo workspace. No OpenAI call was needed or represented as having occurred. |
| PostgreSQL concurrency | Disposable real PostgreSQL checks passed for concurrent resets, row-lock refresh, create/reset serialization and late completion fencing. This was an ad hoc integration check, not part of the pytest count. |
| Docker | Backend/web/Keycloak images built on arm64; full Compose stack started, initialization completed and HTTP services were healthy. |
| Kubernetes delivery | Local/GKE Kustomize renders, Secret/ConfigMap references and immutable release generation validated. No live Kubernetes deployment. |

The Python run produced three upstream SDK warnings: deprecated A2A telemetry and duplicate SQLAlchemy model registration during repeated test-app construction. Tests passed; those warnings are not counted as application failures. Coverage excludes the separately executed Docker/browser/PostgreSQL work and does not imply every failure path is covered.

Detailed environment evidence is in [infrastructure validation](infra-validation.md). Screenshots and explicit real/fixture observations are in [frontend validation](frontend-validation/).

## External validation still required

- **Live OpenAI generation and transcription (baseline status only):** these had not run when this initial report was written. They were subsequently authorized with the existing private school key and exercised through a bounded real-provider gateway. See the systematic report for actual results and costs.
- **Live OKX:** signing, permissions, currency coverage and concurrency have test coverage; no personal exchange account was accessed. Only supported spot assets and bounded recent history are implemented.
- **GCP/GKE:** project/cluster/IAM, actual image publication, storage provisioning, DNS, TLS and network enforcement remain deployment checks. No cloud resources or charges were created by this implementation.
- **Product evaluation:** scenario bands are a deterministic historical bootstrap baseline, not a validated predictive model. Questionnaire completion time, recommendation quality, live transcription and a measured OpenAI prompt-cache hit rate need real use. Automatic notifications, email verification/reset and high availability are outside the implemented course baseline.

The frontend has no replay mode for successful model answers. A fictional demo portfolio removes the need for live holdings integration; it does not remove model/provider availability requirements.
