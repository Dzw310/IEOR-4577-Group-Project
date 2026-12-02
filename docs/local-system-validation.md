# Local system validation

This round validates the local application and its real OpenAI, A2A and MCP boundaries. Actual GKE deployment and personal OKX credentials are explicitly outside this round. Rendered Kubernetes configuration is not a substitute for cluster deployment evidence.

## Repeatable checks

```bash
.venv-workbench/bin/pytest infra/tests -q
python3 infra/check_postgres.py
python3 infra/check_runtime.py
python3 infra/check_runtime.py --mcp
```

The infrastructure pytest suite needs no provider credentials or paid calls. Kustomize checks need `kubectl`; they explicitly skip if it is missing. The PostgreSQL script uses the running Compose images, creates a uniquely named disposable database, executes real concurrent transactions and process-restart/SSE scenarios, then removes only that database. It never resets application data or starts model work. The runtime script checks health and scans logs without printing their content. `--mcp` adds real authenticated MCP requests and may fetch public Yahoo data; it does not invoke a language model.

During an explicitly idle local QA window, `python3 infra/check_proxy_recreation.py --recreate-api` tests actual address changes. It refuses queued/running analysis, briefly disconnects API, occupies its old IP with an empty temporary container, then recreates API and verifies nginx recovers without restarting web. It preserves the current model endpoint/key in memory, removes the temporary container, and makes no model requests. Do not run it during dictation or other browser requests. The normal runtime audit is read-only and does not perform this disruption.

## Optional bounded live-model gateway

The gateway is a temporary local test tool, disabled unless an operator explicitly starts it. It is not installed in application images and is not part of the GKE deployment. Run it from the repository root with the authorized key in the existing private environment file:

```bash
.venv-workbench/bin/python infra/live_budget_gateway.py \
  --host 127.0.0.1 --port 8900 \
  --audio-fixture .local/qa/dictation.wav
```

Omit `--audio-fixture` to disable transcription. The optional fixture must contain at most 30 seconds of audio and be at most 2 MiB. WAV duration is read directly; a native WebM fixture additionally requires `--audio-decoder /path/to/ffmpeg`. Non-WAV validation decodes bounded mono PCM locally and rejects recordings over 30 seconds before registering their hashes. Only exact file-content hash matches are forwarded; this is not an unrestricted microphone proxy. Multiple explicitly approved fixtures can be supplied by repeating `--audio-fixture`. Docker Desktop can reach the loopback listener at `http://host.docker.internal:8900` on the validated local machine.

When the gateway is ready and live testing is authorized, activate it without rewriting `.env.local`:

```bash
OPENAI_BASE_URL=http://host.docker.internal:8900/v1 docker compose --env-file .env.local up -d
```

The gateway authenticates every forwarded request using a constant-time comparison against the authorized runtime key. It forwards only Chat Completions for `gpt-4.1-mini` and the approved transcription fixture for `gpt-4o-mini-transcribe`. Chat requests are limited to 512 KiB, one completion and at most 2,000 output tokens. Only application function tools and the default service tier are allowed. It requests streaming usage information and forwards actual upstream SSE bytes without substituting responses.

The private `.local/qa/model-budget.json` ledger reserves a conservative amount **before** sending each request. A file lock and atomic replace protect concurrent calls and process restarts. This round's maximum is $2 in usage-based estimates plus retained reservations. Missing usage, failed requests and interrupted streams retain their reservation. Unknown transcription cost retains a $0.50 reservation. The ledger contains model/token/status/cost metadata, never prompts, responses, audio or keys; do not delete it to bypass the round limit. Its cost fields are local estimates, not provider billing records.

Chat cost uses $0.40 per million uncached input tokens, $0.10 cached input and $1.60 output. The reservation bounds input by request bytes plus framing and image allowances. This is a conservative local estimate, not a guarantee of the provider's final invoice. Availability is checked by the coordinator before workflows run. Pricing and model availability come from the [official model page](https://developers.openai.com/api/docs/models/gpt-4.1-mini).

Do not stop the gateway during an active test. After the live round, explicitly restore the desired runtime base URL and stop its process; ordinary application startup uses `.env.local` again. Do not print or copy credentials into commands, reports or screenshots.
