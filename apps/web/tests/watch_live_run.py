"""Observe root-coordinated real model run; never starts/cancels a run."""

import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    c = b.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = c.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    deadline = time.monotonic() + 900
    active = None
    while time.monotonic() < deadline:
        try:
            response = c.request.get(BASE + "/api/dashboard", timeout=5000)
            if response.status != 200:
                page.wait_for_timeout(1000)
                continue
            data = response.json()
        except Exception:
            page.wait_for_timeout(1000)
            continue
        active = data.get("active_run_id")
        if active:
            break
        page.wait_for_timeout(1000)
    if not active:
        print("No active root-coordinated run observed within fifteen minutes. No model call started.")
        b.close()
        raise SystemExit(2)
    page.goto(BASE)
    page.wait_for_selector(".activity-panel", timeout=30000)
    page.screenshot(path=str(REPORT / "actual-live-in-progress.png"))
    statuses = []
    reconnected = False
    stream_capture = False
    deadline = time.monotonic() + 360
    while time.monotonic() < deadline:
        working = page.get_by_role("button", name="Stop analysis", exact=True).count() > 0
        if not working:
            break
        statuses = page.locator(".activity-panel").inner_text()
        if not reconnected and page.locator(".tool-event").count() > 0:
            c.set_offline(True)
            page.wait_for_timeout(900)
            page.screenshot(path=str(REPORT / "actual-live-reconnecting.png"))
            c.set_offline(False)
            reconnected = True
        if page.locator(".stream-caret").count() and not stream_capture:
            page.screenshot(path=str(REPORT / "actual-live-streaming.png"))
            stream_capture = True
        page.wait_for_timeout(400)
    page.wait_for_timeout(1000)
    page.screenshot(path=str(REPORT / "actual-live-terminal.png"))
    suggestion = (
        page.locator(".ghost-question").inner_text() if page.locator(".ghost-question").count() else ""
    )
    accepted_suggestion = False
    if suggestion:
        composer = page.get_by_role("textbox", name="Message the advisor")
        composer.focus()
        composer.press("Tab")
        accepted_suggestion = composer.input_value() == suggestion
        assert accepted_suggestion
        page.screenshot(path=str(REPORT / "actual-followup-tab.png"))
        composer.fill("")
    result = c.request.get(BASE + f"/api/runs/{active}").json()
    data = c.request.get(BASE + "/api/dashboard").json()
    if data.get("proposal"):
        page.get_by_role("button", name="Proposal", exact=True).click()
        page.screenshot(path=str(REPORT / "actual-proposal-desktop.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    if page.locator(".advisor-open").count():
        page.get_by_role("button", name="Close advisor", exact=True).click()
    page.screenshot(path=str(REPORT / "actual-proposal-mobile.png"))
    page.get_by_role("button", name="Open advisor", exact=True).click()
    page.screenshot(path=str(REPORT / "actual-live-advisor-mobile.png"))
    report = {
        "run_id": active,
        "status": result.get("status"),
        "reconnect_attempted": reconnected,
        "stream_capture": stream_capture,
        "followup_tab_accepted": accepted_suggestion,
        "terminal_error": result.get("error"),
        "proposal_present": bool(data.get("proposal")),
        "artifact_count": len(data.get("artifacts", [])),
        "activities_seen": statuses,
        "page_errors": errors,
        "scope": "Observed root-started run only. No send/cancel/accept mutation from watcher.",
    }
    (REPORT / "actual-live-observations.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: report[k]
                for k in [
                    "status",
                    "reconnect_attempted",
                    "stream_capture",
                    "proposal_present",
                    "artifact_count",
                    "page_errors",
                ]
            }
        )
    )
    b.close()
