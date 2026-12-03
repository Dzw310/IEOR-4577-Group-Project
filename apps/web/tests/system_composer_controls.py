"""Actual browser permission denial and free composer keyboard checks."""

import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--use-fake-device-for-media-stream"])
    context = browser.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = context.new_page()
    cdp = browser.new_browser_cdp_session()
    context_id = cdp.send("Target.getBrowserContexts")["browserContextIds"][0]
    cdp.send(
        "Browser.setPermission",
        {
            "permission": {"name": "microphone"},
            "setting": "denied",
            "origin": BASE,
            "browserContextId": context_id,
        },
    )
    posts = []
    page.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    composer = page.get_by_role("textbox", name="Message the advisor")
    composer.fill("")
    composer.press("Enter")
    expect(page.get_by_role("button", name="Send message", exact=True)).to_be_disabled()
    composer.fill("Review allocation")
    composer.press("Shift+Enter")
    composer.press_sequentially("and concentration")
    expect(composer).to_have_value("Review allocation\nand concentration")
    page.get_by_role("button", name="Start dictation", exact=True).click()
    assert (
        page.evaluate("async()=> (await navigator.permissions.query({name:'microphone'})).state") == "denied"
    )
    # This headless Chromium reports NotSupportedError under denied microphone
    # permission, so its honest UI fallback is Microphone unavailable.
    microphone_error = page.get_by_text(re.compile(r"^Microphone (access denied|unavailable)\.$"))
    expect(microphone_error).to_be_visible()
    expect(composer).to_have_value("Review allocation\nand concentration")
    expect(page.get_by_role("button", name="Start dictation", exact=True)).to_be_enabled()
    page.screenshot(path=str(REPORT / "actual-microphone-denied.png"))
    assert not posts
    observation = {
        "permission": "Browser microphone permission denied through CDP; runtime getUserMedia unchanged",
        "draft_preserved": True,
        "displayed_error": microphone_error.inner_text(),
        "shift_enter_multiline": True,
        "blank_enter_no_send": True,
        "post_requests": posts,
    }
    (REPORT / "composer-controls-observations.json").write_text(json.dumps(observation, indent=2) + "\n")
    path = REPORT / "matrix.json"
    matrix = json.loads(path.read_text())
    matrix["features"] = [f for f in matrix["features"] if f["id"] != "composer_keyboard_permission_error"]
    matrix["features"].append(
        {
            "id": "composer_keyboard_permission_error",
            "mode": "actual",
            "status": "pass",
            "note": "Actual browser microphone denial displays recoverable error and preserves draft. Shift+Enter adds newline; empty Enter never sends. No POST requests.",
        }
    )
    path.write_text(json.dumps(matrix, indent=2) + "\n")
    print("Actual composer keyboard and microphone denial passed; no POST requests.")
    browser.close()
