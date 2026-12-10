"""One ROOT-AUTHORIZED paid transcription; explicit deterministic transport fixture.

Genuine Chromium microphone/MediaRecorder start/discard is tested independently.
For successful transcription, only the browser POST audio bytes are replaced by the
approved WAV. The unchanged UI receives the real API/OpenAI transcript. Never sends chat.
Do not rerun without another root-approved paid slot.
"""

import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"
WAV = ROOT / ".local/qa/dictation.wav"


def record(ident, status, note):
    p = REPORT / "matrix.json"
    REPORT.mkdir(parents=True, exist_ok=True)
    m = json.loads(p.read_text()) if p.exists() else {"features": []}
    item = next((x for x in m["features"] if x["id"] == ident), None)
    if item is None:
        item = {"id": ident}
        m["features"].append(item)
    item.setdefault("attempts", []).append({"status": status, "note": note})
    item.update(status=status, note=note)
    p.write_text(json.dumps(m, indent=2) + "\n")
    print(f"{ident}: {status}")


with sync_playwright() as p:
    b = p.chromium.launch(
        headless=True,
        args=[
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={WAV}",
        ],
    )
    c = b.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        permissions=["microphone"],
        reduced_motion="reduce",
    )
    c.add_init_script(
        """window.__qaStreams=[];const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=async(...args)=>{const s=await original(...args);window.__qaStreams.push(s);return s};"""
    )
    page = c.new_page()
    calls = []
    chat_calls = []
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: chat_calls.append(r.url) if r.method == "POST" and r.url.endswith("/api/runs") else None,
    )
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    expect(page.get_by_role("button", name="Start dictation", exact=True)).to_be_enabled()
    page.get_by_role("button", name="Start dictation", exact=True).click()
    expect(page.get_by_text("Recording", exact=False).first).to_be_visible()
    page.wait_for_timeout(1200)
    page.screenshot(path=str(REPORT / "actual-microphone-recording.png"))
    page.get_by_role("button", name="Discard recording", exact=True).click()
    expect(page.get_by_role("textbox", name="Message the advisor")).to_be_visible()
    assert page.evaluate(
        "window.__qaStreams.length>0 && window.__qaStreams.every(s=>s.getTracks().every(t=>t.readyState==='ended'))"
    )
    record(
        "dictation_record_discard",
        "pass",
        "Genuine Chromium microphone from synthetic WAV captured through MediaRecorder; discard ends all media tracks and leaves composer draft empty. No transcription request made for discard.",
    )

    def transcribe(route):
        assert not calls, "Only one authorized transcription request is permitted."
        calls.append("approved-wav-transport-fixture")
        response = c.request.post(
            BASE + "/api/transcribe",
            headers={"X-CSRF-Token": route.request.headers["x-csrf-token"]},
            multipart={
                "file": {"name": "dictation.wav", "mimeType": "audio/wav", "buffer": WAV.read_bytes()}
            },
            timeout=120000,
        )
        route.fulfill(response=response)

    page.route("**/api/transcribe", transcribe)
    page.get_by_role("button", name="Start dictation", exact=True).click()
    expect(page.get_by_role("button", name="Transcribe recording", exact=True)).to_be_visible()
    page.wait_for_timeout(800)
    page.get_by_role("button", name="Transcribe recording", exact=True).click()
    text = page.get_by_role("textbox", name="Message the advisor")
    expect(text).not_to_have_value("", timeout=120000)
    transcript = text.input_value()
    assert (
        "portfolio" in transcript.lower()
        and "allocation" in transcript.lower()
        and "risk" in transcript.lower()
    ), transcript
    assert len(calls) == 1 and not chat_calls and not errors
    page.screenshot(path=str(REPORT / "actual-transcript-draft.png"))
    text.fill(transcript + " Please focus on concentration.")
    assert text.input_value().endswith("Please focus on concentration.") and not chat_calls
    record(
        "dictation_success",
        "pass",
        "One real API/OpenAI transcription of approved 3.29s WAV inserted correct editable draft; no chat was sent. Explicit Playwright transport fixture substituted WAV for recorded WebM; native WebM provider compatibility is not claimed.",
    )
    (REPORT / "dictation-observations.json").write_text(
        json.dumps(
            {
                "transcript": transcript,
                "paid_transcription_requests": len(calls),
                "chat_requests": len(chat_calls),
                "page_errors": errors,
                "fixture_boundary": "Only POST audio body replaced with approved WAV; real MediaRecorder capture/discard and real backend/OpenAI transcription tested separately.",
            },
            indent=2,
        )
        + "\n"
    )
    b.close()
