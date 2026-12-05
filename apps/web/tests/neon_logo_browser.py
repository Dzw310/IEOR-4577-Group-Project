"""Focused real-browser neon-brand verification; no model/account mutations.

Run after the web and Keycloak images are updated:
  uv run --no-project --with playwright python apps/web/tests/neon_logo_browser.py

The mark is one sphere-traced 3D solid, so this harness measures what the renderer
actually does rather than a CSS stand-in: it reads the real `uAngle`/`uHand` uniforms,
samples the rendered framebuffer for drift, fade and pointer light, and compares the
fallback stroke widths against the tube radii served in `logo.js`.

Existing isolated QA authentication is read only from ignored .local/qa. Normal
OIDC login is permitted if its stored session expired; no account is created. When
those fixtures are absent the workspace surface is skipped and recorded, not faked.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/neon-logo"
PRIVATE = ROOT / ".local/qa"
BASE = "http://localhost:8080"
RESULT = {"checks": [], "surfaces": [], "page_errors": [], "blocked_mutations": [], "notes": []}
GEOMETRY = None

# Observes the renderer from outside: uniform values, draw calls and, on demand,
# the rendered framebuffer itself. Framebuffer sampling keeps every photometric
# claim independent of whatever animates behind the mark on the page.
OBSERVE_GL = r"""(() => {
  window.__logoQA = {angles: [], hands: [], draws: 0, sample: false, samples: []};
  if (!window.WebGL2RenderingContext) return;
  const names = new WeakMap();
  const originalLocation = WebGL2RenderingContext.prototype.getUniformLocation;
  WebGL2RenderingContext.prototype.getUniformLocation = function(program, name) {
    const value = originalLocation.call(this, program, name);
    if (value) names.set(value, name);
    return value;
  };
  const isMark = canvas => canvas.matches('.rd-logo-canvas');
  const originalFloat = WebGL2RenderingContext.prototype.uniform1f;
  WebGL2RenderingContext.prototype.uniform1f = function(location, value) {
    if (isMark(this.canvas) && names.get(location) === 'uAngle') window.__logoQA.angles.push(value);
    return originalFloat.call(this, location, value);
  };
  const originalVector = WebGL2RenderingContext.prototype.uniform3f;
  WebGL2RenderingContext.prototype.uniform3f = function(location, x, y, z) {
    if (isMark(this.canvas) && names.get(location) === 'uHand') window.__logoQA.hands.push(z);
    return originalVector.call(this, location, x, y, z);
  };
  const measure = gl => {
    const width = gl.drawingBufferWidth, height = gl.drawingBufferHeight;
    const buffer = new Uint8Array(width * height * 4);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, buffer);
    // Sum every channel: the neon's green clips at 255, so a max-channel metric
    // would hide the red light the pointer halo adds to lit tube pixels.
    let energy = 0, core = 0;
    let left = null, right = null, top = null, bottom = null;
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const offset = (y * width + x) * 4;
        const r = buffer[offset], g = buffer[offset + 1], b = buffer[offset + 2];
        energy += (r + g + b) / (3 * 255);
        const value = Math.max(r, g, b);
        if (value > 200) {
          core++;
          left = left === null ? x : Math.min(left, x);
          right = right === null ? x : Math.max(right, x);
          top = top === null ? y : Math.min(top, y);
          bottom = bottom === null ? y : Math.max(bottom, y);
        }
      }
    }
    const pixels = width * height;
    // Drift is measured from the ink bounding box, so no centroid is reported.
    return {energy: energy / pixels, coverage: core / pixels,
            left: left === null ? null : left / width, right: right === null ? null : right / width,
            top: top === null ? null : top / height, bottom: bottom === null ? null : bottom / height};
  };
  const originalDraw = WebGL2RenderingContext.prototype.drawArrays;
  WebGL2RenderingContext.prototype.drawArrays = function(...args) {
    if (!isMark(this.canvas)) return originalDraw.apply(this, args);
    window.__logoQA.draws++;
    const result = originalDraw.apply(this, args);
    if (window.__logoQA.sample && window.__logoQA.samples.length < 240) window.__logoQA.samples.push(measure(this));
    return result;
  };
})();"""

NO_WEBGL = r"""(() => {const get = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function(type, ...args) {
  return /webgl/i.test(type) ? null : get.call(this, type, ...args);
};})();"""


def save():
    (REPORT / "observations.json").write_text(json.dumps(RESULT, indent=2) + "\n")


def check(name, ok, detail=None):
    RESULT["checks"].append({"check": name, "passed": bool(ok), "detail": detail})
    save()
    print(f"{'PASS' if ok else 'FAIL'} {name}", flush=True)
    if not ok:
        raise AssertionError(name)


def note(text):
    RESULT["notes"].append(text)
    save()
    print(f"NOTE {text}", flush=True)


def configure(context, *, fallback=False):
    context.add_init_script(OBSERVE_GL)
    if fallback:
        context.add_init_script(NO_WEBGL)

    def guard(route):
        request = route.request
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            RESULT["blocked_mutations"].append({"path": urlparse(request.url).path, "method": request.method})
            route.abort()
        else:
            route.continue_()

    context.route("**/api/**", guard)
    context.on("page", lambda page: page.on("pageerror", lambda error: RESULT["page_errors"].append(str(error))))


def settle(page):
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")
    page.locator("[data-neon-logo] .rd-logo-svg").first.wait_for(state="attached")


def tube_radii(page):
    """Read the served renderer's own radii so expectations cannot drift from it."""
    source = page.evaluate("fetch('/entry/logo.js').then(response => response.text())")
    found = {}
    for group, radius in re.findall(r"\{ group: '(bolts|dollar)', r: ([\d.]+)", source):
        found.setdefault(group, radius)
    return {group: f"{float(radius) * 2:.2f}" for group, radius in found.items()}


