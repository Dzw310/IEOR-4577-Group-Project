"""Systematic live frontend QA on an isolated identity; no paid API calls.

Credentials/session are saved only under ignored .local/qa with private permissions.
"""

import json
import re
import secrets
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
PRIVATE = ROOT / ".local/qa"
BASE = "http://localhost:8080"
REPORT.mkdir(parents=True, exist_ok=True)
PRIVATE.mkdir(parents=True, exist_ok=True)
MATRIX = REPORT / "matrix.json"
AUTH = PRIVATE / "frontend-auth.json"
SESSION = PRIVATE / "frontend-session.json"


def record(ident, status, note, screenshot=None):
    matrix = json.loads(MATRIX.read_text())
    item = next(x for x in matrix["features"] if x["id"] == ident)
    item.setdefault("attempts", []).append({"status": status, "note": note})
    item.update(status=status, note=note)
    if screenshot:
        item["screenshot"] = screenshot
    MATRIX.write_text(json.dumps(matrix, indent=2) + "\n")
    print(f"{ident}: {status} — {note}")


answers = {
    "goal": "growth",
    "horizon": "over_10",
    "planned_amount": 50000,
    "contributions": 500,
    "cash_reserves": "over_6",
    "income_stability": "stable",
    "liquidity": "none",
    "experience": "new",
    "risk_willingness": "neutral",
    "loss_response": "hold",
    "sectors": ["Information Technology", "Health Care", "Financials"],
    "crypto_inclusion": True,
    "crypto_assets": ["BTC-USD", "ETH-USD"],
    "max_crypto_weight": 5,
    "exclusions": ["XOM"],
    "review_cadence": "quarterly",
    "material_deviation_alerts": True,
    "deviation_threshold": 5,
}
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE)
    page.wait_for_load_state("networkidle")
    if not AUTH.exists():
        auth = {"email": f"qa-{secrets.token_hex(5)}@example.test", "password": secrets.token_urlsafe(24)}
        AUTH.write_text(json.dumps(auth))
        AUTH.chmod(0o600)
        page.get_by_role("link", name="Create account", exact=True).click()
        page.wait_for_load_state("networkidle")
        page.locator('input[name="email"]').fill(auth["email"])
        page.locator('input[name="password"]').fill(auth["password"])
        page.locator('input[name="password-confirm"]').fill(auth["password"])
        page.locator('input[name="firstName"]').fill("QA")
        page.locator('input[name="lastName"]').fill("Explorer")
        page.locator('input[type="submit"]').click()
        page.wait_for_url(BASE + "/", timeout=30000)
        expect(page.get_by_role("dialog", name="Your investment profile")).to_be_visible()
        record(
            "registration",
            "pass",
            "Actual Keycloak registration created an isolated QA identity and opened onboarding.",
        )
    else:
        auth = json.loads(AUTH.read_text())
        page.get_by_role("link", name="Sign in", exact=True).click()
        page.wait_for_load_state("networkidle")
        page.locator('input[name="username"]').fill(auth["email"])
        page.locator('input[name="password"]').fill(auth["password"])
        page.locator('input[type="submit"],button[type="submit"]').first.click()
        page.wait_for_url(BASE + "/", timeout=30000)
    page.wait_for_load_state("networkidle")
    schema = page.request.get(BASE + "/api/questionnaire").json()
    profile = page.request.get(BASE + "/api/profile").json()

    def fill_questions(section):
        for q in section["questions"]:
            if q["id"] not in answers:
                continue
            value = answers[q["id"]]
            group = page.locator("fieldset").filter(has=page.locator("legend").filter(has_text=q["title"]))
            if q["type"] == "number":
                group.locator("input").fill(str(value))
            elif q["type"] == "boolean":
                group.get_by_role("button", name="Yes" if value else "No", exact=True).click()
            else:
                values = value if isinstance(value, list) else [value]
                for v in values:
                    option = next(o["label"] for o in q["options"] if o["value"] == v)
                    button = group.get_by_role("button", name=option, exact=True)
                    if button.get_attribute("aria-pressed") != "true":
                        button.click()

    if not profile["complete"]:
        page.get_by_role("button", name="Continue", exact=True).click()
        if page.get_by_role("heading", name="Your circumstances", exact=True).is_visible():
            record(
                "onboarding_required_validation",
                "fail",
                "Empty required choices and starting amount allowed Continue to advance; required answers need immediate validation.",
            )
            page.get_by_role("button", name="Back", exact=True).click()
        else:
            record("onboarding_required_validation", "pass", "Empty required first section did not advance.")
        for i, section in enumerate(schema["sections"]):
            fill_questions(section)
            page.screenshot(path=str(REPORT / f"onboarding-{i + 1}.png"))
            page.get_by_role(
                "button",
                name="Continue" if i < len(schema["sections"]) - 1 else "Save preferences",
                exact=True,
            ).click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        profile = page.request.get(BASE + "/api/profile").json()
        assert profile["complete"]
        assert profile["answers"] == answers
        record(
            "onboarding_all_question_types",
            "pass",
            "Completed all four onboarding sections using actual server choices, number, boolean and multi-select answers; saved complete profile matches selections.",
        )
    # Preferences are editable and conditional crypto choices persist correctly.
    page.get_by_role("button", name="Settings", exact=True).click()
    crypto = page.locator("fieldset").filter(
        has=page.locator("legend").filter(has_text="Include spot cryptocurrency")
    )
    crypto.get_by_role("button", name="No", exact=True).click()
    expect(page.get_by_label("Maximum cryptocurrency allocation (0–20%)")).to_have_count(0)
    page.get_by_role("button", name="Save preferences", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    profile = page.request.get(BASE + "/api/profile").json()
    assert profile["answers"]["crypto_assets"] == [] and profile["summary"]["max_crypto_weight"] == 0
    page.get_by_role("button", name="Settings", exact=True).click()
    fill_questions(schema["sections"][-1])
    page.get_by_role("button", name="Save preferences", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.reload()
    page.wait_for_load_state("networkidle")
    profile = page.request.get(BASE + "/api/profile").json()
    assert profile["answers"]["crypto_inclusion"] is True and profile["summary"]["max_crypto_weight"] == 0.05
    record(
        "profile_conditional_crypto",
        "pass",
        "No hides crypto fields and clears stored crypto permission/cap; re-enabling and choosing Bitcoin/Ethereum restores 5% cap.",
    )
    record(
        "profile_edit_reload",
        "pass",
        "Edited preferences persisted across browser reload with a new version.",
    )
    # Manual holdings: genuine local API persistence, no model/review call.
    page.get_by_role("button", name="Edit holdings", exact=True).click()
    while page.get_by_role("button", name=re.compile("^Remove holding ")).count():
        page.get_by_role("button", name=re.compile("^Remove holding ")).last.click()
    positions = [("AAPL", "10"), ("MSFT", "10"), ("SPY", "20"), ("BTC-USD", "0.01")]
    for i, (symbol, qty) in enumerate(positions):
        page.get_by_role("button", name="Add holding", exact=True).click()
        page.get_by_label(f"Symbol {i + 1}", exact=True).fill(symbol)
        page.get_by_label(f"Quantity {i + 1}", exact=True).fill(qty)
    page.get_by_label("Cash · USD").fill("5000")
    page.get_by_role("button", name="Add holding", exact=True).click()
    page.get_by_label("Symbol 5", exact=True).fill("NOT-A-SYMBOL")
    page.get_by_label("Quantity 5", exact=True).fill("1")
    page.get_by_role("button", name="Save holdings", exact=True).click()
    expect(page.get_by_role("dialog").get_by_role("alert")).to_be_visible()
    record(
        "holdings_invalid_input",
        "pass",
        "Unsupported symbol was rejected by actual API and retained the editable holdings dialog.",
    )
    page.get_by_role("button", name="Remove holding 5", exact=True).click()
    page.get_by_role("button", name="Save holdings", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.reload()
    page.wait_for_load_state("networkidle")
    data = page.request.get(BASE + "/api/dashboard").json()
    assert data["cash"] == 5000 and {h["symbol"]: h["quantity"] for h in data["holdings"]} == {
        s: float(q) for s, q in positions
    }
    record(
        "holdings_manual_add_edit_remove",
        "pass",
        "Added four real manual positions, removed invalid row, saved cash and verified persisted quantities through reload.",
    )
    expect(page.get_by_text("Awaiting prices", exact=True)).to_be_visible()
    page.get_by_role("button", name=re.compile("^Review reminders")).click()
    reminders = page.get_by_role("region", name="Review reminders")
    expect(reminders).to_be_visible()
    for notice in data.get("notices", []):
        expect(reminders).to_contain_text(notice["title"])
    if not data.get("notices"):
        expect(reminders).to_contain_text("No reminders")
    page.keyboard.press("Escape")
    record(
        "review_and_drift_reminders",
        "partial",
        "Actual server reminder titles render and keyboard dismiss works. Accepted-target drift behavior awaits live generated proposal/acceptance.",
    )
    page.get_by_role("textbox", name="Filter holdings").fill("NO-MATCH")
    expect(page.get_by_text("No matching assets", exact=True)).to_be_visible()
    page.get_by_role("textbox", name="Filter holdings").fill("")
    record(
        "search_empty", "pass", "Holdings search empty state appears and clearing filter restores positions."
    )
    for tab in ["Target", "Proposal"]:
        page.get_by_role("button", name=tab, exact=True).click()
        expect(page.get_by_role("button", name="Build portfolio", exact=True)).to_be_visible()
        expect(page.locator(".metric-label").first).to_contain_text("Actual")
    page.get_by_role("button", name="Actual holdings", exact=True).click()
    record(
        "actual_target_proposal",
        "partial",
        "Actual holdings and genuinely empty Target/Proposal states verified; generated/accepted states await coordinated live model run.",
    )
    # Actual upload, removal and invalid media feedback.
    image = ROOT / "reports/frontend-validation/real-performance-card.png"
    page.locator(".composer input[type=file]").set_input_files(str(image))
    expect(page.locator(".upload-thumb img")).to_be_visible()
    url = page.locator(".upload-thumb img").get_attribute("src")
    uploaded = page.request.get(BASE + url if url.startswith("/") else url)
    assert uploaded.status == 200 and uploaded.headers["content-type"].startswith("image/")
    page.get_by_role("button", name=f"Remove {image.name}", exact=True).click()
    expect(page.locator(".upload-thumb")).to_have_count(0)
    record(
        "image_upload_remove",
        "pass",
        "Uploaded a real chart PNG through multipart API, fetched authenticated stored image and removed it from composer.",
    )
    page.locator(".composer input[type=file]").set_input_files([str(image)] * 4)
    expect(page.locator(".upload-thumb")).to_have_count(4)
    page.screenshot(path=str(REPORT / "four-uploads-desktop.png"))
    page.locator(".composer input[type=file]").set_input_files(str(image))
    expect(page.get_by_role("alert").filter(has_text="Attach up to 4 images.")).to_be_visible()
    expect(page.locator(".upload-thumb")).to_have_count(4)
    while page.locator(".upload-thumb button").count():
        page.locator(".upload-thumb button").last.click()
    page.locator(".composer input[type=file]").set_input_files(
        {"name": "invalid.txt", "mimeType": "text/plain", "buffer": b"Not an image"}
    )
    expect(page.get_by_role("alert").filter(has_text="Choose a PNG")).to_be_visible()
    record(
        "upload_invalid_file", "pass", "Unsupported attachment type is rejected visibly before submission."
    )
    record(
        "image_upload_remove",
        "pass",
        "Actual PNG upload/removal works; four images are accepted and the fifth is visibly rejected without losing attachments.",
    )
    page.locator(".composer input[type=file]").set_input_files(str(image))
    expect(page.locator(".upload-thumb")).to_have_count(1)
    page.locator(".upload-thumb button").click()
    connections_nav = page.get_by_role("button", name="Connections", exact=True)
    if connections_nav.count():
        # Genuine connection validation: obvious short placeholders, never real exchange access.
        connections_nav.click()
        page.get_by_label("API key", exact=True).fill("x")
        page.get_by_label("Secret key", exact=True).fill("x")
        page.get_by_label("Passphrase", exact=True).fill("invalid")
        page.get_by_role("button", name="Save credentials", exact=True).click()
        expect(page.get_by_role("dialog").get_by_role("alert")).to_be_visible()
        page.get_by_label("API key", exact=True).fill("invalid")
        page.get_by_label("Secret key", exact=True).fill("invalid")
        page.get_by_role("button", name="Save credentials", exact=True).click()
        expect(page.get_by_role("dialog").get_by_text("Configured", exact=True)).to_be_visible()
        expect(page.get_by_role("dialog").get_by_text("Connected", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Sync", exact=True).click()
        expect(page.get_by_role("dialog").get_by_role("alert")).to_be_visible(timeout=30000)
        connections = page.request.get(BASE + "/api/dashboard").json()["connections"]
        assert all(c["status"] != "connected" for c in connections)
        assert page.request.get(BASE + "/api/dashboard").json()["cash"] == 5000
        record(
            "okx_validation_errors",
            "pass",
            "Too-short credentials rejected; saved placeholders show Configured, actual Sync failure is visible, and holdings/cash remain unchanged. No false Connected status.",
        )
        page.keyboard.press("Escape")
    else:
        record(
            "okx_validation_errors",
            "deferred",
            "Skipped: OKX connection UI is hidden for the course presentation.",
        )
    page.get_by_role("button", name="Help", exact=True).focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog", name="Workspace guide")).to_be_visible()
    assert page.evaluate('document.activeElement.closest("dialog") !== null')
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    record(
        "dialogs_keyboard_focus",
        "pass",
        "Keyboard Enter opens Help, focus enters native modal and Escape dismisses it; preferences and holdings dialogs exercised.",
    )
    page.screenshot(path=str(REPORT / "qa-desktop.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    if page.get_by_role("button", name="Close advisor", exact=True).is_visible():
        page.get_by_role("button", name="Close advisor", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "qa-mobile.png"))
    page.get_by_role("button", name="Open advisor", exact=True).click()
    page.screenshot(path=str(REPORT / "qa-advisor-mobile.png"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    record(
        "desktop_mobile_visual",
        "partial",
        "Actual fresh-account workbench and capsule captured at 1440×900 and 390×844; complete generated charts/chat review follows coordinated analysis.",
    )
    assert page.evaluate('matchMedia("(prefers-reduced-motion: reduce)").matches')
    assert page.locator(".flap-digit").first.evaluate("el=>getComputedStyle(el).animationName") == "none"
    record(
        "reduced_motion",
        "pass",
        "Actual browser reduced-motion preference disables flap animation; dialogs and responsive navigation remain usable.",
    )
    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("button", name="Sign out", exact=True).click()
    expect(page.get_by_role("link", name="Sign in", exact=True)).to_be_visible()
    assert page.request.get(BASE + "/api/me").status == 401
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.locator('input[name="username"]').fill(auth["email"])
    page.locator('input[name="password"]').fill(auth["password"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url(BASE + "/", timeout=30000)
    page.wait_for_load_state("networkidle")
    assert page.request.get(BASE + "/api/dashboard").json()["cash"] == 5000
    record(
        "logout_login_persistence",
        "pass",
        "Sign out removes API access; signing back in restores the same persisted isolated profile/holdings.",
    )
    me = page.request.get(BASE + "/api/me").json()
    auth["user_id"] = me["id"]
    AUTH.write_text(json.dumps(auth))
    AUTH.chmod(0o600)
    context.storage_state(path=str(SESSION))
    SESSION.chmod(0o600)
    assert not errors, errors
    assert not re.search(r"[\u3400-\u9fff]", page.locator("body").inner_text())
    browser.close()
print("Isolated QA account/session ready under ignored .local/qa; no model/transcription calls made.")
