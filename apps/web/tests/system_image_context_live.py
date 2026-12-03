"""ONE ROOT-AUTHORIZED paid re-question about an existing owned image.

No upload or pixel substitution. Uses the real persisted chart from the earlier
image workflow, exercises drag and right-click, then submits exactly one image ref.
"""

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root-authorized", required=True, action="store_true")
parser.parse_args()
assert not (REPORT / "actual-image-context-observations.json").exists(), "No automatic paid rerun."

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = context.new_page()
    requests = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda request: (
            requests.append({"url": request.url, "body": request.post_data_json})
            if request.method == "POST" and request.url.endswith("/api/runs")
            else None
        ),
    )
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    before = context.request.get(BASE + "/api/dashboard").json()
    assert not before.get("active_run_id")
    message = next(
        m
        for m in before["messages"]
        if m.get("attachment_ids") and "which asset has the largest risk contribution" in m["content"]
    )
    upload_id = message["attachment_ids"][0]
    img = page.locator(f'[data-content-id="{message["id"]}"] img').first
    img.scroll_into_view_if_needed()
    img.evaluate("e=>e.decode()")
    assert img.evaluate("e=>e.complete && e.naturalWidth>0")
    source = img.bounding_box()
    target = page.locator(".composer").bounding_box()
    page.mouse.move(source["x"] + source["width"] / 2, source["y"] + source["height"] / 2)
    page.mouse.down()
    page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2, steps=18)
    expect(page.locator(".drag-ghost")).to_be_visible()
    page.mouse.up()
    expect(page.locator(".context-chip")).to_contain_text("Attached image")
    page.screenshot(path=str(REPORT / "actual-owned-image-drag.png"))
    page.get_by_role("button", name="Remove Attached image reference", exact=True).click()
    img.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text("Attached image")
    composer = page.get_by_role("textbox", name="Message the advisor")
    composer.fill(
        "Read the selected image only. Give a two-row Markdown table with columns Asset and Risk contribution for AAPL and MSFT, using their displayed percentages. Do not use live holdings or portfolio allocations."
    )
    with page.expect_response(
        lambda response: response.url.endswith("/api/runs") and response.request.method == "POST"
    ) as started:
        page.get_by_role("button", name="Send message", exact=True).click()
    response = started.value
    assert response.ok, f"Submission failed: HTTP {response.status}"
    run_id = response.json()["run_id"]
    assert len(requests) == 1 and requests[0]["body"]["context_refs"] == [{"kind": "image", "id": upload_id}]
    assert not requests[0]["body"].get("attachment_ids"), (
        "Existing image must resolve via its ref, not a new upload."
    )
    deadline = time.monotonic() + 600
    run = {}
    while time.monotonic() < deadline:
        run = context.request.get(BASE + f"/api/runs/{run_id}").json()
        if run["status"] in {"completed", "failed", "cancelled"}:
            break
        page.wait_for_timeout(300)
    assert run.get("status") == "completed", run.get("error") or run.get("status")
    expect(page.get_by_role("button", name="Send message", exact=True)).to_be_visible(timeout=10000)
    page.wait_for_timeout(500)
    output = run["result"]["content"]
    accurate = all(value in output for value in ["AAPL", "22.27", "MSFT", "19.27"])
    after = context.request.get(BASE + "/api/dashboard").json()
    assert (
        after["holdings"] == before["holdings"]
        and after["cash"] == before["cash"]
        and after["target"] == before["target"]
    )
    page.screenshot(path=str(REPORT / "actual-owned-image-response.png"))
    assert len(requests) == 1 and not errors
    result = {
        "run": run,
        "submitted": requests[0]["body"],
        "existing_image_id": upload_id,
        "accurate_displayed_percentages": accurate,
        "actual_holdings_unchanged": True,
        "page_errors": errors,
    }
    (REPORT / "actual-image-context-observations.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"completed": True, "accurate_displayed_percentages": accurate, "paid_requests": 1}))
    assert accurate, "Image answer was not numerically correct; no automatic retry."
    path = REPORT / "matrix.json"
    matrix = json.loads(path.read_text())
    item = next(f for f in matrix["features"] if f["id"] == "selection_and_image_context")
    note = "Actual persisted Markdown cross-node/table selection passes. Actual existing owned image drag/right-click submits exact kind=image ref with no new upload; provider reads AAPL22.27% and MSFT19.27% from pixels, not earlier NVDA answer. External links explicitly remain text-only."
    item.update(status="pass", note=note)
    item.setdefault("attempts", []).append({"status": "pass", "note": note})
    path.write_text(json.dumps(matrix, indent=2) + "\n")
    browser.close()
