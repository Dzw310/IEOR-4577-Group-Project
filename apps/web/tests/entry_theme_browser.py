"""Real-stack entry/auth/motion acceptance. No model or trading requests.

Run from repository root after rebuilding the web and Keycloak images:
    uv run --no-project --with playwright python apps/web/tests/entry_theme_browser.py

Only this script's isolated QA identity/profile is created or changed. Credentials
remain in ignored .local/qa, never in screenshots or the public evidence report.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import BrowserContext, Locator, Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/entry-theme"
PRIVATE = ROOT / ".local/qa"
BASE = "http://localhost:8080"
CONTROL = 'button,input[type="submit"],input[type="button"],a.button,.entry-form-body a'
ANSWERS = {
    "goal": "growth", "horizon": "over_10", "planned_amount": 50000,
    "contributions": 500, "cash_reserves": "over_6", "income_stability": "stable",
    "liquidity": "none", "experience": "new", "risk_willingness": "neutral",
    "loss_response": "hold", "sectors": ["Information Technology", "Health Care", "Financials"],
    "crypto_inclusion": True, "crypto_assets": ["BTC-USD", "ETH-USD"],
    "max_crypto_weight": 5, "exclusions": ["XOM"], "review_cadence": "quarterly",
    "material_deviation_alerts": True, "deviation_threshold": 5,
}

# Observe browser output, not implementation state. Tokens never leave the canvas
# observer until the test reads them; input values and auth URLs are not recorded.
OBSERVE = r"""(() => {
  window.__entryQA = {labels: {}, draws: [], text: [], paintCalls: 0, positions: {}};
  const draw = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function(text, x, y, ...rest) {
    if (this.canvas.matches('[data-finance-field]')) {
      const qa = window.__entryQA;
      qa.labels[text] = true;
      qa.paintCalls++;
      qa.positions[text] = {x, y, t: performance.now()};
      if (qa.draws.length < 4000) qa.draws.push({t: performance.now(), text, x, y});
    }
    return draw.call(this, text, x, y, ...rest);
  };
  let last = '';
  function sample() {
    const spans = [...document.querySelectorAll('[data-scramble-text]')];
    const text = spans.map(el => ({target: el.getAttribute('data-scramble-text'),
      text: [...el.querySelectorAll('.rd-scramble-glyph')].map(g=>g.textContent).join(''), label: el.getAttribute('aria-label')}));
    const key = JSON.stringify(text);
    if (spans.length && key !== last) {
      last = key;
      window.__entryQA.text.push({t: performance.now(), spans: text});
    }
  }
  new MutationObserver(sample).observe(document, {childList: true, subtree: true, characterData: true});
})();"""

PHASE = "all"
RESULT: dict = {"checks": [], "button_inventory": [], "page_errors": [], "model_requests": []}


def save() -> None:
    (REPORT / f"observations-{PHASE}.json").write_text(json.dumps(RESULT, indent=2) + "\n")


def check(name: str, condition: bool, detail: object = None) -> None:
    RESULT["checks"].append({"check": name, "passed": bool(condition), "detail": detail})
    save()
    print(f"{'PASS' if condition else 'FAIL'} {name}")
    if not condition:
        raise AssertionError(name)


def configure(context: BrowserContext) -> None:
    context.add_init_script(OBSERVE)

    def prevent_model(route):
        path = urlparse(route.request.url).path
        if route.request.method == "POST" and (path == "/api/runs" or path == "/api/transcribe"):
            RESULT["model_requests"].append(path)
            route.abort()
        else:
            route.continue_()

    context.route("**/api/**", prevent_model)
    context.on("page", lambda page: page.on("pageerror", lambda error: RESULT["page_errors"].append(str(error))))


def settle(page: Page) -> None:
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")


def image(page: Page, name: str) -> None:
    page.screenshot(path=str(REPORT / f"{name}.png"), full_page=True)


def english_and_width(page: Page, name: str) -> None:
    info = page.evaluate("""() => ({width: innerWidth, scroll: document.documentElement.scrollWidth,
      cjk: /[\u3400-\u9fff]/.test(document.body.innerText)})""")
    check(f"{name}: English and contained page width", not info["cjk"] and info["scroll"] <= info["width"] + 1, info)


def inventory(page: Page, name: str) -> None:
    rows = page.locator(CONTROL).evaluate_all("""els => els.filter(el => el.getClientRects().length).map(el => {
      const s = getComputedStyle(el), r = el.getBoundingClientRect();
      return {name: (el.getAttribute('aria-label') || el.innerText || el.value || el.name || el.id).trim().slice(0,100),
        tag: el.tagName, family: el.dataset.motionControl || null, disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true',
        width: Math.round(r.width), height: Math.round(r.height), translate: s.translate, scale: s.scale,
        transition: s.transitionProperty, duration: s.transitionDuration, color: s.backgroundColor};
    })""")
    RESULT["button_inventory"].append({"surface": name, "controls": rows})
    check(f"{name}: every rendered button uses shared motion", bool(rows) and all(r["family"] for r in rows), rows)


def motion_state(control: Locator) -> dict:
    return control.evaluate("""el => {const s = getComputedStyle(el); return {translate:s.translate,
      scale:s.scale, transform:s.transform, outline:s.outlineStyle, outlineWidth:s.outlineWidth,
      family:el.dataset.motionControl, vars:[...el.style].filter(n=>/mag|motion/.test(n)).map(n=>[n,el.style.getPropertyValue(n)])}}""")


def translated(state: dict) -> bool:
    value = state["translate"]
    return value not in ("none", "0px", "0px 0px", "0px 0px 0px") and any(abs(float(v)) > 0.05 for v in re.findall(r"-?\d*\.?\d+", value))


def control_motion(page: Page, control: Locator, name: str, moving: bool = True, disabled: bool = False) -> None:
    control.scroll_into_view_if_needed()
    box = control.bounding_box()
    assert box
    page.mouse.move(2, 2)
    page.wait_for_timeout(420)
    baseline = motion_state(control)
    page.mouse.move(box["x"] + box["width"] * .78, box["y"] + box["height"] * .30)
    page.wait_for_timeout(350)
    hover = motion_state(control)
    check(f"{name}: magnetic {'motion' if moving and not disabled else 'suppression'}", translated(hover) == (moving and not disabled), {"base": baseline, "hover": hover})
    if not disabled:
        page.mouse.down()
        page.wait_for_timeout(100)
        pressed = motion_state(control)
        page.mouse.move(2, 2)
        page.mouse.up()  # Release outside; do not trigger a navigation or action.
        if moving:
            check(f"{name}: press feedback", pressed["scale"] != hover["scale"] or pressed["transform"] != hover["transform"], pressed)
    else:
        page.mouse.move(2, 2)
    page.wait_for_timeout(600)
    reset = motion_state(control)
    check(f"{name}: returns to rest", not translated(reset), reset)
    if not disabled:
        page.keyboard.press("Tab")
        control.focus()
        focus = motion_state(control)
        check(f"{name}: keyboard focus visible", focus["outline"] != "none" and focus["outlineWidth"] != "0px", focus)
        control.blur()


def responsive(page: Page, stem: str, form: bool = False) -> None:
    for width, height in [(1440, 900), (1280, 720), (390, 844), (320, 740)]:
        page.set_viewport_size({"width": width, "height": height})
        page.mouse.move(1, 1)
        page.wait_for_timeout(200)
        english_and_width(page, f"{stem} {width}×{height}")
        image(page, f"{stem}-{width}x{height}")
        if width < 700:
            positions = page.locator(".entry-content, .entry-preview").evaluate_all("els=>els.filter(e=>e.getClientRects().length).map(e=>({y:e.getBoundingClientRect().top,b:e.getBoundingClientRect().bottom}))")
            if len(positions) >= 2:
                check(f"{stem} {width}: operation before preview", positions[1]["y"] >= positions[0]["b"] - 1, positions)
    # A desktop 1440×900 viewport at 200% browser zoom exposes 720×450 CSS
    # pixels. Use that actual layout viewport instead of CSS zoom (which does not
    # update media queries) or pinch zoom (which does not cause layout reflow).
    page.set_viewport_size({"width": 720, "height": 450})
    page.wait_for_timeout(200)
    english_and_width(page, f"{stem} 200%-equivalent layout viewport")
    image(page, f"{stem}-zoom-equivalent-200")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(150)


def canvas_check(page: Page) -> None:
    labels = page.evaluate("Object.keys(window.__entryQA.labels)")
    amounts = [token for token in labels if token.startswith("$")]
    valid = bool(amounts) and all(re.fullmatch(r"\$\d{1,3},\d{3}", token) and 1000 <= int(token[1:].replace(",", "")) <= 999999 for token in amounts)
    check("financial ASCII amounts formatted within $1,000–$999,999", valid, {"amount_count": len(amounts), "samples": amounts[:14]})
    check("financial ASCII keeps ticker labels without lone symbols/digits", any(token in labels for token in ["AAPL", "NVDA", "MSFT"]) and all(token != "$" and not token.isdigit() for token in labels), {"ticker_samples": [t for t in labels if not t.startswith("$")][:15]})


def visual_texts(page: Page) -> list[str]:
    return page.locator("[data-scramble-text]").evaluate_all("els=>els.map(e=>[...e.querySelectorAll('.rd-scramble-glyph')].map(g=>g.textContent).join('')||e.textContent)")


def scramble(page: Page) -> None:
    page.goto(BASE, wait_until="domcontentloaded")
    page.locator("[data-scramble-text]").first.wait_for()
    # CTA is actionable while intro still scrambles; no click avoids navigation.
    expect(page.get_by_role("link", name="Sign in", exact=True)).to_be_enabled()
    check("intro does not defer CTA accessibility", True)
    settle(page)
    targets = page.locator("[data-scramble-text]").evaluate_all("els=>els.map(e=>e.getAttribute('data-scramble-text'))")
    page.wait_for_timeout(250)
    current = visual_texts(page)
    image(page, "landing-intro-scramble")
    check("intro remains scrambled before two seconds", current != targets, {"targets": targets, "sample": current})
    page.wait_for_function("performance.now() >= 1300")
    check("intro still active after one second", visual_texts(page) != targets)
    page.wait_for_function("performance.now() >= 2400")
    check("intro resolves after two seconds", visual_texts(page) == targets)
    samples = page.evaluate("window.__entryQA.text")
    first = next(sample for sample in samples if all(span["text"] for span in sample["spans"]))
    settled = next(sample for sample in samples if [span["text"] for span in sample["spans"]] == targets)
    elapsed = settled["t"] - first["t"]
    check("measured initial title animation is two seconds", 1870 <= elapsed <= 2250, {"observed_ms": round(elapsed), "first_visual": [span["text"] for span in first["spans"]]})
    group = page.locator("[data-scramble-group]").first
    group.hover()
    page.wait_for_timeout(200)
    check("headline hover re-enters scramble", visual_texts(page) != targets)
    page.mouse.move(1, 1)
    start = time.monotonic()
    while visual_texts(page) != targets and time.monotonic() - start < 1.08:
        page.wait_for_timeout(30)
    elapsed = time.monotonic() - start
    check("headline restores within one second after leave", visual_texts(page) == targets and elapsed < 1.08, {"observed_ms": round(elapsed * 1000)})
    for _ in range(3):
        group.hover()
        page.wait_for_timeout(65)
        page.mouse.move(1, 1)
        page.wait_for_timeout(65)
    page.wait_for_timeout(1000)
    check("rapid headline re-entry does not leave stuck text", visual_texts(page) == targets)
    group.hover()
    page.wait_for_timeout(80)
    page.evaluate("window.dispatchEvent(new Event('blur'))")
    page.wait_for_timeout(1000)
    check("window blur signal clears stale headline hover", visual_texts(page) == targets)
    page.mouse.move(1, 1)
    canvas_check(page)
    canvas_interaction(page)


def landing(browser) -> None:
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="no-preference")
    configure(context)
    page = context.new_page()
    scramble(page)
    preview = page.locator("[data-portfolio-preview]")
    check("portfolio preview populated without Demo badge or live claim", preview.locator("svg").count() > 0 and not re.search(r"\bdemo\b|\blive\b", preview.inner_text(), re.I))
    inventory(page, "landing")
    beams = page.locator(".entry-actions .button").evaluate_all("els=>els.map(e=>({animation:getComputedStyle(e,'::after').animationName,duration:getComputedStyle(e,'::after').animationDuration,opacity:getComputedStyle(e,'::after').opacity}))")
    check("both entry buttons have matching visible perimeter beams", len(beams) == 2 and beams[0] == beams[1] and beams[0]["animation"] != "none" and float(beams[0]["opacity"]) > 0, beams)
    control_motion(page, page.get_by_role("link", name="Sign in", exact=True), "landing Sign in")
    control_motion(page, page.get_by_role("link", name="Create account", exact=True), "landing Create account")
    responsive(page, "landing")
    context.close()


def preferences(page: Page) -> None:
    schema = page.request.get(BASE + "/api/questionnaire").json()
    before = page.request.get(BASE + "/api/profile").json()
    check("incomplete questionnaire has no invented preferences", not before["complete"] and not before["answers"], {"complete": before["complete"], "version": before["version"]})
    dialog = page.locator(".entry-page--onboard")
    expect(dialog).to_be_visible()
    inventory(page, "onboarding first page")
    current_heading = dialog.locator(".profile-section h3").first.inner_text()
    page.get_by_role("button", name="Continue", exact=True).click()
    check("empty required questionnaire cannot advance", dialog.locator(".profile-section h3").first.inner_text() == current_heading)
    image(page, "onboarding-required-validation")
    page.keyboard.press("Escape")
    dialog.locator("h1").click()
    responsive(page, "onboarding")
    control_motion(page, page.locator(".choice").first, "questionnaire choice")
    control_motion(page, page.get_by_role("button", name="Continue", exact=True), "questionnaire Continue")
    for index, section in enumerate(schema["sections"]):
        for question in section["questions"]:
            if question["id"] not in ANSWERS:
                continue
            value = ANSWERS[question["id"]]
            group = page.locator("fieldset").filter(has=page.locator("legend").filter(has_text=question["title"]))
            if question["type"] == "number":
                group.locator("input").fill(str(value))
            elif question["type"] == "boolean":
                group.get_by_role("button", name="Yes" if value else "No", exact=True).click()
            else:
                for choice in value if isinstance(value, list) else [value]:
                    option = next(o["label"] for o in question["options"] if o["value"] == choice)
                    button = group.get_by_role("button", name=option, exact=True)
                    if button.get_attribute("aria-pressed") != "true":
                        button.click()
        inventory(page, f"questionnaire section {index + 1}")
        image(page, f"onboarding-section-{index + 1}")
        page.get_by_role("button", name="Continue" if index < len(schema["sections"]) - 1 else "Save preferences", exact=True).click()
    expect(dialog).to_have_count(0)
    after = page.request.get(BASE + "/api/profile").json()
    check("all questionnaire types save actual chosen preferences", after["complete"] and after["answers"] == ANSWERS)


def actual_auth(browser) -> None:
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="no-preference")
    configure(context)
    page = context.new_page()
    page.goto(BASE + "/api/auth/login")
    settle(page)
    check("native login uses unified split shell", page.locator(".entry-page--auth").count() == 1 and page.locator("[data-portfolio-preview] svg").count() > 0)
    inventory(page, "native login")
    control_motion(page, page.locator(".entry-form-body a").first, "native registration navigation link")
    responsive(page, "login", form=True)
    submit = page.locator('input[type="submit"],button[type="submit"]').first
    control_motion(page, submit, "native sign-in submit")
    reveal = page.locator("button[data-password-toggle]")
    if not reveal.count():
        reveal = page.locator('button[aria-controls="password"]')
    if not reveal.count():
        reveal = page.locator('#password-show-password')
    control_motion(page, reveal.first, "native password reveal")
    page.locator('input[name="username"]').fill("entry-invalid@example.invalid")
    page.locator('input[name="password"]').fill("NotAnActualCredential123!")
    reveal.first.click()
    check("native password reveal works", page.locator('input[name="password"]').get_attribute("type") == "text")
    reveal.first.click()
    check("native password re-hides", page.locator('input[name="password"]').get_attribute("type") == "password")
    submit.click()
    settle(page)
    check("invalid login displays native validation", bool(re.search(r"Invalid (username|email|user name)|Invalid username or password", page.locator("body").inner_text(), re.I)))
    page.locator('input[name="username"]').fill("")
    page.locator('input[name="password"]').fill("")
    image(page, "login-invalid-native-feedback")

    page.goto(BASE + "/api/auth/register")
    settle(page)
    check("native registration uses unified split shell", page.locator(".entry-page--auth").count() == 1)
    inventory(page, "native registration")
    control_motion(page, page.locator(".entry-form-body a").first, "native back-to-login navigation link")
    responsive(page, "register", form=True)
    control_motion(page, page.locator('input[type="submit"],button[type="submit"]').first, "native registration submit")
    auth = {"email": f"entry-qa-{secrets.token_hex(6)}@example.test", "password": secrets.token_urlsafe(26)}
    PRIVATE.mkdir(parents=True, exist_ok=True)
    auth_path = PRIVATE / "entry-theme-auth.json"
    auth_path.write_text(json.dumps(auth))
    auth_path.chmod(0o600)
    page.locator('input[name="email"]').fill(auth["email"])
    page.locator('input[name="password"]').fill(auth["password"])
    page.locator('input[name="password-confirm"]').fill(auth["password"] + "mismatch")
    page.locator('input[name="firstName"]').fill("Entry")
    page.locator('input[name="lastName"]').fill("Review")
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    settle(page)
    check("native registration rejects mismatched passwords", bool(re.search(r"password.*match|confirmation.*match", page.locator("body").inner_text(), re.I)))
    # Values may be cleared by Keycloak's rejected native POST.
    page.locator('input[name="password"]').fill(auth["password"])
    page.locator('input[name="password-confirm"]').fill(auth["password"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url(BASE + "/", timeout=30000)
    settle(page)
    check("real registration returns through OIDC to onboarding", page.locator(".entry-page--onboard").count() == 1)
    preferences(page)
    inventory(page, "workspace after onboarding")
    # Check representative raw/segmented, icon and disabled controls without any
    # investment mutation, model action or existing-user changes.
    for family in ["tab", "icon", "secondary", "primary", "action"]:
        candidates = page.locator(f'[data-motion-control="{family}"]:visible:not([disabled])')
        if candidates.count():
            control_motion(page, candidates.first, f"workspace {family}")
    disabled = page.locator('button[disabled]:visible')
    if disabled.count():
        control_motion(page, disabled.first, "workspace disabled button", disabled=True)
    page.get_by_role("button", name="Settings", exact=True).click()
    expect(page.get_by_role("dialog", name="Investment preferences")).to_be_visible()
    inventory(page, "settings preferences")
    image(page, "settings-preferences")
    page.keyboard.press("Escape")
    after = page.request.get(BASE + "/api/profile").json()
    check("settings inspection leaves persisted preferences unchanged", after["answers"] == ANSWERS)
    page.get_by_role("button", name="Help", exact=True).click()
    inventory(page, "help dialog")
    image(page, "help-dialog")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Sign out", exact=True).click()
    expect(page.get_by_role("link", name="Sign in", exact=True)).to_be_visible()
    context.clear_cookies()
    page.get_by_role("link", name="Sign in", exact=True).click()
    settle(page)
    page.locator('input[name="username"]').fill(auth["email"])
    page.locator('input[name="password"]').fill(auth["password"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url(BASE + "/", timeout=30000)
    settle(page)
    check("actual login preserves completed profile", page.request.get(BASE + "/api/profile").json()["answers"] == ANSWERS)
    session_path = PRIVATE / "entry-theme-session.json"
    context.storage_state(path=str(session_path))
    session_path.chmod(0o600)
    context.close()



def canvas_interaction(page: Page) -> None:
    page.mouse.move(1, 1)
    page.wait_for_timeout(350)
    observed = page.evaluate("({now:performance.now(),positions:window.__entryQA.positions})")
    token, initial = next((token, pos) for token, pos in observed["positions"].items() if token.startswith("$") and observed["now"] - pos["t"] < 150 and 650 < pos["x"] < 1150 and 220 < pos["y"] < 650)
    page.mouse.move(initial["x"] - 40, initial["y"])
    page.wait_for_timeout(300)
    displaced = page.evaluate("token=>window.__entryQA.positions[token]", token)
    page.mouse.move(1, 1)
    page.wait_for_timeout(550)
    returned = page.evaluate("token=>window.__entryQA.positions[token]", token)
    check("financial particles repel from pointer and spring back", displaced["x"] - initial["x"] > 8 and abs(returned["x"] - initial["x"]) < 5, {"horizontal_displacement": round(displaced["x"]-initial["x"],2), "return_difference": round(returned["x"]-initial["x"],2)})
    # Headless Chromium reports every tab visible, even after minimize. Exercise
    # the actual listener with a synthetic browser visibility signal; do not
    # describe this as a native OS background-tab test.
    page.locator("[data-scramble-group]").first.hover()
    page.wait_for_timeout(80)
    page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,get:()=>true}); document.dispatchEvent(new Event('visibilitychange'))")
    stopped = page.evaluate("window.__entryQA.paintCalls")
    page.wait_for_timeout(350)
    later = page.evaluate("window.__entryQA.paintCalls")
    check("synthetic hidden visibility signal stops canvas work", stopped == later, {"before": stopped, "after": later, "mode": "synthetic browser visibility signal"})
    page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(180)
    check("visibility restoration resumes canvas work", page.evaluate("window.__entryQA.paintCalls") > later)
    page.wait_for_timeout(800)
    targets = page.locator("[data-scramble-text]").evaluate_all("els=>els.map(e=>e.getAttribute('data-scramble-text'))")
    check("visibility restoration clears stale headline hover without pointerleave", visual_texts(page) == targets)
    page.mouse.move(1, 1)


def refresh_auth(browser) -> None:
    """Recheck final shared assets on the already-created, isolated QA identity."""
    context = browser.new_context(viewport={"width":1440,"height":900}, reduced_motion="no-preference")
    configure(context)
    page = context.new_page()
    for route, stem in [("login", "login"), ("register", "register")]:
        page.goto(BASE + "/api/auth/" + route)
        settle(page)
        inventory(page, f"final native {stem}")
        nav = page.locator(".entry-form-body a").first
        control_motion(page, nav, f"final native {stem} navigation")
        responsive(page, stem)
    auth = json.loads((PRIVATE / "entry-theme-auth.json").read_text())
    page.goto(BASE + "/api/auth/login")
    settle(page)
    page.locator('input[name="username"]').fill(auth["email"])
    page.locator('input[name="password"]').fill(auth["password"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url(BASE + "/", timeout=30000)
    settle(page)
    previous = page.request.get(BASE + "/api/profile").json()
    check("final native credential login preserves completed QA profile", previous["answers"] == ANSWERS and previous["complete"])
    csrf = page.request.get(BASE + "/api/me").json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf}
    # Reopen setup only on the identity this test created. Its previous answers
    # are restored even if a presentation check fails; other users are untouched.
    response = page.request.patch(BASE + "/api/profile", headers=headers, data={"expected_version": previous["version"], "answers": {key: None for key in previous["answers"]}})
    check("isolated QA profile can reopen first-setup presentation", response.status == 200 and not response.json()["complete"])
    try:
        page.reload(); settle(page)
        preferences(page)
    finally:
        current = page.request.get(BASE + "/api/profile").json()
        if current["answers"] != previous["answers"]:
            restored = page.request.patch(BASE + "/api/profile", headers=headers, data={"expected_version": current["version"], "answers": previous["answers"]})
            check("isolated QA answers restored after presentation check", restored.status == 200 and restored.json()["answers"] == previous["answers"])
    inventory(page, "final workspace")
    for family in ["tab", "icon", "secondary", "primary", "action"]:
        controls = page.locator(f'[data-motion-control="{family}"]:visible:not([disabled])')
        if controls.count():
            control_motion(page, controls.first, f"final workspace {family}")
    disabled = page.locator('button[disabled]:visible')
    if disabled.count(): control_motion(page, disabled.first, "final workspace disabled button", disabled=True)
    page.get_by_role("button",name="Settings",exact=True).click()
    inventory(page, "final settings")
    image(page,"settings-preferences")
    page.keyboard.press("Escape")
    check("final QA profile remains unchanged", page.request.get(BASE + "/api/profile").json()["answers"] == previous["answers"])
    session_path = PRIVATE / "entry-theme-session.json"
    context.storage_state(path=str(session_path)); session_path.chmod(0o600)
    context.close()


def reduced_and_touch(browser) -> None:
    for mode, options in [("reduced", {"reduced_motion": "reduce"}), ("touch", {"has_touch": True, "is_mobile": True})]:
        context = browser.new_context(viewport={"width": 390 if mode == "touch" else 1440, "height": 844 if mode == "touch" else 900}, **options)
        configure(context)
        page = context.new_page()
        page.goto(BASE)
        settle(page)
        if mode == "reduced":
            targets = page.locator("[data-scramble-text]").evaluate_all("els=>els.map(e=>e.getAttribute('data-scramble-text'))")
            check("reduced motion displays immediately readable title", visual_texts(page) == targets)
            before = page.locator("canvas[data-finance-field]").evaluate("el=>el.toDataURL()")
            page.mouse.move(900, 450)
            page.wait_for_timeout(300)
            after = page.locator("canvas[data-finance-field]").evaluate("el=>el.toDataURL()")
            check("reduced motion financial background remains static", before == after)
            beam = page.locator(".rd-beam").first.evaluate("el=>[getComputedStyle(el,'::before').animationName,getComputedStyle(el,'::after').animationName]")
            check("reduced motion suppresses perimeter beams", all(x == "none" for x in beam), beam)
        control_motion(page, page.get_by_role("link", name="Sign in", exact=True), f"{mode} Sign in", moving=False)
        control_motion(page, page.get_by_role("link", name="Create account", exact=True), f"{mode} Create account", moving=False)
        english_and_width(page, mode)
        image(page, f"landing-{mode}")
        context.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["all", "landing", "auth", "reduced", "refresh"], default="all")
    args = parser.parse_args()
    global PHASE
    PHASE = args.phase
    REPORT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            if args.phase in ("all", "landing"):
                landing(browser)
            if args.phase in ("all", "auth"):
                actual_auth(browser)
            if args.phase == "refresh":
                refresh_auth(browser)
            if args.phase in ("all", "reduced"):
                reduced_and_touch(browser)
            check("no browser JavaScript errors", not RESULT["page_errors"], RESULT["page_errors"])
            check("no model-start or transcription requests", not RESULT["model_requests"])
        finally:
            save()
            browser.close()
    print(f"Passed {len(RESULT['checks'])} checks. Evidence: {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
