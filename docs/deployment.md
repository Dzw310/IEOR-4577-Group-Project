# Docker and GKE deployment

The release path is **Docker → GCP Artifact Registry → GKE**. GKE runs the application, PostgreSQL, Redis and Keycloak. OpenAI supplies model inference using the school's key; no Google model service is required. The repository does not create cloud resources automatically.

## Local containers

Docker Desktop or another running Docker Engine with Compose is required. Python 3 is needed only to generate private local configuration; application dependencies run inside images.

```bash
python3 infra/bootstrap.py env
docker compose --env-file .env.local config --quiet
docker compose --env-file .env.local up --build -d
docker compose --env-file .env.local ps
```

The generator creates `.env.local` with mode `0600`. It refuses to overwrite a file and never reads or replaces the old `.env`. Set `OPENAI_API_KEY`, an available `OPENAI_MODEL`, and an optional school `OPENAI_BASE_URL` in `.env.local`. Empty credentials permit startup and browsing; new AI work reports an explicit unavailable state rather than producing a scripted answer. Model/tool calls consume the school's API quota.

Open `http://localhost:8080`. The private file contains `DEMO_EMAIL` and `DEMO_PASSWORD`; use them at the regular sign-in page. They authenticate a real Keycloak identity mapped to fictional portfolio records. A fresh installation initializes the two database users, imports the identity realm, runs application migrations, and idempotently seeds the demo workspace. The public browser reaches only the web container; API and authentication use same-origin `/api` and `/auth` proxies.

The API writes bounded authorized uploads to `/data`; the worker mounts the same volume read-only so image questions can load their attachments. Structured snapshots and artifacts live in PostgreSQL for this first implementation. Redis is disposable. Three A2A specialist services and the MCP service have separate processes and health probes; internal calls require `INTERNAL_TOKEN`.

The web proxy reads the container's trusted DNS resolver at startup and refreshes API/identity upstream addresses every five seconds. Kubernetes service names include the namespace search suffix; Docker uses its service aliases. This uses the pinned nginx 1.28 [dynamic upstream resolution](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#resolve). Web readiness traverses API and PostgreSQL, so a disconnected backend cannot report a healthy workbench. Compose additionally [propagates explicit upstream restarts](https://docs.docker.com/compose/how-tos/startup-order/) to web. Routine nginx error messages are suppressed because they include full request URLs; path-only access logs and end-to-end health checks remain available without recording OAuth query values.

```bash
docker compose --env-file .env.local logs --tail=100 api worker planner research quant mcp
docker compose --env-file .env.local stop
docker compose --env-file .env.local start
```

`stop` preserves containers and volumes. Do not use `down -v` to stop a demonstration: it deletes persistent account and upload data. Application **Reset demo** changes only the logged-in demo workspace; it does not reset Keycloak or real accounts.

The baseline supports registration without SMTP email verification, and disables email password reset. Demo email is explicitly marked verified during provisioning; newly registered email addresses are not thereby verified. Configure SMTP and enable the corresponding Keycloak realm policies before relying on verified email or reset emails. Identity administration is excluded from the public web proxy; an operator can temporarily port-forward the private Keycloak service instead.

Keycloak imports a realm only if it is absent. Editing `DEMO_PASSWORD`, `KEYCLOAK_CLIENT_SECRET` or `APP_URL` after first initialization does not automatically rotate an existing realm's credentials or redirect URI. Update that realm deliberately through the administration interface; preserve the database. Ordinary rebuilds retain accounts and passwords.

## Kubernetes local validation

`infra/k8s/base` contains the Deployments, Services, PostgreSQL StatefulSet, PVCs, namespace, initialization Job and network policies. `infra/k8s/local` uses the cluster's default storage class. A cluster with a dynamic volume provisioner is required; NetworkPolicy enforcement depends on its network plugin. For a separately installed kind cluster:

```bash
kind create cluster --name riskdesk
kind load docker-image riskdesk-backend:dev riskdesk-web:dev riskdesk-keycloak:dev --name riskdesk
kubectl --context kind-riskdesk create namespace riskdesk
kubectl --context kind-riskdesk -n riskdesk create secret generic riskdesk-secrets --from-env-file=.env.local
kubectl --context kind-riskdesk apply -k infra/k8s/local
kubectl --context kind-riskdesk -n riskdesk wait --for=condition=complete job/riskdesk-initialize --timeout=600s
kubectl --context kind-riskdesk -n riskdesk rollout status deployment/web --timeout=600s
kubectl --context kind-riskdesk -n riskdesk port-forward service/web 8080:80
```

Stop the Compose web container before forwarding the same port. The Kubernetes configuration does not contain credential values. The local `.env.local` is suitable for an isolated validation cluster; create independent credentials for the GCP environment. Use the configured context explicitly so local testing cannot target a different cluster accidentally. A successful Kustomize render is a configuration check, not proof of a running cluster.

## Publish immutable images to Artifact Registry

Create or select the intended GCP project, Artifact Registry Docker repository and GKE cluster before running these commands. Use an authorized gcloud identity. GKE nodes need Artifact Registry Reader access to the repository; a workstation's Docker login does not grant node image-pull access. Cluster creation, load balancing, disks and running Pods incur cloud charges.

