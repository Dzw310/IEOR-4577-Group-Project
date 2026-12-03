# Infrastructure validation — 2026-12-02

This is the initial rebuild record. Subsequent systematic tests and the authorized live-QA runtime mode are recorded in [the systematic infrastructure audit](system-infra-audit.md).

This records observed local checks. GCP resources were not created, images were not published, and no Kubernetes cluster was deployed during this session.

## Implemented deployment path

- Three application images: Python backend, static React/nginx web, and optimized Keycloak with the project login theme. Base image manifest digests and application dependency locks are pinned.
- Compose runs PostgreSQL, Redis, Keycloak, API, worker, three separate A2A services and an MCP service. Only the web endpoint is published, on `127.0.0.1:8080`.
- GKE resources include a PostgreSQL StatefulSet, persistent volumes, application Deployments/Services, private identity service, initialization Job and NetworkPolicies.
- The release renderer accepts Artifact Registry image digests and an HTTPS origin, then adds GKE Ingress, managed TLS, HTTPS redirection and an SSE-compatible backend timeout. It does not provision cloud resources.
- In Kubernetes, API and worker share one Pod and an upload PVC: API mounts it read/write, worker read-only. This is a single-replica course deployment; independent scheduling or scaling requires a shared storage adapter.

## Checks executed

| Check | Observed result |
| --- | --- |
| `docker compose --env-file .env.local config --quiet` | Passed |
| Backend, web and Keycloak image builds | Passed on local arm64 Docker Engine |
| Fresh PostgreSQL bootstrap in a separate Compose project | Both application and Keycloak databases initialized; temporary project and its volume subsequently removed |
| Main application startup | PostgreSQL, Redis, Keycloak, API, planner, research, quant, MCP and web health checks passed; worker running; migration and seed containers exited successfully |
| Anonymous web/API routing | nginx syntax check passed; health and public realm OIDC discovery returned 200; `/api/me` returned 401 without a session; identity administration and master-realm proxy paths returned 404 |
| Identity mapping | Keycloak demo identity UUID and email exactly matched the application demo account |
| Runtime file permissions | Private environment file mode is 0600; tracked environment example contains no model credential |
| `kubectl kustomize infra/k8s/local` and `infra/k8s/gke` | Rendered successfully |
| GKE environment references | All referenced Secret keys exist in the environment template; all ConfigMap references resolve |
| Upload sharing | Worker successfully read a temporary file created by API and its attempted write failed with a read-only-filesystem error; temporary file removed afterward. Kubernetes references the same PVC with matching `/data` paths and read/write versus read-only mounts |
| A2A discovery routing | Each role advertises its reachable service URL rather than a container-local address |
| Release renderer smoke | Immutable digests, digest-specific initialization Job, configured HTTPS OIDC origin, managed certificate and 3,600-second backend timeout present in rendered output |
| Infrastructure Python lint and compilation | Passed for `infra/bootstrap.py` and `infra/render_release.py` |
| Final rebuild source check | Rechecked after the allocation-context, cross-year axis and Quant completeness fixes: running backend file hashes matched current API, store, worker, Quant, OKX connection and model-client source files; all 10 services were running and all nine configured health checks were healthy |
| Live market initialization | MCP/Yahoo lookup and Quant A2A execution succeeded, publishing three computed chart artifacts to the demo account; this did not call an OpenAI model |
| Real cache retrieval | An identical MCP price query with `refresh=False` reported a cache hit and no upstream attempt after the live initialization |
| Published chart versions | Three quantitative charts matched the current profile version and included the explicit cash-excluded assumption |

After the final chart fixes, one cache-backed initialization called the real MCP service (`cache_hit=true`, no upstream attempt, 65 ms), then delegated to Quant over A2A. It published three current-profile artifacts with `ready` status. Explicit assertions confirmed that profile answers, generation, holdings and portfolio versions, quantities and cash were unchanged. This invocation reused the normal initialization function with its market request's `refresh` argument set to `false`; no market or agent responses were mocked. The frontend agent also completed nine real-stack browser observations covering authentication and profile/layout persistence without page errors; final visual evidence is recorded separately under `reports/frontend-validation/`.

The release smoke used clearly artificial digests and an example hostname in an ignored local directory. Those inputs are validation fixtures, not deployable releases.

## PostgreSQL concurrency check

An isolated disposable PostgreSQL database exercised actual row locking, rather than SQLite's locking approximation. All five checks passed:

1. Twenty concurrent demo resets preserved every generation increment.
2. Locking refreshed an already-loaded SQLAlchemy identity after another transaction committed a reset.
3. Run creation waited for a reset and captured the new generation.
4. Reset waited for an in-flight creation, then cancelled the old-generation run.
5. A late worker completion was fenced after reset and could not write an obsolete chat message.

The test database was removed afterward. The main application and identity databases were not reset or deleted by these checks. This was an ad hoc integration check, not a claimed CI test run.

## Review corrections

- Standardized Account-before-Run locking and refreshed locked ORM identities to avoid stale state and reset/write races.
- Fenced OKX import completion against changed credentials or holdings, and read the previous imported cash amount inside the final account-locked transaction.
- Added the worker's missing read-only upload mount and colocated Kubernetes API/worker containers to avoid cross-node `ReadWriteOnce` attachment conflicts.
- Corrected A2A self-advertised URLs in both Compose and Kubernetes.
- Raised nginx's request-body ceiling to accommodate the API's 20 MB dictation limit; endpoint-specific upload validation remains in the API.
- Normalized an empty optional OpenAI base URL for transcription.
- Added explicit invested-assets-only/cash-excluded assumptions to actual-portfolio quantitative artifacts.
- Based quantitative artifact completeness on missing observations, rather than methodological warnings; frontend cross-year date labels include the year.
- Propagated configurable demo identity values to API and worker, as well as realm provisioning and seeding.

## Remaining environment-dependent validation

At this initial baseline, Compose used an explicit empty `OPENAI_API_KEY` process override, preserving the private runtime file, so model credentials were inactive and real generation/dictation were not yet tested. The user subsequently authorized the existing school credential; replacement is no longer a prerequisite. Real OpenAI generation and dictation results and the current runtime state are recorded in the [systematic validation report](system-validation/README.md). Personal OKX synchronization remains deferred to the deployment stage.

Kubernetes rendering does not validate admission, volume provisioning, NetworkPolicy enforcement, image-pull IAM, DNS or GKE certificate issuance. Those checks must be performed against the intended cluster and published image digests. See [deployment instructions](../docs/deployment.md).
