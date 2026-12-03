# Build and runtime checks

Verified 2026-12-02.

- `npm run build` passes TypeScript and Vite production build. The locally built
  JS/CSS asset names match the running web container.
- `node --check` passes for both shared scripts.
- `pytest infra/tests/test_deployment.py -q`: 18 passed.
- Docker web and Keycloak images built successfully. Only those services were
  recreated; database/upload volumes and backend configuration were retained.
- [Runtime inventory](runtime.json): 10 running services; all nine defined
  health checks healthy. The worker has no separate health-check definition.
- Keycloak's five versioned theme assets return 200 and match source; see the
  [native auth report](../entry-theme-validation/README.md).

The shared theme lives in `apps/web/public/entry/`; its README documents the
React/Keycloak consumers, local font licenses and cache release-token updates.
No remote fonts, new dependencies or provider calls are required by the theme.

Browser evidence and its precise coverage limits are in [README.md](README.md).