```bash
export RISKDESK_REGISTRY=us-central1-docker.pkg.dev/YOUR_PROJECT/riskdesk
export RISKDESK_RELEASE=YOUR_RELEASE
gcloud auth configure-docker us-central1-docker.pkg.dev
docker buildx build --platform linux/amd64,linux/arm64 -f Dockerfile -t "$RISKDESK_REGISTRY/backend:$RISKDESK_RELEASE" --push .
docker buildx build --platform linux/amd64,linux/arm64 -f apps/web/Dockerfile -t "$RISKDESK_REGISTRY/web:$RISKDESK_RELEASE" --push .
docker buildx build --platform linux/amd64,linux/arm64 -f infra/keycloak/Dockerfile -t "$RISKDESK_REGISTRY/keycloak:$RISKDESK_RELEASE" --push .
docker buildx imagetools inspect "$RISKDESK_REGISTRY/backend:$RISKDESK_RELEASE"
docker buildx imagetools inspect "$RISKDESK_REGISTRY/web:$RISKDESK_RELEASE"
docker buildx imagetools inspect "$RISKDESK_REGISTRY/keycloak:$RISKDESK_RELEASE"
```

Keep the three top-level manifest digests from the published images. Runtime files use those immutable digests, rather than assuming a mutable tag remains unchanged. Base image digests and Python/npm locks are checked in. Publishing is an explicit command; the local setup never uploads images or source to GCP.

## Render and deploy a GKE release

Choose the real HTTPS hostname before provisioning the realm. `infra/render_release.py` validates input and writes an isolated release directory; it does not call GCP or Kubernetes. Supply the actual published digests, the school-enabled model, and an existing global static IP resource name if one is used.

```bash
python3 infra/render_release.py \
  --registry "$RISKDESK_REGISTRY" \
  --backend-digest sha256:BACKEND_DIGEST \
  --web-digest sha256:WEB_DIGEST \
  --keycloak-digest sha256:KEYCLOAK_DIGEST \
  --origin https://YOUR_HOSTNAME \
  --model YOUR_OPENAI_MODEL \
  --output .deploy/YOUR_RELEASE
kubectl kustomize .deploy/YOUR_RELEASE > .deploy/YOUR_RELEASE/rendered.yaml
```

The renderer adds a GKE Ingress, Google-managed TLS certificate, HTTPS redirect, a 3,600-second backend timeout for SSE, `standard-rwo` storage, and the exact public OIDC origin. DNS must point the hostname to the Ingress IP; certificate provisioning completes only after the domain and load balancer are reachable. External browser traffic terminates TLS at GCP and reaches the web proxy. API, A2A, MCP, databases and identity management ports remain private.

Prepare a private GCP runtime secret file with separate credentials. Its `DATABASE_URL` still targets the in-cluster hostname `postgres`; the public application URL is supplied by the release ConfigMap. Do not commit that secret file or use shell tracing while handling it. The example context below must be replaced with the intended cluster context.

```bash
kubectl --context YOUR_GKE_CONTEXT create namespace riskdesk
kubectl --context YOUR_GKE_CONTEXT -n riskdesk create secret generic riskdesk-secrets --from-env-file=YOUR_PRIVATE_RUNTIME_FILE
kubectl --context YOUR_GKE_CONTEXT apply -k .deploy/YOUR_RELEASE
kubectl --context YOUR_GKE_CONTEXT -n riskdesk get jobs,pods,services,ingress
kubectl --context YOUR_GKE_CONTEXT -n riskdesk rollout status deployment/web --timeout=600s
```

Wait for the release's `riskdesk-initialize-<backend-digest-prefix>` Job to complete before testing sign-in. Each changed backend image produces a new migration Job name; migrations and seed are idempotent. Verify the realm, application and image versions before opening a demonstration. Kubernetes colocates API and worker as separate containers in one Pod, with the upload PVC writable only by API. This guarantees they can share the single-node `ReadWriteOnce` disk; three A2A services remain separate Deployments. The API Pod uses one replica and a Recreate rollout. Scale-out or independent API/worker scheduling requires a shared object-store/upload adapter first. This course deployment does not claim high availability.

Kubernetes NetworkPolicy permits communication within the dedicated namespace, DNS, HTTPS egress and browser traffic to web. This assumes school model endpoints use HTTPS; private-network school gateways require an explicitly reviewed egress adjustment. Service authentication still occurs in the application and is not replaced by NetworkPolicy or Kubernetes ServiceAccounts. Keep the GKE HTTP load-balancing add-on enabled; the release uses its FrontendConfig, BackendConfig and ManagedCertificate controllers.

## Persistence and operating checks

Back up both business and identity databases, and the uploads volume. Database exports contain account information and credential hashes; store them privately. Stop or drain active analysis before a coordinated restore, and restore matching application/schema versions. Keycloak realm JSON export is not a replacement for a consistent database backup.

Before a demonstration, check login, profile/holdings, all role health endpoints, OpenAI key/model availability, a real MCP query, cache-source labels and SSE reconnection. A preloaded portfolio removes the live-exchange dependency; it does not eliminate model or market-provider outages. Errors remain visible, and cached market snapshots retain their original timestamp.

Sources: [GKE application deployment](https://docs.cloud.google.com/kubernetes-engine/docs/deploy-app-cluster), [GKE Ingress configuration](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/ingress-configuration), [GKE managed certificates](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/secure-traffic-management), [Compose startup ordering](https://docs.docker.com/compose/how-tos/startup-order), [Keycloak containers](https://www.keycloak.org/server/containers), [Keycloak realm import](https://www.keycloak.org/server/importExport).
