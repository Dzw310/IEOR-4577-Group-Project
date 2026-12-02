"""ONE ROOT-AUTHORIZED UI acceptance and paid context explanation.

Run only after root approves a semantically checked generated/refined proposal.
No automatic retry. Browser uses real UI POST/SSE; requests are observed only.
"""

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"
QUESTION = (
    "Give only a Markdown table with columns Asset and Variance share (%), copying every row "
    "from the selected risk chart. Use two decimal places; do not add allocations or recommendations."
)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root-authorized", action="store_true", required=True)
parser.parse_args()
assert not (REPORT / "actual-accepted-context-observations.json").exists(), "No automatic rerun."


def record(ident, note):
    path = REPORT / "matrix.json"
    matrix = json.loads(path.read_text())
    item = next(f for f in matrix["features"] if f["id"] == ident)
    item.update(status="pass", note=note)
    item.setdefault("attempts", []).append({"status": "pass", "note": note})
    path.write_text(json.dumps(matrix, indent=2) + "\n")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = context.new_page()
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda request: (
            requests.append({"url": request.url, "body": request.post_data_json})
            if request.method == "POST"
            and (request.url.endswith("/api/runs") or request.url.endswith("/accept"))
            else None
        ),
    )
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    before = context.request.get(BASE + "/api/dashboard").json()
    assert before["proposal"] and not before.get("active_run_id")
    page.get_by_role("button", name="Proposal", exact=True).click()
    page.get_by_role("button", name="Save as target", exact=True).click()
    expect(page.get_by_role("button", name="Target", exact=True)).to_have_attribute("aria-pressed", "true")
    accepted = context.request.get(BASE + "/api/dashboard").json()
    assert accepted["target"]["weights"] == before["proposal"]["weights"]
    assert accepted["proposal"] is None
    assert accepted["holdings"] == before["holdings"] and accepted["cash"] == before["cash"]
    risk = next(
        a for a in accepted["artifacts"] if a["widget_id"] == "risk" and a["portfolio_state"] == "target"
    )
    assert not any(a["portfolio_state"] == "proposal" for a in accepted["artifacts"])
    page.locator(".drag-handle").first.click()
    page.get_by_role("menuitem", name="Reset layout", exact=True).click()
    expect(page.locator("[data-widget-id]").first).to_have_attribute("data-widget-id", "performance")
    page.screenshot(path=str(REPORT / "actual-accepted-target-desktop.png"))
    page.get_by_role("button", name="Review reminders", exact=False).click()
    for notice in accepted.get("notices", []):
        expect(page.locator(".notice-popover")).to_contain_text(notice["title"])
    page.screenshot(path=str(REPORT / "actual-accepted-target-reminders.png"))
    page.keyboard.press("Escape")
    page.locator(".allocation-summary").click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    page.locator('[data-widget-id="risk"]').click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    row = page.locator(".message-assistant .markdown-table tbody tr").last
    row.scroll_into_view_if_needed()
    selection = row.evaluate(
        """element=>{const range=document.createRange();range.selectNodeContents(element);
        const selected=getSelection();selected.removeAllRanges();selected.addRange(range);
        element.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));
        return {text:selected.toString(),id:element.closest('[data-content-id]').dataset.contentId};}"""
    )
    expect(page.locator(".selection-ask")).to_be_visible()
    page.locator(".selection-ask").click()
    expect(page.locator(".context-chip")).to_have_count(3)
    composer = page.get_by_role("textbox", name="Message the advisor")
    composer.fill(QUESTION)
    page.screenshot(path=str(REPORT / "actual-risk-context-draft.png"))
    with page.expect_response(
        lambda response: response.url.endswith("/api/runs") and response.request.method == "POST"
    ) as started:
        page.get_by_role("button", name="Send message", exact=True).click()
    response = started.value
    assert response.ok, f"Run submission failed: HTTP {response.status}"
    run_id = response.json()["run_id"]
    body = next(r["body"] for r in requests if r["url"].endswith("/api/runs"))
    expected_refs = [
        {"kind": "allocation", "id": accepted["target"]["id"], "revision": accepted["target"]["version"]},
        {
            "kind": "artifact",
            "id": risk["id"],
            "revision": risk["revision"],
            "snapshot_id": risk["snapshot_id"],
        },
        {"kind": "selection", "id": selection["id"], "text": selection["text"].strip()},
    ]
    assert body["context_refs"] == expected_refs
    deadline = time.monotonic() + 600
    stream_seen = False
    run = {}
    while time.monotonic() < deadline:
        run = context.request.get(BASE + f"/api/runs/{run_id}").json()
        if page.locator(".stream-caret").count() and not stream_seen:
            stream_seen = True
            page.screenshot(path=str(REPORT / "actual-risk-context-streaming.png"))
        if run["status"] in {"completed", "failed", "cancelled"}:
            break
        page.wait_for_timeout(250)
    assert run.get("status") == "completed", run.get("error") or run.get("status")
    expect(page.get_by_role("button", name="Send message", exact=True)).to_be_visible(timeout=10000)
    page.wait_for_timeout(600)
    after = context.request.get(BASE + "/api/dashboard").json()
    output = run["result"]["content"]
    accurate = all(
        row["symbol"] in output and f"{row['actual'] * 100:.2f}" in output for row in risk["data"]["rows"]
    )
    assert after["holdings"] == accepted["holdings"] and after["cash"] == accepted["cash"]
    assert after["target"] == accepted["target"] and after["proposal"] is None
    page.screenshot(path=str(REPORT / "actual-risk-context-response.png"))
    ghost = page.locator(".ghost-question")
    expect(ghost).to_be_visible()
    question = ghost.inner_text()
    composer.focus()
    composer.press("Tab")
    expect(composer).to_have_value(question)
    page.screenshot(path=str(REPORT / "actual-followup-tab.png"))
    composer.fill("")
    assert len([r for r in requests if r["url"].endswith("/api/runs")]) == 1
    assert not errors
    result = {
        "run": run,
        "submitted": body,
        "expected_refs": expected_refs,
        "expected_risk_rows": risk["data"]["rows"],
        "risk_rows_accurate": accurate,
        "stream_seen": stream_seen,
        "followup_tab": True,
        "page_errors": errors,
        "accepted_weights": accepted["target"]["weights"],
        "notices": accepted.get("notices", []),
        "actual_holdings_unchanged": True,
    }
    (REPORT / "actual-accepted-context-observations.json").write_text(json.dumps(result, indent=2) + "\n")
    record(
        "actual_target_proposal",
        "Actual UI accepted root-approved refined proposal; target weights match, proposal and proposal charts clear, actual quantities/cash stay unchanged.",
    )
    record(
        "artifact_holding_metric_allocation_context",
        "Actual UI submitted exact accepted allocation id/version, target risk artifact id/revision/snapshot, and persisted rendered table selection; server accepted all3 references. Metric/holding context actions separately verified.",
    )
    record(
        "followup_tab",
        "After real streamed advisor completion, actual generated gray suggestion accepted with Tab into editable draft; draft cleared and no second request sent.",
    )
    record(
        "review_and_drift_reminders",
        "After actual target acceptance, server-computed reminder titles match actual bell popover. Fixture due/drift cases and backend threshold/cadence regressions cover alternative states.",
    )
    print(
        json.dumps(
            {
                "completed": True,
                "accurate_risk_rows": accurate,
                "stream_seen": stream_seen,
                "followup_tab": True,
                "requests": len(requests),
            }
        )
    )
    assert accurate, (
        "Persisted response did not copy every selected risk value accurately; do not retry automatically."
    )
    browser.close()
