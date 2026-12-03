# Systematic validation and prompt engineering

The user authorized systematic feature testing, repair and retesting until checks pass, visual inspection of rendered UI, prompt engineering for every agent, and use of the currently supplied school OpenAI key. The key has a stated $10 total balance; the previous replacement-key condition no longer applies.

## Execution choices

Exercise real local Docker services and normal authentication; keep controlled edge-case fixtures separate. Use an isolated QA user for editable-account flows. Preserve the demo's fictional portfolio and real market artifacts. Review public model outputs against source data, not just HTTP success. Fix failures before repeating the affected test.

Use a temporary authenticated OpenAI test gateway with a **$2 estimated/reserved test budget**, conservative per-request reservations, request/output limits and token usage records. It forwards real provider traffic and does not synthesize model output. Use the configured low-cost model if available. Never print credentials or include them in reports. Provider billing and remaining balance cannot be inferred from test-side estimates.

## Work ledger

- [x] Inventory implemented features against confirmed scope; record missing functionality explicitly.
- [x] Version and improve Planner, Research, advisor and follow-up prompts; document deterministic Quant contract.
- [x] Add meaningful regression tests for identified prompt/workflow and API failures.
- [x] Run all Python/infra tests, lint, frontend build and browser fixture checks.
- [x] Exercise real signup, onboarding, preferences, manual holdings, layout, uploads, sessions and ownership.
- [x] Exercise real OpenAI generation, refinement, selected-chart explanation, image input, streaming, follow-up and transcription within the test budget.
- [x] Check factual numeric alignment, proposal constraints, incomplete-profile clarification, evidence links and English-only output.
- [x] Test cancellation, event replay/reconnection, worker/API restart persistence and actual PostgreSQL concurrency.
- [x] Validate actual MCP cache/network provenance, missing/partial provider behavior and read-only OKX integration boundaries.
- [x] Inspect desktop/mobile screenshots, motion/reduced motion, keyboard/focus, long output and all content states.
- [x] Validate Docker and Kubernetes assets; distinguish local/static checks from unavailable live exchange/GCP checks.
- [x] Repair failed cases, repeat affected checks and complete a final regression pass.
- [x] Publish the final completion record with the feature matrix, visual evidence, prompt evaluation and API usage/cost ledger. Keep user-deferred external checks explicitly deferred.
- [x] Restore normal private provider configuration, stop the temporary gateway, and verify the running stack without it.

Ownership: root API/state/numerical/live-run integration; agent specialist prompts/workflows; frontend browser/visual QA; infrastructure reliability/container/cost-gateway checks. No duplicate paid runs. Runtime restarts are coordinated around active tests.

The user subsequently confirmed that this round covers local validation; live personal OKX integration and actual GKE deployment are deferred to the deployment stage. They are recorded as deferred, not failed or falsely passed.

## Sources for cost accounting

At validation start, official pricing lists GPT-4.1 mini at $0.40/M uncached input, $0.10/M cached input and $1.60/M output; it is marked deprecated, so actual availability must be tested. Transcription is separately metered. See [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-4.1-mini) and [transcription pricing](https://developers.openai.com/api/docs/models/gpt-4o-mini-transcribe). SDK usage metadata can be absent on interrupted streams; reservations remain charged in the local test budget in that case.

## Final verification checkpoint

The `.11` standard Review passed mechanical and independent semantic checks against the actual immutable run: exact invested-weight deltas, saved limits, cash scope, hypothetical historical metrics and original source provenance. Three real A2A specialists, four MCP calls and five actual model calls were recorded. Ordinary conversational/image streaming remains separately verified. Final source regression: 141 application tests, 85% coverage; 31 infrastructure tests and 10 isolated PostgreSQL scenarios. Frontend ledger: 35 passes and one user-deferred OKX live check.

See the [current validation report](../../../reports/system-validation/README.md) for retained failed attempts, successful replacements, screenshots and the sanitized cost record. Final runtime cleanup is complete: the temporary gateway is stopped; normal OpenAI configuration, a real read-only provider lookup, all service health/source checks and account/environment preservation passed.
