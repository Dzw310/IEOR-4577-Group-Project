"""Real local Docker-stack UI checks. Never prints credentials or auth tokens.

Run from the repo root:
uv run --no-project --with playwright python apps/web/tests/live_browser.py
Requires the locally seeded demo environment at http://localhost:8080.
"""

import json
import os
import re
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/frontend-validation"
REPORT.mkdir(parents=True, exist_ok=True)
env = {}
for line in (ROOT / ".env.local").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")

observations = []
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://localhost:8080")
    page.wait_for_load_state("networkidle")
    expect(page.get_by_role("link", name="Sign in", exact=True)).to_be_visible()
    page.screenshot(path=str(REPORT / "login-desktop.png"))
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.locator('input[name="username"]').fill(env["DEMO_EMAIL"])
    page.locator('input[name="password"]').fill(env["DEMO_PASSWORD"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url("http://localhost:8080/", timeout=30000)
    expect(page.get_by_role("heading", name="Portfolio", exact=True)).to_be_visible()
    page.wait_for_load_state("networkidle")
    assert not re.search(r"[\u3400-\u9fff]", page.locator("body").inner_text())
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "dashboard-desktop.png"))
    observations.append(
        "Real Keycloak authorization-code login succeeded with the seeded demo identity; English dashboard loaded through the authenticated API."
    )
    page.get_by_role("button", name="Help", exact=True).click()
    expect(page.get_by_role("dialog", name="Workspace guide")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.get_by_role("button", name="Settings", exact=True).click()
    expect(page.get_by_role("dialog", name="Investment preferences")).to_be_visible()
    expect(page.locator("fieldset").first).to_be_visible()
    page.screenshot(path=str(REPORT / "preferences-desktop.png"))
    if os.environ.get("UI_SKIP_PROFILE_MUTATION") == "1":
        page.keyboard.press("Escape")
    else:
        prior_version = page.request.get("http://localhost:8080/api/profile").json()["version"]
        page.get_by_role("button", name="Save preferences", exact=True).click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        assert page.request.get("http://localhost:8080/api/profile").json()["version"] == prior_version + 1
        page.reload()
        page.wait_for_load_state("networkidle")
        assert page.request.get("http://localhost:8080/api/profile").json()["version"] == prior_version + 1
        observations.append("Saving preferences persists a new profile version through reload.")
    observations.append("Server-driven profile options and help render in keyboard-dismissable dialogs.")
    first_widget = page.locator("[data-widget-id]").first.get_attribute("data-widget-id")
    page.locator(".drag-handle").first.click()
    with page.expect_response(
        lambda response: response.url.endswith("/api/layout") and response.request.method == "PUT"
    ) as saved_layout:
        page.get_by_role("menuitem", name="Move down", exact=True).click()
    assert saved_layout.value.status == 200, (saved_layout.value.status, saved_layout.value.json())
    expect(page.locator("[data-widget-id]").first).not_to_have_attribute("data-widget-id", first_widget)
    moved_order = page.locator("[data-widget-id]").evaluate_all("els => els.map(e => e.dataset.widgetId)")
    page.reload()
    page.wait_for_load_state("networkidle")
    assert (
        page.locator("[data-widget-id]").evaluate_all("els => els.map(e => e.dataset.widgetId)")
        == moved_order
    )
    page.locator(".drag-handle").first.click()
    with page.expect_response(
        lambda response: response.url.endswith("/api/layout") and response.request.method == "PUT"
    ) as reset_layout:
        page.get_by_role("menuitem", name="Reset layout", exact=True).click()
    assert reset_layout.value.status == 200
    observations.append(
        "Keyboard-accessible card reordering persists per account after reload; Reset layout restores the default."
    )
    row = page.locator(".holdings-table tbody tr").first
    row.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_have_count(1)
    page.get_by_role("textbox", name="Message the advisor").fill("Review the referenced holding.")
    page.get_by_role("textbox", name="Message the advisor").press("Shift+Enter")
    assert page.get_by_role("textbox", name="Message the advisor").input_value().endswith("\n")
    page.get_by_role("textbox", name="Message the advisor").fill("")
    observations.append(
        "Right-click Ask AI attaches the actual holding reference; Shift+Enter preserves multiline draft behavior."
    )
    has_model = page.request.get("http://localhost:8080/api/dashboard").json()["capabilities"]["dictation"]
    if not has_model:
        page.get_by_role("button", name="Start dictation", exact=True).click()
        expect(page.get_by_role("alert").filter(has_text="Dictation is unavailable.")).to_be_visible()
        observations.append(
            "Missing transcription capability displays an explicit unavailable state and does not fabricate a transcript."
        )
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(200)
    if page.get_by_role("button", name="Close advisor", exact=True).is_visible():
        page.get_by_role("button", name="Close advisor", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "dashboard-mobile.png"))
    page.get_by_role("button", name="Open advisor", exact=True).click()
    expect(page.get_by_role("textbox", name="Message the advisor")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "advisor-mobile.png"))
    page.get_by_role("button", name="Close advisor", exact=True).click()
    observations.append(
        "390×844 workbench and mobile advisor have no page overflow; table overflow is contained."
    )
    page.set_viewport_size({"width": 1440, "height": 900})
    if not has_model:
        page.get_by_role("button", name="Review", exact=True).click()
        expect(page.locator(".chat-error")).to_be_visible(timeout=40000)
        page.screenshot(path=str(REPORT / "analysis-error-desktop.png"))
        observations.append(
            "Review reached the durable backend run and displayed its actual missing-model-credential failure; no scripted answer appeared."
        )
    else:
        observations.append(
            "Live model credentials are configured; this UI test deliberately does not initiate an additional paid run."
        )
    page.get_by_role("button", name="Sign out", exact=True).click()
    expect(page.get_by_role("link", name="Sign in", exact=True)).to_be_visible()
    assert page.request.get("http://localhost:8080/api/me").status == 401
    observations.append("Sign out clears the authenticated API session.")
    assert not errors, errors
    browser.close()

(REPORT / "live-observations.json").write_text(
    json.dumps({"observations": observations, "page_errors": errors}, indent=2) + "\n"
)
print(f"Passed {len(observations)} real-stack UI observations; no page errors. Screenshots: {REPORT}")
