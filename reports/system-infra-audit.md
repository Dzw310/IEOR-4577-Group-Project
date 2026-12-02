# Systematic infrastructure audit — 2026-12-02

Scope: local validation only. The user explicitly deferred real personal OKX access and GKE deployment. Real OpenAI calls are coordinated separately through the bounded QA gateway; the infrastructure audit scripts never initiate model work.

Final cleanup completed after the coordinator's semantic pass and the frontend's final captures. Compose now uses the official OpenAI endpoint with the authorized current key; the temporary QA gateway is stopped and port8900 is closed. The actual SDK base URL was verified in API, worker and all three agents, and a real read-only lookup of `gpt-4.1-mini` succeeded without a generation request. All accounts, `.env.local` and the pre-existing `.env` matched their pre-cleanup fingerprints. The normal runnable project has no dependency on the host QA proxy.

The preserved ledger contains132requests. Known text usage estimates total$0.128757, retained audio/interrupted-request reservations total$1.017925, and their combined budget-accounting value is$1.146682, below the$2 QA limit. These are estimates and retained bounds, not a provider invoice.

## Executed verification matrix

| Area | Evidence | Result |
| --- | --- | --- |
| Environment generation | Unique generated credentials, mode0600, blank model-key template, refusal to overwrite an existing file | Passed |
| Realm provisioning | Confidential OIDC code flow, required S256 PKCE, exact demo identity and redirect, English-only locale | Passed |
| Invalid login configuration | Paths, embedded credentials, query strings and fragments rejected as invalid application origins | Failed before correction; passed after correction |
| Compose exposure | Only web published, localhost binding; private API/A2A/MCP/data/identity endpoints | Passed |
| GKE rendering | Resource rendering, Secret/ConfigMap references, agent self-discovery URLs, same-Pod upload PVC contract | Passed; no cluster deployment claimed |
| Immutable release rendering | Digest references, unique migration Job, preserved prior release directory | Passed |
| Concurrent database reset | Twenty concurrent resets preserve all generation increments; locked ORM state refreshes committed changes | Passed against real PostgreSQL |
| Run/reset ordering | Creation waits for reset; reset waits for creation and fences the old generation | Passed against real PostgreSQL |
| Worker exclusivity and cancellation | Concurrent claims have one winner; cancelled lease cannot emit events, checkpoint, complete or fail | Passed against real PostgreSQL |
| Worker process recovery | A fresh Python process reclaims the expired lease and persisted checkpoint; old worker cannot commit | Passed |
| SSE persistence and ownership | Last-Event-ID/after replay, no repeated acknowledged event, owner isolation and expired-session rejection | Passed |
| API process restart | Actual isolated uvicorn process is stopped/restarted; login session and SSE cursor survive through PostgreSQL | Passed |
| Model-call isolation | Disposable database scripts force empty model credentials and do not launch production worker processing | Zero model calls |
| Runtime health | Ten services running, all nine configured health checks healthy; web readiness reaches API and PostgreSQL | Passed |
| Proxy address changes | API disconnected, former IP occupied temporarily, API recreated at a different IP; nginx recovered without restarting web | Failed static DNS; passed automatic DNS re-resolution |
| Failure-path OAuth logs | Callback query canary submitted while API was unavailable | No query value recorded after suppressing nginx routine error messages that include full URLs |
| Installed code consistency | Hash actual imported modules in API, worker, planner, research, quant and MCP against current repository source (including prompts, content parsing and notices) | Passed; checked automatically by the runtime audit |
| Runtime secrets | Current environment credential values compared privately with captured logs; no values printed | No matches in 664 scanned lines after the final restart |
| OAuth access logs | Fake callback query canary absent from API/web logs | Failed original query logging; passed after path-only logging fix |
| MCP live data and cache | Actual authenticated MCP lookup reached Yahoo; identical next request returned cache with no upstream attempt | Passed; data dated2026-12-01 |
| Immutable input snapshot | MCP snapshot read returned identical price arrays to the fetched snapshot | Passed |
| Upload sharing | API-created temporary file readable by worker; attempted worker write rejected as read-only; file removed | Passed in prior runtime pass |
| Budget gateway authentication | Constant-time bearer validation; unapproved routes, models, request sizes, modalities, output counts and tiers rejected before forwarding | Passed with mocked upstream, no paid calls |
| Budget accounting | Concurrent reservations cannot exceed$2; ledger survives fresh instance; corrupted ledger fails closed | Passed |
| Stream accounting | Original upstream bytes preserved; split usage events parsed; interrupted/missing-usage calls retain reservation | Passed |
| Audio spending guard | Disabled by default; exact approved short WAV/WebM only, independently decoded duration<=30seconds; unreported audio cost retains$0.50 reservation | Passed |
| Native browser dictation | Original captured MediaRecorder WebM multipart forwarded unchanged; real transcript returned into editable composer without sending chat | Passed in frontend-coordinated live slot; first held-request harness timeout made no provider call |
| Authorized live runtime | Boolean-only checks verified current authorized key and gateway during QA, then the actual SDK's official endpoint after restoration | Passed; no key values disclosed |
| Final provider configuration | Empty endpoint originally overrode the SDK default; Settings and Compose now normalize it to the official URL | Failed first restoration assertion; passed actual read-only model lookup after correction |
| Final data preservation | All account rows and both local environment files compared with pre-cleanup fingerprints | Unchanged |
| Final cleanup | Packaged changed-IP regression, normal provider restoration, owned gateway shutdown, temporary container removal | Passed;132-request ledger retained |

