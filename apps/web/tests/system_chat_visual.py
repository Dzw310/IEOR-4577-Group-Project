"""Read-only real-chat table/selection visual regression. Never submits a run."""

import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"


def record(ident, status, note):
    path = REPORT / "matrix.json"
    matrix = json.loads(path.read_text())
    item = next(f for f in matrix["features"] if f["id"] == ident)
    item.update(status=status, note=note)
    item.setdefault("attempts", []).append({"status": status, "note": note})
    path.write_text(json.dumps(matrix, indent=2) + "\n")


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = context.new_page()
    posts = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    table = page.locator(".message-assistant .markdown-table").last
    expect(table).to_be_visible()
    table.scroll_into_view_if_needed()
    measurements = table.evaluate(
        """wrapper => ({
          width:wrapper.clientWidth, scroll:wrapper.scrollWidth,
          cells:[...wrapper.querySelectorAll('tbody td:nth-child(-n+2)')].map(el=>{
            const range=document.createRange();range.selectNodeContents(el);
            const rect=range.getBoundingClientRect();
            return {text:el.innerText,height:rect.height,line:parseFloat(getComputedStyle(el).lineHeight),
              whiteSpace:getComputedStyle(el).whiteSpace};
          })
        })"""
    )
    assert measurements["cells"]
    assert all(cell["height"] <= cell["line"] * 1.2 for cell in measurements["cells"])
    assert all(cell["whiteSpace"] == "nowrap" for cell in measurements["cells"])
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=str(REPORT / "actual-table-fixed-desktop.png"))
    selections = []
    paragraph = page.locator(".message-assistant .markdown p").filter(has=page.locator("strong")).last
    assert paragraph.count(), "Need actual rendered bold content for cross-node selection."
    for label, element in [
        ("formatted-paragraph", paragraph),
        ("table-row", table.locator("tbody tr").first),
    ]:
        element.scroll_into_view_if_needed()
        selected = element.evaluate(
            """element=>{const range=document.createRange();range.selectNodeContents(element);
              if(element.tagName==='P'&&element.nextElementSibling?.firstElementChild)
                range.setEndAfter(element.nextElementSibling.firstElementChild);
              const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
              element.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));
              return {text:selection.toString(),message:element.closest('[data-content-id]').dataset.contentId};}
            """
        )
        expect(page.locator(".selection-ask")).to_be_visible()
        page.screenshot(path=str(REPORT / f"actual-selection-{label}-before.png"))
        page.locator(".selection-ask").click()
        page.screenshot(path=str(REPORT / f"actual-selection-{label}-after.png"))
        expect(page.locator(".context-chip")).to_have_count(1)
        selections.append({"case": label, **selected, "chip": page.locator(".context-chip").inner_text()})
        page.screenshot(path=str(REPORT / f"actual-selection-{label}.png"))
        page.locator(".context-chip button").click()
        expect(page.locator(".context-chip")).to_have_count(0)
    page.set_viewport_size({"width": 390, "height": 844})
    if not page.locator(".advisor-open").count():
        page.get_by_role("button", name="Open advisor", exact=True).click()
    table.scroll_into_view_if_needed()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert table.evaluate("e=>e.clientWidth<=390")
    page.screenshot(path=str(REPORT / "actual-table-fixed-mobile.png"))
    page.get_by_role("button", name="Close advisor", exact=True).click()
    page.get_by_role("button", name="Proposal", exact=True).click()
    page.screenshot(path=str(REPORT / "actual-workbench-refined-mobile.png"))
    assert not re.search(r"[\u3400-\u9fff]", page.locator("body").inner_text())
    assert not posts and not errors
    record(
        "chat_table_readability",
        "pass",
        "Actual persisted model table now keeps asset names and numeric weights on one line, scrolls inside chat and causes no document overflow at 1440/390. Before/after screenshots retained.",
    )
    record(
        "selection_and_image_context",
        "partial",
        "Actual persisted Markdown bold paragraph and table-row selection attach visible context chips without submitting. Real upload path and deterministic message-image drag pass separately; actual persisted image drag awaits root image run.",
    )
    (REPORT / "chat-visual-observations.json").write_text(
        json.dumps(
            {"table": measurements, "selections": selections, "post_requests": posts, "page_errors": errors},
            indent=2,
        )
        + "\n"
    )
    print("Actual table and formatted-selection UI passed; no POST requests.")
    browser.close()
