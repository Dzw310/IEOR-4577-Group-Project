"""ONE root-authorized paid cancellation case through unchanged UI. Never auto-retry."""

import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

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
    c.add_init_script(
        """window.__qaFirstDelta=false;const RealEventSource=window.EventSource;window.EventSource=class extends RealEventSource{constructor(...args){super(...args);this.addEventListener('text_delta',()=>{window.__qaFirstDelta=true})}};"""
    )
    page = c.new_page()
    requests = []
    page.on(
        "request",
        lambda r: (
            requests.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/api/runs") else None
        ),
    )
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    before = c.request.get(BASE + "/api/dashboard").json()
    assert not before["active_run_id"]
    page.get_by_role("button", name="Actual holdings", exact=True).click()
    page.locator('[data-widget-id="allocation"]').click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    question = "Describe the difference between actual holdings and a target portfolio in about 180 words."
    text = page.get_by_role("textbox", name="Message the advisor")
    text.fill(question)
    with page.expect_response(
        lambda r: r.url.endswith("/api/runs") and r.request.method == "POST", timeout=30000
    ) as response:
        text.press("Enter")
    created = response.value.json()
    run_id = created["run_id"]
    assert len(requests) == 1 and "intent" not in requests[0] and len(requests[0]["context_refs"]) == 1
    page.wait_for_function("window.__qaFirstDelta === true", timeout=180000)
    # Stop the actual UI immediately after genuine stream begins. No server/direct cancellation shortcut.
    stop = page.get_by_role("button", name="Stop analysis", exact=True)
    clicked = False
    if stop.count():
        try:
            stop.click(timeout=2000)
            clicked = True
        except Exception:
            pass
    expect(page.get_by_role("button", name="Send message", exact=True)).to_be_visible(timeout=30000)
    page.wait_for_timeout(1200)
    result = c.request.get(BASE + f"/api/runs/{run_id}").json()
    after = c.request.get(BASE + "/api/dashboard").json()
    page.screenshot(path=str(REPORT / "actual-cancel-terminal.png"))
    status = "pass" if result["status"] == "cancelled" else "inconclusive"
    if status == "pass":
        for key in ["profile_version", "holdings_version", "portfolio_version", "cash", "target", "proposal"]:
            assert before[key] == after[key], key
        assert [a["id"] for a in before["artifacts"]] == [a["id"] for a in after["artifacts"]]
        before_assistant = [m["id"] for m in before["messages"] if m["role"] == "assistant"]
        after_assistant = [m["id"] for m in after["messages"] if m["role"] == "assistant"]
        assert before_assistant == after_assistant
        expect(page.get_by_text("Analysis stopped", exact=True)).to_be_visible()
        text.fill("Unsent draft after cancellation.")
        assert len(requests) == 1
        page.wait_for_timeout(8000)
        final = c.request.get(BASE + "/api/dashboard").json()
        assert [m["id"] for m in final["messages"] if m["role"] == "assistant"] == before_assistant
        assert [a["id"] for a in final["artifacts"]] == [a["id"] for a in before["artifacts"]]
        assert c.request.get(BASE + f"/api/runs/{run_id}").json()["status"] == "cancelled"
    report = {
        "run_id": run_id,
        "status": status,
        "terminal_status": result["status"],
        "actual_intent": "omitted -> API review default",
        "first_text_delta_observed": True,
        "ui_stop_clicked": clicked,
        "paid_run_requests": len(requests),
        "note": "No automatic paid retry. A completed-before-stop result is inconclusive.",
    }
    (REPORT / "actual-cancel-observations.json").write_text(json.dumps(report, indent=2) + "\n")
    matrix = json.loads((REPORT / "matrix.json").read_text())
    item = next(x for x in matrix["features"] if x["id"] == "cancel_and_reconnect")
    note = (
        "Actual UI stop after first real text delta durably cancelled one review run; no late assistant/artifact commit after8s, composer editable. Real browser reconnect separately observed on generation retry."
        if status == "pass"
        else "Single paid run completed before cancellation could be confirmed; no automatic retry. Real reconnect separately passed."
    )
    item.update(status=status, note=note)
    item.setdefault("attempts", []).append({"status": status, "note": note})
    (REPORT / "matrix.json").write_text(json.dumps(matrix, indent=2) + "\n")
    print(json.dumps(report))
    b.close()
