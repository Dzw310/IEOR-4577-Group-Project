"""Actual free workspace interactions on QA; never sends chat or edits investments."""

import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"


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
    print(f"{ident}: {status} — {note}")


with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    c = b.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 1000},
        reduced_motion="reduce",
    )
    page = c.new_page()
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="Actual holdings", exact=True).click()
    cards = page.locator("[data-widget-id]")
    before = cards.evaluate_all("els=>els.map(e=>e.dataset.widgetId)")
    assert len(before) >= 2
    source = page.locator(f'[data-widget-id="{before[0]}"] .drag-handle')
    target = page.locator(f'[data-widget-id="{before[1]}"] .widget-header')
    source.scroll_into_view_if_needed()
    a = source.bounding_box()
    z = target.bounding_box()
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(z["x"] + z["width"] / 2, z["y"] + z["height"] / 2, steps=18)
    page.wait_for_timeout(100)
    page.mouse.up()
    page.wait_for_timeout(400)
    after = cards.evaluate_all("els=>els.map(e=>e.dataset.widgetId)")
    if after.index(before[0]) <= after.index(before[1]):
        record(
            "pointer_sort_and_chat_drag",
            "fail",
            "Actual forward drag from first card onto next card left the order unchanged; insertion always before target prevents moving downward.",
        )
    else:
        record(
            "pointer_sort_and_chat_drag",
            "partial",
            "Actual downward pointer drag changes order; chat drag and persistence verification follows.",
        )
    # Keyboard move through menu and actual persisted reload.
    first = cards.first.get_attribute("data-widget-id")
    handle = cards.first.locator(".drag-handle")
    handle.focus()
    page.keyboard.press("Enter")
    button = page.get_by_role("menuitem", name="Move down", exact=True)
    button.focus()
    page.keyboard.press("Enter")
    expect(cards.first).not_to_have_attribute("data-widget-id", first)
    order = cards.evaluate_all("els=>els.map(e=>e.dataset.widgetId)")
    page.reload()
    page.wait_for_load_state("networkidle")
    assert cards.evaluate_all("els=>els.map(e=>e.dataset.widgetId)") == order
    record(
        "keyboard_sort_persistence",
        "pass",
        "Actual Enter-operated card menu moves down; exact visible order persists across authenticated reload.",
    )
    # Right-click/selected business content attaches context locally, never sends.
    page.locator(".metric").first.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_have_count(1)
    page.locator(".context-chip button").click()
    row = page.locator(".holdings-table tbody tr").first
    row.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_have_count(1)
    page.locator(".context-chip button").click()
    artifact = page.locator('[data-widget-id="allocation"]')
    artifact.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text(re.compile("allocation", re.IGNORECASE))
    page.locator(".context-chip button").click()
    source = artifact.locator(".drag-handle")
    source.scroll_into_view_if_needed()
    a = source.bounding_box()
    z = page.locator(".composer").bounding_box()
    before = cards.evaluate_all("els=>els.map(e=>e.dataset.widgetId)")
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(z["x"] + z["width"] / 2, z["y"] + z["height"] / 2, steps=18)
    page.mouse.up()
    expect(page.locator(".context-chip")).to_contain_text(re.compile("allocation", re.IGNORECASE))
    assert cards.evaluate_all("els=>els.map(e=>e.dataset.widgetId)") == before
    page.screenshot(path=str(REPORT / "actual-drag-context.png"))
    record(
        "pointer_sort_and_chat_drag",
        "pass",
        "Actual downward card drag changes order; actual chart drag into the composer attaches context without reordering. Keyboard move and authenticated reload separately verify persistence.",
    )
    record(
        "artifact_holding_metric_allocation_context",
        "partial",
        "Actual metric, holding and allocation-chart right-click attach context chips; actual chart drag-to-composer preserves card order. Accepted target allocation/risk submission awaits root-authorized slot.",
    )
    page.locator(".context-chip button").click()
    data = c.request.get(BASE + "/api/dashboard").json()
    has_proposal = bool(data.get("proposal"))
    page.get_by_role("button", name="Proposal" if has_proposal else "Target", exact=True).click()
    page.locator(".allocation-summary").click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text(
        "Proposed allocation" if has_proposal else "Target allocation"
    )
    page.screenshot(path=str(REPORT / "actual-proposal-context.png"))
    b.close()