def surface(page, name, *, ready=True, widths=None):
    global GEOMETRY
    logos = page.locator("[data-neon-logo]").evaluate_all("""els => els.filter(e => e.getClientRects().length).map(e => {
      const svg = e.querySelector('.rd-logo-svg'), canvas = e.querySelector('.rd-logo-canvas');
      const paths = selector => [...e.querySelectorAll(selector + ' path')].map(p => p.getAttribute('d'));
      return {ready: e.dataset.neonReady || null, width: e.getBoundingClientRect().width,
        height: e.getBoundingClientRect().height, svgOpacity: getComputedStyle(svg).opacity,
        canvasOpacity: canvas ? getComputedStyle(canvas).opacity : null,
        backing: canvas ? [canvas.width, canvas.height] : null, dpr: devicePixelRatio,
        boltsWidth: e.querySelector('.rd-logo-bolts').getAttribute('stroke-width'),
        dollarWidth: e.querySelector('.rd-logo-dollar').getAttribute('stroke-width'),
        bolts: paths('.rd-logo-bolts'), dollar: paths('.rd-logo-dollar')};
    })""")
    check(f"{name}: mark present on every brand surface", bool(logos), logos)
    geometry = {"bolts": logos[0]["bolts"], "dollar": logos[0]["dollar"]}
    if GEOMETRY is None:
        GEOMETRY = geometry
    check(f"{name}: identical bolt and dollar paths across surfaces",
          all({"bolts": l["bolts"], "dollar": l["dollar"]} == GEOMETRY for l in logos))
    expected = widths or tube_radii(page)
    check(f"{name}: fallback strokes match the served tube radii",
          all(l["boltsWidth"] == expected["bolts"] and l["dollarWidth"] == expected["dollar"] for l in logos),
          {"expected": expected, "observed": [(l["boltsWidth"], l["dollarWidth"]) for l in logos]})
    if ready:
        check(f"{name}: WebGL renderer active",
              all(l["ready"] == "true" and float(l["canvasOpacity"]) > .9 for l in logos), logos)
        check(f"{name}: canvas backing store matches device pixels",
              all(abs(l["backing"][0] - round(l["width"] * min(l["dpr"], 2))) <= 1 for l in logos),
              [(l["width"], l["backing"], l["dpr"]) for l in logos])
    else:
        check(f"{name}: vector fallback visible",
              all(l["ready"] is None and float(l["svgOpacity"]) > .9 for l in logos), logos)
    layout = page.evaluate("({width: innerWidth, scroll: document.documentElement.scrollWidth, cjk: /[\\u3400-\\u9fff]/.test(document.body.innerText)})")
    check(f"{name}: English copy and no horizontal overflow",
          layout["scroll"] <= layout["width"] + 1 and not layout["cjk"], layout)
    RESULT["surfaces"].append({"name": name, "logos": logos})
    save()


