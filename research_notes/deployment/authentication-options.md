# Authentication options for the GCP demonstration

Checked 2026-12-01 against official documentation, including a Context7 query for Firebase Admin token verification. This is a recommendation for discussion, not a selected or implemented authentication stack. No project, billing, account, credentials, or deployment was created.

**Deployment choice confirmed on 2026-12-02:** the owner selected **Docker-built images → GCP Artifact Registry → GKE**, preserving both the GCP destination and the Kubernetes requirement. Cloud Run is another GCP container runtime; its earlier topology and the Firebase/Firestore recommendations below are historical research. Refer to the authoritative [containerized demo and agent architecture proposal](../../docs/discovery/containerized-demo-agent-architecture.md). A Keycloak container backed by a separate PostgreSQL identity database/account, with application records in the application's own database, remains an implementation proposal. Docker/GKE does not itself select the agent framework, database or authentication provider, and the owner has not confirmed Keycloak/PostgreSQL. User authentication and A2A service authentication remain separate; Kubernetes ServiceAccounts alone do not authenticate application HTTP requests. No authentication service has been deployed.

## Historical Firebase recommendation

Use **Firebase Authentication with email/password and Google sign-in** for the first version. The React login page remains fully custom, including the approved typography and interactive character background; Firebase's SDK supplies authentication behind that UI. Hosting on Google Cloud does not itself require an Identity Platform upgrade. Firebase supports passwords and Google sign-in, provides SDKs as well as optional ready-made UI, and integrates with custom backends. [Firebase Authentication](https://firebase.google.com/docs/auth)

This historical recommendation followed the demonstration's low idle-cost and low-operations goals, not a claim that one provider is always cheapest. It avoided operating a separate identity server and its database simply to support accounts, before full containerization became a requirement.

## What “a Keycloak database” means

**Keycloak is an identity and access management service, backed by a database.** Its supported databases include PostgreSQL and other relational databases; a production deployment requires a properly configured supported database. It is not an application database into which we should place all profile, portfolio, and transaction records. Those records should remain in the application's own store, associated with the authenticated subject. [Keycloak database configuration](https://www.keycloak.org/server/db)

Self-hosting Keycloak also gives this project responsibility for operating and updating the identity service, maintaining its database and backups, and designing availability. The official production guide calls out secure HTTPS communication, public hostname configuration, health checks, and the database's importance to reliability; it describes multiple instances for continued login during an instance outage. This adds operational work to a small demonstration and remains part of the tradeoff for the new containerized proposal. [Keycloak production configuration](https://www.keycloak.org/server/configuration-production)

## Historical Firebase/Firestore data separation

The following records the superseded application design proposal, rather than a requirement imposed by Firebase:

| Information | Proposed owner / storage | Boundary |
| --- | --- | --- |
| Account identity, sign-in providers, password authentication, verification/reset flows | Firebase Authentication | Let the identity service manage credential handling; do not store passwords in app profile documents. |
| Investment questionnaire, risk preferences, sectors, crypto opt-in, review cadence | Firestore, keyed by verified Firebase `uid` | Editable in Settings; record preference versions for reproducible analyses. |
| Holdings, portfolio targets, connection metadata, analysis/run records | Firestore, with per-user ownership | The backend enforces access to the authenticated user's data. |
| OKX API key, secret, passphrase and other provider secrets | Secret Manager | Store an opaque connection/secret reference in app data; only authorized backend code reads secrets. |
| Browser sign-in state / tokens | Firebase client SDK and defined session policy | Do not persist tokens in portfolio records or model context. |
| AI context | A versioned subset of the verified profile and relevant portfolio data | Passwords, provider secrets, and authentication tokens never belong in prompts. |

Firestore and Secret Manager choices followed the broader [historical GCP proposal](gcp_findings.md); they were separate from the choice of identity provider. The user's reference to “GPT” in the hosting question is understood as GCP in context; no login secrets need to be sent to a model.

## Historical Firebase/Cloud Run request flow and A2A boundary

1. The React application signs the user in with the Firebase SDK.
2. The application sends a Firebase **user ID token** over HTTPS to the application API.
3. The Python API verifies the token with the Firebase Admin SDK and obtains its `uid`. It never accepts a plain request-body user ID as proof of identity. Normal token verification checks the token's signature and validity; revocation checking is an additional explicit option.
4. The API loads authorized profile/holdings records and constructs the scoped analysis input.

Firebase Admin's verification methods validate client ID tokens, not Admin-created custom tokens. [Firebase ID-token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens)

**A2A service authentication is a separate layer:** private Cloud Run agents receive service-to-service requests authenticated with authorized Google Cloud service identities and the target service's audience. A Firebase user token should not be assumed to satisfy Cloud Run IAM invocation authorization. The application API handles end-user authentication; service IAM protects the specialist services. [Cloud Run service-to-service authentication](https://cloud.google.com/run/docs/authenticating/service-to-service)

## Historical provider-selection considerations

Firebase Authentication with **Identity Platform** is an optional upgrade for capabilities such as MFA, enterprise SAML, generic/custom OpenID Connect providers, multi-tenancy, enhanced logging, and enterprise support. The official overview states that existing client and Admin SDK code continues without a migration, although individual features can require additional code. Ordinary built-in Google sign-in is already supported without that upgrade. Revisit it when an actual feature requires it, rather than adding it solely because the deployment target is GCP. [Firebase Authentication and Identity Platform](https://firebase.google.com/docs/auth)

The earlier recommendation deferred Keycloak until self-hosted identity became a central requirement. Portfolio and A2A capabilities alone still do not require Keycloak; the new recommendation follows the separate requirement for a reproducible Docker/Kubernetes environment.
