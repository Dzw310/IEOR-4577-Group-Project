"""Read-only capture of authenticated, genuinely calculated demo artifacts.

Does not modify preferences, holdings, layout or start a model run.
"""

import json
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/frontend-validation"
env = {}
for line in (ROOT / ".env.local").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://localhost:8080")
    page.wait_for_load_state("networkidle")
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.locator('input[name="username"]').fill(env["DEMO_EMAIL"])
    page.locator('input[name="password"]').fill(env["DEMO_PASSWORD"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url("http://localhost:8080/", timeout=30000)
    expect(page.get_by_role("heading", name="Hypothetical backtest", exact=True)).to_be_visible()
    page.wait_for_load_state("networkidle")
    data = page.request.get("http://localhost:8080/api/dashboard").json()
    real = [
        a
        for a in data["artifacts"]
        if a["widget_id"] in ["performance", "scenario", "risk"] and a["portfolio_state"] == "actual"
    ]
    assert len(real) == 3
    assert all(a["profile_version"] == data["profile_version"] for a in real)
    assert all("Yahoo" in a["source"] for a in real)
    assert all(a["snapshot_id"] for a in real)
    history = next(a for a in real if a["widget_id"] == "performance")["data"]["dates"]
    ticks = page.locator('[data-widget-id="performance"] .axis-label').all_text_contents()[-4:]
    if history[0][:4] != history[-1][:4]:
        assert ticks[0] == datetime.fromisoformat(history[0]).strftime("%b %Y")
        assert ticks[-1] == datetime.fromisoformat(history[-1]).strftime("%b %Y")
    assert "Test fixture" not in page.locator("body").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "real-charts-desktop.png"))
    for widget in ["performance", "scenario", "risk"]:
        card = page.locator(f'[data-widget-id="{widget}"]')
        card.screenshot(path=str(REPORT / f"real-{widget}-card.png"))
    page.locator('[data-widget-id="performance"]').click(button="right")
    page.get_by_role("menuitem", name="Method", exact=True).click()
    expect(page.get_by_role("dialog")).to_contain_text("cash excluded")
    page.screenshot(path=str(REPORT / "real-method-desktop.png"))
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".workspace-main").evaluate("el=>el.scrollTop=0")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "real-charts-mobile.png"))
    page.get_by_role("button", name="Open advisor", exact=True).click()
    expect(page.get_by_role("textbox", name="Message the advisor")).to_be_visible()
    page.screenshot(path=str(REPORT / "real-advisor-mobile.png"))
    assert not errors, errors
    (REPORT / "real-chart-observations.json").write_text(
        json.dumps(
            {
                "scope": "Read-only real authenticated Docker stack after MCP/Yahoo/Quant warmup. No model generation.",
                "profile_version": data["profile_version"],
                "artifacts": [
                    {
                        "widget_id": a["widget_id"],
                        "source": a["source"],
                        "snapshot_id": a["snapshot_id"],
                        "analysis_kind": a["analysis_kind"],
                        "unit": a["unit"],
                        "method": a["method"]["name"],
                        "data_as_of": a["data_as_of"],
                    }
                    for a in real
                ],
                "page_errors": errors,
            },
            indent=2,
        )
        + "\n"
    )
    browser.close()
print("Captured three real Yahoo/Quant artifacts at desktop and mobile; no page errors or data mutations.")