def image(page, name):
    page.screenshot(path=str(REPORT / f"{name}.png"), full_page=True)


def enlarge(page):
    """Pin one mark to a fixed 240px box so photometric sampling has room."""
    page.evaluate("""() => {const host = document.querySelector('[data-neon-logo]');
      Object.assign(host.style, {width: '240px', height: '240px', position: 'fixed', left: '80px', top: '120px', zIndex: 9999});}""")
    page.wait_for_timeout(300)
    return page.locator("[data-neon-logo]").first.bounding_box()


def restore(page):
    page.evaluate("document.querySelector('[data-neon-logo]').removeAttribute('style')")
    page.mouse.move(1, 1)
    page.wait_for_timeout(200)


def sample_turn(page, box):
    """Record every rendered frame of one hover turn plus the real uniform values."""
    center_x = box["x"] + box["width"] / 2
    center_y = box["y"] + box["height"] / 2
    page.evaluate("window.__logoQA.angles = []; window.__logoQA.samples = []; window.__logoQA.sample = true")
    page.mouse.move(center_x - box["width"] * .3, center_y)
    # The renderer stops drawing once the turn settles, so the last recorded frame is
    # the resting mark painted after the angle returned to zero.
    page.wait_for_timeout(1500)
    frames = page.evaluate("window.__logoQA.samples")
    angles = page.evaluate("window.__logoQA.angles")
    page.evaluate("window.__logoQA.sample = false")
    return frames, (frames[-1] if frames else None), angles


def motion_checks(page, box):
    rest = None
    frames, settled, angles = sample_turn(page, box)
    check("hover: WebGL turn angle sweeps one full revolution", bool(angles) and max(angles) > 6.0,
          {"min": min(angles, default=0), "max": max(angles, default=0)})
    check("hover: turn returns to its starting orientation", bool(angles) and abs(angles[-1]) < 1e-6,
          {"last": angles[-1] if angles else None})
    centres = [(f["left"] + f["right"]) / 2 for f in frames if f["left"] is not None]
    check("turn: mark stays centred with no lateral drift", bool(centres) and max(abs(c - .5) for c in centres) < .06,
          {"frames": [round(c, 4) for c in centres]})
    check("turn: ink never clips the host box",
          all(f["left"] > 0 and f["right"] < 1 and f["top"] > 0 and f["bottom"] < 1 for f in frames),
          [{"l": round(f["left"], 3), "r": round(f["right"], 3)} for f in frames])
    # Edge-on angles legitimately project less area and show grazing flanks, so the
    # fade test is relative: the mark must stay clearly visible at every angle.
    coverages = [f["coverage"] for f in frames]
    ratios = [f["energy"] / f["coverage"] for f in frames if f["coverage"]]
    check("turn: no fade-out mid revolution", min(coverages) > .02 and min(ratios) > .6 * max(ratios),
          {"min_coverage": round(min(coverages), 4), "brightness_ratio_min": round(min(ratios), 3),
           "brightness_ratio_max": round(max(ratios), 3)})
    peak = max(f["coverage"] for f in frames) if frames else 0
    check("turn: settles back to a face-on resting mark",
          bool(settled) and settled["coverage"] >= .9 * peak, {"settled": settled, "peak_coverage": round(peak, 4)})

    # Pointer light: compare two settled frames with the turn back at zero, so only
    # the halo differs. Both are read from the framebuffer, never a page screenshot.
    page.evaluate("window.__logoQA.samples = []; window.__logoQA.sample = true; window.__logoQA.hands = []")
    page.mouse.move(box["x"] + box["width"] * .66, box["y"] + box["height"] * .4)
    page.wait_for_timeout(1400)
    lit = page.evaluate("window.__logoQA.samples.slice(-1)[0]")
    powered = page.evaluate("window.__logoQA.hands")
    check("hover: pointer light ramps up in the shader", bool(powered) and max(powered) > .9,
          {"max_power": max(powered, default=0)})
    check("hover: pointer light adds measurable neon energy", bool(lit) and lit["energy"] > .13,
          {"lit_energy": round(lit["energy"], 4) if lit else None})

    page.mouse.move(1, 1)
    page.wait_for_timeout(1200)
    released = page.evaluate("window.__logoQA.hands")
    check("leave: pointer light decays back to zero", bool(released) and abs(released[-1]) < .01,
          {"last_power": released[-1] if released else None})
    page.evaluate("window.__logoQA.samples = []; window.__logoQA.sample = true")
    page.mouse.move(box["x"] + box["width"] * .2, box["y"] + box["height"] * .8)
    page.wait_for_timeout(60)
    page.mouse.move(1, 1)
    page.wait_for_timeout(1200)
    dark = page.evaluate("window.__logoQA.samples.slice(-1)[0]")
    page.evaluate("window.__logoQA.sample = false")
    check("hover: halo is brighter than the resting mark", bool(lit and dark) and lit["energy"] > dark["energy"] * 1.02,
          {"lit_energy": round(lit["energy"], 4) if lit else None, "rest_energy": round(dark["energy"], 4) if dark else None})

    # Re-entry during an active turn must not stack or restart a second revolution.
    page.evaluate("window.__logoQA.angles = []")
    page.mouse.move(box["x"] + box["width"] * .3, box["y"] + box["height"] / 2)
    page.wait_for_timeout(250)
    page.mouse.move(1, 1)
    page.wait_for_timeout(60)
    page.mouse.move(box["x"] + box["width"] * .32, box["y"] + box["height"] / 2 + 4)
    page.wait_for_timeout(1200)
    reentry = page.evaluate("window.__logoQA.angles")
    check("re-entry: no stacked or restarted turn", bool(reentry) and max(reentry) < 7.0 and abs(reentry[-1]) < 1e-6,
          {"max": max(reentry, default=0), "last": reentry[-1] if reentry else None})


