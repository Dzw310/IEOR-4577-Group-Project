"""Finish read-only QA and save a separate session for root's coordinated live run."""

import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
PRIVATE = ROOT / ".local/qa"
BASE = "http://localhost:8080"
auth = json.loads((PRIVATE / "frontend-auth.json").read_text())


def record(ident, status, note):
    p = REPORT / "matrix.json"
    m = json.loads(p.read_text())
    item = next(x for x in m["features"] if x["id"] == ident)
    item.setdefault("attempts", []).append({"status": status, "note": note})
    item.update(status=status, note=note)
    p.write_text(json.dumps(m, indent=2) + "\n")
    print(f"{ident}: {status}")


def login(page):
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.locator('input[name="username"]').fill(auth["email"])
    page.locator('input[name="password"]').fill(auth["password"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url(BASE + "/", timeout=30000)
    page.wait_for_load_state("networkidle")


with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    c = b.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = c.new_page()
    login(page)
    me = page.request.get(BASE + "/api/me").json()
    auth["user_id"] = me["id"]
    (PRIVATE / "frontend-auth.json").write_text(json.dumps(auth))
    (PRIVATE / "frontend-auth.json").chmod(0o600)
    c.storage_state(path=str(PRIVATE / "frontend-session.json"))
    (PRIVATE / "frontend-session.json").chmod(0o600)
    print("QA state frozen; private auth/session files saved. No profile/holdings changes.")
    page.screenshot(path=str(REPORT / "qa-desktop.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "qa-mobile.png"))
    page.get_by_role("button", name="Open advisor", exact=True).click()
    expect(page.get_by_role("textbox", name="Message the advisor")).to_be_visible()
    page.screenshot(path=str(REPORT / "qa-advisor-mobile.png"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Close advisor", exact=True).click()
    record(
        "desktop_mobile_visual",
        "partial",
        "Actual fresh-account workbench and capsule inspected at 1440×900 and 390×844 with no page overflow; generated chart/chat review follows live run.",
    )
    assert page.evaluate('matchMedia("(prefers-reduced-motion: reduce)").matches')
    assert page.locator(".flap-digit").first.evaluate("el=>getComputedStyle(el).animationName") == "none"
    record(
        "reduced_motion",
        "pass",
        "Actual reduced-motion browser disables flap animations and preserves mobile advisor controls.",
    )
    other = b.new_context(viewport={"width": 1440, "height": 900})
    second = other.new_page()
    login(second)
    second.get_by_role("button", name="Sign out", exact=True).click()
    expect(second.get_by_role("link", name="Sign in", exact=True)).to_be_visible()
    assert second.request.get(BASE + "/api/me").status == 401
    assert page.request.get(BASE + "/api/me").status == 200
    record(
        "logout_login_persistence",
        "pass",
        "Separate browser session signs in to persisted QA account; logout clears only that session, while root-coordination session remains authorized.",
    )
    data = page.request.get(BASE + "/api/dashboard").json()
    denied = page.request.post(BASE + "/api/demo/reset", headers={"X-CSRF-Token": me["csrf_token"]})
    assert (
        denied.status == 403
        and page.request.get(BASE + "/api/dashboard").json()["holdings_version"] == data["holdings_version"]
    )
    record(
        "reset_demo_isolation",
        "partial",
        "Non-demo QA user receives actual 403 on reset; its holdings version stays unchanged. Authorized demo reset still to test separately.",
    )
    b.close()
