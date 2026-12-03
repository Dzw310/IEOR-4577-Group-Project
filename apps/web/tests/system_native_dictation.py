"""Capture and hold one native microphone POST for separately authorized STT.

The original browser multipart request continues unchanged only after the root
authorizes the captured WebM hash and creates the private release file. No
transport replacement, transcript fixture, chat submission or automatic retry.
"""

import base64
import hashlib
import json
import time
from email import policy
from email.parser import BytesParser
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
PRIVATE = ROOT / ".local/qa"
RELEASE = PRIVATE / "native-dictation-release"
BASE = "http://localhost:8080"

assert not RELEASE.exists(), "Remove prior release before capturing a new paid request."
with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        args=[
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={PRIVATE / 'dictation.wav'}",
        ],
    )
    context = browser.new_context(
        storage_state=str(PRIVATE / "frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        permissions=["microphone"],
        reduced_motion="reduce",
    )
    page = context.new_page()
    errors = []
    chats = []
    submitted = []
    observation = {}
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda request: (
            chats.append(request.url)
            if request.method == "POST" and request.url.endswith("/api/runs")
            else None
        ),
    )

    def hold_native_request(route):
        assert not submitted, "Only one native transcription is authorized."
        submitted.append(route.request)
        body = route.request.post_data_buffer
        multipart = PRIVATE / "native-dictation-multipart.bin"
        multipart.write_bytes(body)
        multipart.chmod(0o600)
        mime = route.request.headers["content-type"]
        message = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {mime}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
        )
        part = next(p for p in message.iter_parts() if p.get_filename())
        audio = part.get_payload(decode=True)
        assert part.get_content_type() == "audio/webm"
        path = PRIVATE / "native-dictation.webm"
        path.write_bytes(audio)
        path.chmod(0o600)
        duration = page.evaluate(
            """async encoded => {
                const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
                const audio = new AudioContext();
                const decoded = await audio.decodeAudioData(bytes.buffer);
                const seconds = decoded.duration;
                await audio.close();
                return seconds;
            }""",
            base64.b64encode(audio).decode(),
        )
        assert 2 < duration <= 30
        observation.update(
            audio_sha256=hashlib.sha256(audio).hexdigest(),
            multipart_sha256=hashlib.sha256(body).hexdigest(),
            audio_bytes=len(audio),
            duration_seconds=duration,
            mime=part.get_content_type(),
            filename=part.get_filename(),
            transport="Original Chromium MediaRecorder multipart request, continued unchanged.",
        )
        metadata = PRIVATE / "native-dictation-captured.json"
        metadata.write_text(json.dumps(observation, indent=2) + "\n")
        metadata.chmod(0o600)
        print("Native WebM captured and held; awaiting root release.", flush=True)
        deadline = time.monotonic() + 1200
        while not RELEASE.exists() and time.monotonic() < deadline:
            time.sleep(0.5)
        if not RELEASE.exists():
            route.abort()
            raise AssertionError("No release received; native request was not sent.")
        assert RELEASE.read_text().strip() == observation["audio_sha256"]
        route.continue_()

    page.route("**/api/transcribe", hold_native_request)
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="Start dictation", exact=True).click()
    expect(page.get_by_role("button", name="Transcribe recording", exact=True)).to_be_visible()
    page.wait_for_timeout(6200)
    page.screenshot(path=str(REPORT / "actual-native-microphone-recording.png"))
    page.get_by_role("button", name="Transcribe recording", exact=True).click(timeout=1250000)
    text = page.get_by_role("textbox", name="Message the advisor")
    expect(text).not_to_have_value("", timeout=1250000)
    transcript = text.input_value()
    assert all(word in transcript.lower() for word in ["portfolio", "allocation", "risk"])
    assert len(submitted) == 1 and not chats and not errors
    page.screenshot(path=str(REPORT / "actual-native-transcript-draft.png"))
    text.fill(transcript + " Please focus on concentration.")
    assert text.input_value().endswith("Please focus on concentration.")
    observation.update(transcript=transcript, paid_requests=1, chat_requests=0, page_errors=errors)
    (REPORT / "native-dictation-observations.json").write_text(json.dumps(observation, indent=2) + "\n")
    matrix_path = REPORT / "matrix.json"
    matrix = json.loads(matrix_path.read_text())
    item = next(f for f in matrix["features"] if f["id"] == "dictation_success")
    note = (
        "Actual Chromium microphone fixture → native MediaRecorder WebM → unchanged multipart "
        "API request → real OpenAI transcription → editable composer draft passed; no chat sent. "
        "The synthetic spoken input is a fixture; transport and provider response are genuine."
    )
    item.update(status="pass", note=note)
    item.setdefault("attempts", []).append({"status": "pass", "note": note})
    matrix_path.write_text(json.dumps(matrix, indent=2) + "\n")
    print("Native dictation passed; one real transcription, no chat submission.", flush=True)
    browser.close()