def closeup(page, name):
    logo = page.locator("[data-neon-logo]").first
    original = logo.get_attribute("style")
    logo.evaluate("el=>Object.assign(el.style,{width:'220px',height:'220px',position:'fixed',left:'60px',top:'60px',zIndex:'9999'})")
    page.wait_for_timeout(250)
    logo.screenshot(path=str(REPORT / f"{name}-enlarged-rest.png"))
    logo.hover()
    page.wait_for_timeout(330)
    logo.screenshot(path=str(REPORT / f"{name}-enlarged-turn.png"))
    page.wait_for_timeout(900)
    logo.screenshot(path=str(REPORT / f"{name}-enlarged-hover.png"))
    page.mouse.move(1, 1)
    page.wait_for_timeout(1000)
    if original is None:
        logo.evaluate("el=>el.removeAttribute('style')")
    else:
        logo.evaluate("(el,value)=>el.setAttribute('style',value)", original)
    page.wait_for_timeout(150)


def public_surfaces(browser):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    configure(context)
    page = context.new_page()
    page.goto(BASE, wait_until="load")
    page.wait_for_selector("[data-neon-logo][data-neon-ready='true']", timeout=15000)
    surface(page, "landing desktop")

    box = enlarge(page)
    motion_checks(page, box)
    restore(page)
    image(page, "landing-desktop")
    closeup(page, "logo-webgl")

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(250)
    surface(page, "landing mobile")
    image(page, "landing-mobile")

    for route in ("login", "register"):
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto(BASE + "/api/auth/" + route)
        settle(page)
        page.wait_for_selector("[data-neon-logo][data-neon-ready='true']", timeout=15000)
        surface(page, route)
        image(page, f"{route}-desktop")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        surface(page, f"{route} mobile")
        image(page, f"{route}-mobile")

    # Context loss must expose the readable vector mark instead of a blank canvas.
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(BASE, wait_until="load")
    page.wait_for_selector("[data-neon-logo][data-neon-ready='true']", timeout=15000)
    lost = page.evaluate("""() => {const canvas = document.querySelector('[data-neon-logo] .rd-logo-canvas');
      const gl = canvas.getContext('webgl2');
      const extension = gl && gl.getExtension('WEBGL_lose_context');
      if (!extension) return false;
      extension.loseContext();
      return true}""")
    page.wait_for_timeout(200)
    fallback = page.evaluate("""() => {const el = document.querySelector('[data-neon-logo]');
      return {ready: el.dataset.neonReady || null, opacity: getComputedStyle(el.querySelector('.rd-logo-svg')).opacity}}""")
    if lost:
        check("actual WebGL context loss reveals the vector fallback",
              fallback["ready"] is None and float(fallback["opacity"]) > .9, fallback)
    else:
        note("Browser did not expose WEBGL_lose_context; unavailable-context fallback covered separately.")
    context.close()


