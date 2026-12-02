# Repository guidance

## Current application

- `apps/web/`: English-only React/TypeScript workbench. Keep descriptions in the `?` help surface; no explanatory subtitles.
- `src/riskdesk/`: API, authentication, durable state, quantitative functions, worker, A2A specialists and MCP tools.
- `infra/`, `compose.yaml`, `Dockerfile`: local containers and Kubernetes/GKE delivery. Final cloud target is GCP.
- `tests/`: behavioral, protocol, security and numerical checks. Course prices are a labeled offline fixture, never a live market source.
- `docs/implementation-contract.md`: shared API/agent/data contract. `docs/discovery/` records confirmed product choices.
- `archive/legacy-evidence/`: retired course evidence, not active startup instructions. Cleanup recovery is documented in `docs/migration/`.

## Development

Use the locked `uv.lock` and `apps/web/package-lock.json`. Preserve the original `.venv`; current local Python development uses `UV_PROJECT_ENVIRONMENT=.venv-workbench uv sync --python 3.11`.

Run `.venv-workbench/bin/pytest`, `.venv-workbench/bin/ruff check src tests`, and `npm --prefix apps/web run build` as appropriate. Prefer the Docker Compose environment for integration. Read current README before starting services. Never reset persistent volumes as a routine troubleshooting step.

## Product boundaries

- Actual holdings, accepted targets and candidate proposals are separate. Accepting a proposal never executes trades.
- User preferences stay editable and versioned; unknown answers are not invented. Layout changes never alter investment preferences.
- Demo users use normal authentication and fictional holdings. OpenAI/A2A/MCP execution remains real. No replayed model replies or simulated progress.
- Model output does not supply authoritative price points. Quantitative artifacts are validated, reproducible and tied to data snapshots.
- Distinguish a genuine MCP call, provider-cache hit and upstream network request. Show timestamps and provenance accurately.
- Keep graph state, business memory, durable jobs and disposable caches separate. Enforce ownership on every API read/write and lease fencing on worker commits.
- Native LangGraph checkpoints and application stage checkpoints are different; document only the recovery actually implemented.

## Safety and maintenance

Keep credentials out of Git, images, logs, model prompts and artifacts. Local runtime secrets are in ignored `.env.local`; never overwrite the original `.env` or user databases. Do not print keys during verification. No automatic cloud provisioning or order execution.

Use project-local skills in `.agents/skills/`. Canonical archive sources are `~/.codex/skills-archive/`; do not install project workflows globally or modify `~/.agents/skills/`. New skill installations require the user's separate selection.

Use small focused modules, explicit types and meaningful tests. Follow the existing same-origin cookie/CSRF and OIDC boundaries. Update contracts and tests together when changing an interface. Report external checks that could not run rather than substituting fake success.
