# Frontend system validation

`matrix.json` is the current feature ledger. It retains failed attempts and distinguishes actual local integrations from browser-only fixtures. `reports/frontend-validation/` is the preserved earlier baseline. A fixture pass is not evidence of a successful provider call or a semantically correct model answer.

The actual stack was exercised at `http://localhost:8080` with a separate Keycloak identity created through registration. Private credentials, cookies and synthetic microphone recordings remain under ignored `.local/qa/`; none are included here. The demo reset test used only the explicit demo account and verified the separate QA account was unchanged.

## Reproduce free checks

Use the Docker setup in the repository README. The browser scripts use disposable `uv` environments; there is no required `.venv-browser` and no global Python package installation.

```bash
uv run --no-project --with playwright python -m playwright install chromium
npm --prefix apps/web ci
npm --prefix apps/web run build
uv run ruff check apps/web/tests
npm --prefix apps/web exec prettier -- --check apps/web/src
```

For deterministic UI fixtures, start Vite in another terminal. These tests intercept the API and EventSource only in their browser context; production has no fake-response fallback.

```bash
npm --prefix apps/web run dev -- --host 127.0.0.1
RISKDESK_REPORT_DIR=reports/system-validation/frontend/fixtures uv run --no-project --with playwright python apps/web/tests/fixture_browser.py
```

For real authentication and investment preferences, run the following **only against a disposable QA workspace**. The first script registers an account if its private auth file is absent; subsequent executions reuse it and overwrite its test preferences/holdings. The second saves a session and verifies a separate login/logout without invalidating that saved session. Do not run either while paid workflow tests are using the same identity.

```bash
uv run --no-project --with playwright python apps/web/tests/system_browser.py
uv run --no-project --with playwright python apps/web/tests/system_finish_ui.py
```

With that private session and real generated artifacts available:

```bash
uv run --no-project --with playwright python apps/web/tests/system_workspace_interactions.py
uv run --no-project --with playwright python apps/web/tests/system_graph_controls.py
uv run --no-project --with playwright python apps/web/tests/system_chat_visual.py
uv run --no-project --with playwright python apps/web/tests/system_composer_controls.py
uv run --no-project --with playwright --with pillow python apps/web/tests/system_motion.py
```

The workspace interaction test changes card order only. Graph, selection and motion checks never send chat or edit investments. `system_reset_demo.py` explicitly resets the fictional demo and must be run separately from live analysis; it verifies cancellation, reset isolation and non-demo rejection.

`system_rejected_contexts.py` uses the saved QA and demo sessions to submit only invalid references. Actual stale revisions, foreign allocation ownership and forged selected values returned409 without creating a run or changing message history. `system_final_capture.py` is read-only and runs after test preferences are restored and actual charts refreshed; target charts are checked against their immutable accepted-target versions, not silently relabeled as the newly edited profile.

## Paid checks are explicit

Never run these scripts as an automatic suite. They require a coordinated slot and the configured budget gateway:

The native dictation harness needs a short spoken fixture at `.local/qa/dictation.wav`. On macOS, the input can be reproduced without any API call:

```bash
mkdir -p .local/qa
say -v Samantha -o .local/qa/dictation.aiff "Review my portfolio and explain the allocation risk."
afconvert -f WAVE -d LEI16@16000 -c 1 .local/qa/dictation.aiff .local/qa/dictation.wav
```

Each native recording has a different container hash. The harness writes its hash/duration to a private metadata file and holds the original request. Only after the gateway operator authorizes that exact hash should they write it to `.local/qa/native-dictation-release`; the browser then continues the request. A release file left from a previous run intentionally prevents accidental replay.

- `watch_live_run.py` is a passive observer; start it **before** another harness starts a real run. It captures streaming/reconnection and accepts a generated Tab suggestion without sending.
- `system_cancel_live.py` starts one real UI request and stops after its first text delta. A finished-before-stop result is inconclusive; it does not retry.
- `system_dictation.py` records/discards actual Chromium MediaRecorder audio, then uses an explicitly recorded WAV transport fixture for one provider transcription. This earlier boundary is preserved in `dictation-observations.json`.
- `system_native_dictation.py` closes that boundary: genuine MediaRecorder WebM from a synthetic microphone is captured and held, its exact hash is whitelisted by the budget gateway, and the **unchanged original multipart request** continues to the API/provider. It does not replace the audio or transcript. The synthetic spoken input repeats the sentence because the browser loops the short WAV. A first harness attempt timed out while held; the gateway confirmed zero forwarded audio requests. The corrected single retry passed. See `native-dictation-observations.json`.
- `system_accept_context_live.py --root-authorized` accepts a previously approved refined proposal through the UI, then makes exactly one paid question with an accepted allocation reference, target-risk artifact reference and persisted table-text selection. It verifies quantities/cash are unchanged and checks every displayed risk value. It refuses an accidental repeat when its evidence already exists.
- `system_image_context_live.py --root-authorized` asks one new question about an existing uploaded image through an exact image reference, without uploading it again. Actual drag/right-click and provider readings of AAPL22.27%/MSFT19.27% passed. HTTPS Markdown images use a separate message-bound reference with the exact rendered URL; the browser fixture checks that shape and server tests enforce image membership/ownership/public URL rules. Unsupported image schemes remain explicitly text-only links.

## Rendered evidence

`actual-table-fixed-desktop.png` and `actual-table-fixed-mobile.png` retain the actual table regression after `before-table-fix.png`: asset names and percentage weights stay together, wide tables scroll locally, and the document stays within the viewport. `chat-visual-observations.json` records measurements and actual persisted cross-node/table selections.

`motion-observations.json` and the four named `videos/*.webm` files compare normal and reduced motion. Actual pixels/styles establish financial ASCII repulsion, text scramble, magnetic buttons, card spotlight, border beams, flap numbers and tactile drag lag/rotation. Reduced motion suppresses animation/lag without removing content or controls. Extra `page@*.webm` files preserve the initial harness sampling attempts.

`generate4-*` preserves real fourth-generation streaming/proposal captures. The current `actual-live-*` captures follow the latest observed run. These prove transport/rendering; model semantics are graded separately under `../live/`.

The first accepted-target reminder capture showed31.6pp under the old mixed account/invested-weight calculation. That original screenshot and JSON are deliberately retained. The corrected v2 allocation comparison and drift use invested assets excluding cash; `final-*` captures and the independent arithmetic check record the corrected result. Holdings-table weights and account value continue to include cash, and Help states that distinction.

`final-standard-review-{desktop,mobile}-{top,middle,end}.png` records the final verified standard Review. The four-column comparison fits within 329px on desktop and 350px on mobile, with all six rows, percentages and deltas readable. The capsule remains usable; document overflow, page errors and mutations are absent. `standard-review-render-observations.json` records the actual chart profile version 17 and immutable target profile version 10. The response is labeled `validated_review`; its separate final semantic verdict is PASS in `../live/full_review.json`. Reproduce this read-only capture with `uv run --no-project --with playwright python apps/web/tests/system_standard_review_capture.py` only after the live review has completed.

Real OKX synchronization and GCP/GKE deployment are explicitly deferred by the user for this round. OKX credential validation, configured status, failed sync feedback and unchanged holdings are tested locally. This is targeted browser/accessibility validation, not a full WCAG audit or a claim that every external broker/browser is supported.