def workspace(browser):
    session = PRIVATE / "entry-theme-session.json"
    auth = PRIVATE / "entry-theme-auth.json"
    if not session.exists() and not auth.exists():
        note("No .local/qa fixtures on this machine; the authenticated workspace surface was skipped.")
        return
    context = browser.new_context(viewport={"width": 1440, "height": 900}, storage_state=str(session) if session.exists() else None)
    configure(context)
    page = context.new_page()
    page.goto(BASE); settle(page)
    if not page.get_by_role("heading", name="Portfolio", exact=True).count():
        credentials = json.loads(auth.read_text())
        page.goto(BASE + "/api/auth/login")
        page.wait_for_load_state("networkidle")
        if page.locator('input[name="username"]').count():
            page.locator('input[name="username"]').fill(credentials["email"])
            page.locator('input[name="password"]').fill(credentials["password"])
            page.locator('input[type="submit"],button[type="submit"]').first.click()
        page.wait_for_url(BASE + "/", timeout=30000)
        settle(page)
    expect(page.get_by_role("heading", name="Portfolio", exact=True)).to_be_visible()
    profile_before = page.request.get(BASE + "/api/profile").json()
    page.wait_for_timeout(200)
    surface(page, "existing QA workspace")
    image(page, "workspace-desktop")
    page.set_viewport_size({"width": 390, "height": 844}); page.wait_for_timeout(200)
    surface(page, "workspace mobile")
    image(page, "workspace-mobile")
    check("workspace inspection preserves profile version and answers",
          page.request.get(BASE + "/api/profile").json() == profile_before)
    context.close()


def fallback_modes(browser):
    for mode, options in [("reduced", {"reduced_motion": "reduce"}),
                          ("touch", {"has_touch": True, "is_mobile": True}),
                          ("no-webgl", {})]:
        touch = mode == "touch"
        context = browser.new_context(viewport={"width": 390 if touch else 1440, "height": 844 if touch else 900}, **options)
        configure(context, fallback=mode == "no-webgl")
        page = context.new_page()
        if touch:
            # Playwright does not emulate pointer/hover media features on its own.
            session = context.new_cdp_session(page)
            session.send("Emulation.setEmulatedMedia", {"features": [
                {"name": "pointer", "value": "coarse"}, {"name": "hover", "value": "none"}]})
        page.goto(BASE, wait_until="load")
        settle(page)
        page.wait_for_timeout(200)
        surface(page, mode, ready=mode == "touch")
        pointers = page.evaluate("({fine: matchMedia('(hover: hover) and (pointer: fine)').matches, coarse: matchMedia('(pointer: coarse)').matches})")
        RESULT.setdefault("pointers", {})[mode] = pointers
        logo = page.locator("[data-neon-logo]").first
        box = logo.bounding_box()
        if touch:
            page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        else:
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.wait_for_timeout(1100)
        angles = page.evaluate("window.__logoQA.angles")
        draws = page.evaluate("window.__logoQA.draws")
        if mode in ("reduced", "touch"):
            # Idle frames still upload uAngle, so a suppressed turn means the angle
            # never leaves zero rather than that no samples exist at all.
            check(f"{mode}: hover turn suppressed", not [a for a in angles if abs(a) > 1e-6],
                  {"frames": len(angles), "max_angle": max(angles, default=0), "draws": draws})
        else:
            check("no-webgl: fallback keeps the served stroke widths",
                  logo.locator(".rd-logo-bolts").get_attribute("stroke-width") == tube_radii(page)["bolts"])
            closeup(page, "logo-svg-fallback")
        image(page, f"landing-{mode}")
        context.close()


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            public_surfaces(browser)
            workspace(browser)
            fallback_modes(browser)
            check("no browser JavaScript errors", not RESULT["page_errors"], RESULT["page_errors"])
            check("no API mutations or model calls attempted", not RESULT["blocked_mutations"], RESULT["blocked_mutations"])
        finally:
            save()
            browser.close()
    passed = sum(1 for entry in RESULT["checks"] if entry["passed"])
    print(f"Passed {passed}/{len(RESULT['checks'])} logo checks. Evidence: {REPORT}", flush=True)


if __name__ == "__main__":
    main()
