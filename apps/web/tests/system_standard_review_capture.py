"""Read-only latest factual standard-review render after root confirms completion."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"
live = json.loads((ROOT / "reports/system-validation/live/full_review.json").read_text())
assert live["run"]["status"] == "completed"
sources = sorted({e["payload"].get("source", "") for e in live["events"] if e["type"] == "text_delta"})
assert "validated_review" in sources, (
    "Wait for the standard-review factual renderer; do not capture an older failed prose run."
)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        storage_state=str(ROOT / ".local/qa/frontend-session.json"),
        viewport={"width": 1440, "height": 900},
        reduced_motion="reduce",
    )
    page = context.new_page()
    mutations = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request",
        lambda r: mutations.append(r.url) if r.method in {"POST", "PUT", "PATCH", "DELETE"} else None,
    )
    before = context.request.get(BASE + "/api/dashboard").json()
    assert not before.get("active_run_id")
    assert [m for m in before["messages"] if m["role"] == "assistant"][-1]["content"] == live["run"][
        "result"
    ]["content"]
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    report = page.locator(".message-assistant").last
    expect(report).to_be_visible()

    def scroll_report(fraction):
        report.evaluate(
            """(el,fraction)=>{const box=el.closest('.advisor-conversation');const top=el.getBoundingClientRect().top-box.getBoundingClientRect().top+box.scrollTop;box.scrollTop=top-16+Math.max(0,el.offsetHeight-box.clientHeight+32)*fraction;}""",
            fraction,
        )

    tables = []
    for viewport in ["desktop", "mobile"]:
        if viewport == "mobile":
            page.set_viewport_size({"width": 390, "height": 844})
            if not page.locator(".advisor-open").count():
                page.get_by_role("button", name="Open advisor", exact=True).click()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for fraction, label in [(0, "top"), (0.5, "middle"), (1, "end")]:
            scroll_report(fraction)
            page.screenshot(path=str(REPORT / f"final-standard-review-{viewport}-{label}.png"))
        for table in report.locator(".markdown-table").all():
            dimensions = table.evaluate(
                "e=>({width:e.clientWidth,scrollWidth:e.scrollWidth,headers:[...e.querySelectorAll('th')].map(h=>h.innerText)})"
            )
            assert dimensions["width"] <= 390
            tables.append({"viewport": viewport, **dimensions})
            if dimensions["scrollWidth"] > dimensions["width"]:
                table.scroll_into_view_if_needed()
                table.evaluate("e=>e.scrollLeft=e.scrollWidth")
                page.screenshot(path=str(REPORT / f"final-standard-review-{viewport}-table-right.png"))
    after = context.request.get(BASE + "/api/dashboard").json()
    assert all(
        after[key] == before[key]
        for key in [
            "profile_version",
            "holdings_version",
            "portfolio_version",
            "target",
            "holdings",
            "cash",
            "layout",
        ]
    )
    assert not errors and not mutations
    observation = {
        "run_id": live["run"].get("id"),
        "text_sources": sources,
        "target_profile_version": before["target"]["profile_version"],
        "actual_profile_version": before["profile_version"],
        "table_measurements": tables,
        "semantic_verdict_separate": live.get("semantic_review"),
        "mutations": mutations,
        "page_errors": errors,
    }
    (REPORT / "standard-review-render-observations.json").write_text(json.dumps(observation, indent=2) + "\n")
    print(
        "Final standard-review desktop/mobile render captured without mutations; text source validated_review."
    )
    browser.close()