The fixture-based deployment/gateway suite has **31 passing tests**. The separate disposable PostgreSQL runner has **10 passing integration scenarios**. The opt-in packaged proxy regression also passed against the actual local stack. The first real model availability probe was performed by the coordinator:11input tokens and2output tokens, estimated$0.000008. Full live portfolio generation, refinement, images and dictation evidence is recorded by the coordinator rather than inferred from infrastructure readiness.

## Reproducible entrypoints

```bash
.venv-workbench/bin/pytest infra/tests -q
python3 infra/check_postgres.py
python3 infra/check_runtime.py --mcp
```

See [local validation instructions](../docs/local-system-validation.md) for isolation, budget-gateway startup and exact execution boundaries. Existing application and Keycloak databases, user profiles and portfolio positions were preserved. Each PostgreSQL audit removed only the uniquely named test database it created.

## Corrections from this audit

1. Realm generation previously accepted an application URL containing a path, query, fragment or embedded credentials. It now requires an actual HTTP(S) origin before writing realm files.
2. Default nginx/Uvicorn access logs recorded OAuth callback query parameters. nginx now logs method/path/status without query or referrer; API access logging is disabled in Docker, Compose and Kubernetes commands. A fake callback canary confirmed the deployed behavior.
3. The previous ad hoc PostgreSQL checks are now repeatable, isolated scripts with process-restart and SSE recovery scenarios.
4. Added the explicitly started QA budget gateway. It forwards real OpenAI responses and stores only token/model/status/cost metadata in the private atomic ledger. It is not included in production images or GKE resources.
5. A backend-only recreation exposed nginx retaining an old API IP. nginx now derives the trusted container DNS resolver and Kubernetes search suffix at startup, then periodically resolves shared upstreams. `/healthz` reaches API/database health instead of returning a static success. Compose also propagates explicit upstream restarts to web. The actual changed-IP regression passed with web unchanged; temporary audit containers were removed.
6. An empty `OPENAI_BASE_URL` remained present in the process environment and overrode the SDK's default even when `base_url=None` was supplied. Compose now supplies the explicit official fallback; the shared Settings normalizer also covers local/Kubernetes startup and whitespace values. The final audit constructs the real SDK clients and verifies their actual URL, rather than assuming an empty setting means the default.

## Product-boundary observations

Review cadence and drift preferences initially had no evaluation surface. The API owner has since added server-driven notices and the frontend owner added a notice popover; their behavior is covered in their respective feature suites. These are in-app checks when the dashboard is loaded, not an email/push notification service or an always-running scheduler.

Current-allocation partial states and absent targets were also corrected by the API/frontend owners. Infrastructure readiness alone does not validate recommendation quality, every model response, external broker permissions, or cloud operation. No actual GKE rollout, personal OKX synchronization, production email delivery or high-availability claim is made in this local round.
