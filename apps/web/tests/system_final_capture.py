"""Final read-only rendered review after root restores QA profile/current charts."""

import json
import re
import shutil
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
    errors = []
    image_checks = []
    image_responses = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "response",
        lambda r: (
            image_responses.append({"path": r.url.split(BASE)[-1], "status": r.status})
            if "/api/uploads/" in r.url
            else None
        ),
    )

    def wait_visible_images():
        for img in page.locator("img").all():
            visible = img.evaluate(
                """e=>{const r=e.getBoundingClientRect();const c=e.closest('.advisor-conversation')?.getBoundingClientRect()??{left:0,top:0,right:innerWidth,bottom:innerHeight};return getComputedStyle(e).visibility==='visible'&&r.width>0&&r.height>0&&r.bottom>Math.max(0,c.top)&&r.top<Math.min(innerHeight,c.bottom)&&r.right>Math.max(0,c.left)&&r.left<Math.min(innerWidth,c.right)}"""
            )
            if not visible:
                continue
            initial = img.evaluate("e=>({complete:e.complete,naturalWidth:e.naturalWidth})")
            img.evaluate("e=>e.decode()")
            decoded = img.evaluate(
                "e=>({src:e.getAttribute('src'),complete:e.complete,naturalWidth:e.naturalWidth,naturalHeight:e.naturalHeight,objectFit:getComputedStyle(e).objectFit})"
            )
            assert decoded["complete"] and decoded["naturalWidth"] > 0
            image_checks.append({"initial": initial, "decoded": decoded})

    page.on(
        "request",
        lambda r: mutations.append(r.url) if r.method in {"POST", "PATCH", "PUT", "DELETE"} else None,
    )
    before = context.request.get(BASE + "/api/dashboard").json()
    assert not before.get("active_run_id") and before.get("target") and not before.get("proposal")
    target_artifacts = [a for a in before["artifacts"] if a["portfolio_state"] == "target"]
    assert {a["widget_id"] for a in target_artifacts} >= {"performance", "scenario", "risk"}
    assert all(a["profile_version"] == before["target"]["profile_version"] for a in target_artifacts)
    assert all(a["portfolio_version"] == before["target"]["version"] for a in target_artifacts)
    actual_artifacts = [a for a in before["artifacts"] if a["portfolio_state"] == "actual"]
    assert all(a["profile_version"] == before["profile_version"] for a in actual_artifacts)
    invested = sum(h["value"] for h in before["holdings"])
    actual_weights = {h["symbol"]: h["value"] / invested for h in before["holdings"]}
    target_weights = before["target"]["weights"]
    expected_drift = max(
        abs(actual_weights.get(symbol, 0) - target_weights.get(symbol, 0))
        for symbol in actual_weights.keys() | target_weights.keys()
    )
    drift_notice = next(n for n in before["notices"] if n["kind"] == "allocation_drift")
    assert abs(drift_notice["max_drift"] - expected_drift) < 1e-8
    assert "Cash" not in drift_notice.get("symbols", [])
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="Target", exact=True).click()
    expect(
        page.locator(".holdings-table").get_by_role("columnheader", name="Account weight", exact=True)
    ).to_be_visible()
    expect(
        page.locator(".holdings-table").get_by_role("columnheader", name="Invested target", exact=True)
    ).to_be_visible()
    answer = page.locator(".message-assistant").filter(has_text="Variance share").last
    if answer.count():
        answer.scroll_into_view_if_needed()
    if (REPORT / "final-target-desktop.png").exists() and not (
        REPORT / "final-target-desktop-predecode.png"
    ).exists():
        shutil.copy2(REPORT / "final-target-desktop.png", REPORT / "final-target-desktop-predecode.png")
    wait_visible_images()
    page.screenshot(path=str(REPORT / "final-target-desktop.png"))
    for widget in ["scenario", "risk"]:
        page.locator(f'[data-widget-id="{widget}"]').screenshot(
            path=str(REPORT / f"final-target-{widget}.png")
        )
    page.locator('[data-widget-id="holdings"]').screenshot(path=str(REPORT / "final-holdings-target.png"))
    page.get_by_role("button", name="Actual holdings", exact=True).click()
    allocation = page.locator('[data-widget-id="allocation"]')
    allocation.scroll_into_view_if_needed()
    expect(allocation).to_contain_text("Invested allocation")
    allocation.screenshot(path=str(REPORT / "final-invested-allocation.png"))
    allocation.click(button="right")
    page.get_by_role("menuitem", name="Method", exact=True).click()
    method = page.get_by_role("dialog")
    expect(method).to_contain_text(re.compile("cash", re.IGNORECASE))
    page.screenshot(path=str(REPORT / "final-allocation-method.png"))
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Review reminders", exact=False).click()
    for notice in before.get("notices", []):
        expect(page.locator(".notice-popover")).to_contain_text(notice["title"])
    page.screenshot(path=str(REPORT / "final-reminders-desktop.png"))
    page.keyboard.press("Escape")
    remote = page.locator(
        '.message img[src="https://raw.githubusercontent.com/python-pillow/Pillow/main/Tests/images/hopper.png"]'
    ).first
    if remote.count():
        remote.scroll_into_view_if_needed()
        remote.evaluate("e=>e.decode()")
        a = remote.bounding_box()
        z = page.locator(".composer").bounding_box()
        page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
        page.mouse.down()
        page.mouse.move(z["x"] + z["width"] / 2, z["y"] + z["height"] / 2, steps=18)
        page.mouse.up()
        expect(page.locator(".context-chip")).to_contain_text("Image")
        page.screenshot(path=str(REPORT / "final-https-image-context.png"))
        page.locator(".context-chip button").click()
        remote.click(button="right")
        page.get_by_role("menuitem", name="Ask AI", exact=True).click()
        expect(page.locator(".context-chip")).to_contain_text("Image")
        page.locator(".context-chip button").click()
    page.get_by_role("button", name="Target", exact=True).click()
    page.locator('[data-widget-id="performance"]').scroll_into_view_if_needed()
    page.set_viewport_size({"width": 390, "height": 844})
    if page.locator(".advisor-open").count():
        page.get_by_role("button", name="Close advisor", exact=True).click()
    page.locator(".workspace-toolbar").scroll_into_view_if_needed()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=str(REPORT / "final-target-mobile.png"))
    page.locator('[data-widget-id="performance"]').scroll_into_view_if_needed()
    page.screenshot(path=str(REPORT / "final-chart-mobile.png"))
    page.get_by_role("button", name="Open advisor", exact=True).click()
    if answer.count():
        answer.scroll_into_view_if_needed()
    wait_visible_images()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=str(REPORT / "final-advisor-mobile.png"))
    assert not re.search(r"[\u3400-\u9fff]", page.locator("body").inner_text())
    assert not mutations and not errors
    after = context.request.get(BASE + "/api/dashboard").json()
    assert all(
        before[key] == after[key]
        for key in [
            "profile_version",
            "holdings_version",
            "portfolio_version",
            "holdings",
            "cash",
            "target",
            "layout",
        ]
    )
    observation = {
        "profile_version": before["profile_version"],
        "accepted_target_profile_version": before["target"]["profile_version"],
        "target_artifacts": [
            {"widget": a["widget_id"], "profile_version": a["profile_version"], "status": a["status"]}
            for a in target_artifacts
        ],
        "notices": before.get("notices", []),
        "independent_invested_basis_max_drift": expected_drift,
        "remote_image_gestures": remote.count() > 0,
        "mutations": mutations,
        "page_errors": errors,
        "visible_image_decode_checks": image_checks,
        "authenticated_image_responses": image_responses,
    }
    (REPORT / "final-visual-observations.json").write_text(json.dumps(observation, indent=2) + "\n")
    print("Final current-version desktop/mobile/remote-image gesture captures passed; no mutations.")
    browser.close()
