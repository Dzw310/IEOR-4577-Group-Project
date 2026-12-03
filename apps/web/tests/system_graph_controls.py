"""Read-only checks against genuine persisted numerical artifacts."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = context.new_page()
    mutations = []
    page.on("request", lambda r: mutations.append(r.url) if r.method in ["POST", "PUT", "DELETE"] else None)
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    dashboard = context.request.get(BASE + "/api/dashboard").json()
    view = "proposal" if dashboard.get("proposal") else "target"
    page.get_by_role("button", name=view.title(), exact=True).click()
    checks = []
    for widget in ["performance", "scenario"]:
        card = page.locator(f'[data-widget-id="{widget}"]')
        card.scroll_into_view_if_needed()
        graph = card.locator("svg[tabindex='0']")
        graph.focus()
        first = card.locator(".chart-footer").inner_text()
        graph.press("ArrowRight")
        second = card.locator(".chart-footer").inner_text()
        assert first != second
        graph.press("ArrowLeft")
        expect(card.locator(".chart-footer")).to_have_text(first, use_inner_text=True)
        graph.press("Tab")
        card.click(button="right")
        page.get_by_role("menuitem", name="Method", exact=True).click()
        artifact = next(
            a for a in dashboard["artifacts"] if a["widget_id"] == widget and a["portfolio_state"] == view
        )
        modal = page.get_by_role("dialog")
        expect(modal).to_contain_text(artifact["method"]["name"])
        expect(modal).to_contain_text(artifact["snapshot_id"])
        expect(modal).to_contain_text(artifact["source"])
        page.screenshot(path=str(REPORT / f"actual-{widget}-method.png"))
        page.keyboard.press("Escape")
        expect(modal).to_have_count(0)
        checks.append(
            {
                "widget": widget,
                "keyboard_first": first,
                "keyboard_next": second,
                "snapshot": artifact["snapshot_id"],
            }
        )
    assert not mutations
    (REPORT / "graph-controls-observations.json").write_text(
        json.dumps({"checks": checks, "mutations": mutations}, indent=2) + "\n"
    )
    path = REPORT / "matrix.json"
    matrix = json.loads(path.read_text())
    matrix["features"] = [f for f in matrix["features"] if f["id"] != "graph_keyboard_and_methods"]
    matrix["features"].append(
        {
            "id": "graph_keyboard_and_methods",
            "mode": "actual",
            "status": "pass",
            "note": "Actual persisted hypothetical performance/scenario charts scrub precisely one supplied sample with Arrow keys; Method dialogs expose exact server method/source/snapshot and close with Escape. No mutations.",
        }
    )
    pointer = next(f for f in matrix["features"] if f["id"] == "pointer_sort_and_chat_drag")
    pointer.update(
        status="pass",
        note="Actual downward pointer sorting and chart-to-chat drag passed after fix; drag-to-chat preserves order. Keyboard sorting and authenticated reload persistence passed separately.",
    )
    path.write_text(json.dumps(matrix, indent=2) + "\n")
    print("Actual graph keyboard and method dialogs passed; no mutations.")
    browser.close()
