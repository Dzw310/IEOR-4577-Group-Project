"""Focused real-browser neon-brand verification; no model/account mutations.

Run after the web and Keycloak images are updated:
  uv run --no-project --with playwright python apps/web/tests/neon_logo_browser.py

Existing isolated QA authentication is read only from ignored .local/qa. Normal
OIDC login is permitted if its stored session expired; no account is created.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/neon-logo"
PRIVATE = ROOT / ".local/qa"
BASE = "http://localhost:8080"
RESULT = {"checks": [], "surfaces": [], "page_errors": [], "blocked_mutations": []}
GEOMETRY = None

OBSERVE_GL = r"""(() => {
  window.__logoQA = {uniforms: [], draws: 0};
  if (!window.WebGL2RenderingContext) return;
  const locations = new WeakMap();
  const originalLocation = WebGL2RenderingContext.prototype.getUniformLocation;
  WebGL2RenderingContext.prototype.getUniformLocation = function(program,name) {
    const value=originalLocation.call(this,program,name);
    if(value) locations.set(value,name);
    return value;
  };
  const originalUniform = WebGL2RenderingContext.prototype.uniform1f;
  WebGL2RenderingContext.prototype.uniform1f = function(location,value) {
    if (this.canvas.matches('.rd-logo-canvas') && locations.get(location)==='uDollarAngle') {
      const qa=window.__logoQA;
      qa.uniforms.push({t:performance.now(),value,first:this.canvas.closest('[data-neon-logo]')===document.querySelector('[data-neon-logo]')});
      if(qa.uniforms.length>2000) qa.uniforms.splice(0,500);
    }
    return originalUniform.call(this,location,value);
  };
  const originalDraw = WebGL2RenderingContext.prototype.drawArrays;
  WebGL2RenderingContext.prototype.drawArrays = function(...args) {
    if(this.canvas.matches('.rd-logo-canvas')) window.__logoQA.draws++;
    return originalDraw.apply(this,args);
  };
})();"""
NO_WEBGL = """(() => {const get=HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext=function(type,...args){return /webgl/i.test(type)?null:get.call(this,type,...args)};})();"""


def save():
    (REPORT / "observations.json").write_text(json.dumps(RESULT, indent=2) + "\n")


def check(name, ok, detail=None):
    RESULT["checks"].append({"check": name, "passed": bool(ok), "detail": detail})
    save()
    print(f"{'PASS' if ok else 'FAIL'} {name}", flush=True)
    if not ok:
        raise AssertionError(name)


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


def surface(page, name, *, ready=None):
    global GEOMETRY
    logos = page.locator("[data-neon-logo]").evaluate_all("""els=>els.filter(e=>e.getClientRects().length).map(e=>{
      const r=e.getBoundingClientRect(),svg=e.querySelector('.rd-logo-svg'),canvas=e.querySelector('.rd-logo-canvas');
      const shape=selector=>[...e.querySelectorAll(selector+' path')].map(p=>p.getAttribute('d'));
      return {ready:e.dataset.neonReady||null, width:r.width,height:r.height,
        svgWidth:svg.getBoundingClientRect().width,svgHeight:svg.getBoundingClientRect().height,
        svgOpacity:getComputedStyle(svg).opacity,canvasOpacity:canvas?getComputedStyle(canvas).opacity:null,
        backing:canvas?[canvas.width,canvas.height]:null,dpr:devicePixelRatio,
        bolts:shape('.rd-logo-bolts'),dollar:shape('.rd-logo-dollar')};
    })""")
    check(f"{name}: shared two-bolt/dollar graphic present", bool(logos) and all(len(l["bolts"]) == 2 and len(l["dollar"]) == 2 for l in logos), logos)
    geometry = {"bolts": logos[0]["bolts"], "dollar": logos[0]["dollar"]}
    if GEOMETRY is None:
        GEOMETRY = geometry
    check(f"{name}: identical brand geometry", all({"bolts": l["bolts"], "dollar": l["dollar"]} == GEOMETRY for l in logos))
    if ready is not None:
        check(f"{name}: {'WebGL active' if ready else 'SVG fallback visible'}", all(l["ready"] == "true" for l in logos) if ready else all(l["ready"] is None and float(l["svgOpacity"]) > .9 for l in logos))
    check(f"{name}: fallback geometry fills host", all(abs(l["svgWidth"]-l["width"]) < 1 and abs(l["svgHeight"]-l["height"]) < 1 for l in logos))
    layout = page.evaluate("({width:innerWidth,scroll:document.documentElement.scrollWidth,cjk:/[\\u3400-\\u9fff]/.test(document.body.innerText)})")
    check(f"{name}: English and no page overflow", layout["scroll"] <= layout["width"] + 1 and not layout["cjk"], layout)
    RESULT["surfaces"].append({"name": name, "logos": logos})
    save()


def image(page, name):
    page.screenshot(path=str(REPORT / f"{name}.png"), full_page=True)


def hover_samples(page, *, reenter=False, fallback=False):
    logo = page.locator("[data-neon-logo]").first
    page.mouse.move(1, 1)
    page.wait_for_timeout(120)
    page.evaluate("window.__logoQA.uniforms=[]")
    logo.evaluate("""el=>{window.__logoQA.motion=[];const start=performance.now();
      function sample(now){const dollar=el.querySelector('.rd-logo-dollar'),bolts=el.querySelector('.rd-logo-bolts');
        const match=dollar.style.transform.match(/rotate\\(([-\\d.]+)deg\\)/);
        window.__logoQA.motion.push({t:now-start,angle:match?Number(match[1]):0,bolts:JSON.stringify(['a','b','c','d','e','f'].map(key=>Number(bolts.getCTM()[key].toFixed(6)))),dollar:getComputedStyle(dollar).transform});
        if(now-start<1200)requestAnimationFrame(sample);
      } requestAnimationFrame(sample);
    }""")
    logo.hover()
    page.wait_for_timeout(250)
    if reenter:
        page.mouse.move(1, 1)
        page.wait_for_timeout(80)
        logo.hover()
    page.wait_for_timeout(1020)
    samples = page.evaluate("window.__logoQA.motion")
    uniforms = page.evaluate("window.__logoQA.uniforms.filter(x=>x.first)")
    angles = [s["angle"] for s in samples]
    turns = [u["value"] for u in uniforms]
    check(f"{'re-entry' if reenter else 'hover'}: dollar rotates one complete turn", max(angles) >= 350 and any(40 < angle < 320 for angle in angles), {"minimum_angle": min(angles), "maximum_angle": max(angles), "last_angle": angles[-1]})
    check(f"{'re-entry' if reenter else 'hover'}: both bolts stay fixed", len({s["bolts"] for s in samples}) == 1, {"bolt_transform": samples[0]["bolts"]})
    if not fallback:
        check(f"{'re-entry' if reenter else 'hover'}: actual WebGL dollar angle advances", bool(turns) and max(turns) >= 6.0 and any(.5 < angle < 5.5 for angle in turns), {"uniform_min_radians": min(turns, default=0), "uniform_max_radians": max(turns, default=0)})
    # Completed turn stays at a stable equivalent orientation and no second turn
    # is introduced by pointer re-entry before the first has finished.
    tail = [s["angle"] for s in samples if s["t"] > 1080]
    check(f"{'re-entry' if reenter else 'hover'}: turn settles without stacking", bool(tail) and max(tail)-min(tail) < .5, {"tail_angles": tail})
    page.mouse.move(1, 1)


def closeup(page, name):
    logo = page.locator("[data-neon-logo]").first
    original = logo.get_attribute("style")
    logo.evaluate("el=>Object.assign(el.style,{width:'220px',height:'220px',position:'fixed',left:'60px',top:'60px',zIndex:'9999'})")
    page.wait_for_timeout(250)
    logo.screenshot(path=str(REPORT / f"{name}-enlarged-rest.png"))
    logo.hover()
    page.wait_for_timeout(330)
    logo.screenshot(path=str(REPORT / f"{name}-enlarged-hover.png"))
    page.mouse.move(1, 1)
    page.wait_for_timeout(1000)
    if original is None:
        logo.evaluate("el=>el.removeAttribute('style')")
    else:
        logo.evaluate("(el,value)=>el.setAttribute('style',value)", original)
    page.wait_for_timeout(150)


def public_surfaces(browser):
    context = browser.new_context(viewport={"width":1440,"height":900}, device_scale_factor=2)
    configure(context)
    page = context.new_page()
    page.goto(BASE)
    settle(page)
    page.locator('[data-neon-logo][data-neon-ready="true"]').first.wait_for(state="attached")
    page.wait_for_timeout(150)
    surface(page, "landing retina", ready=True)
    backing = page.locator("[data-neon-logo]").first.evaluate("el=>({width:el.getBoundingClientRect().width,buffer:el.querySelector('canvas').width,dpr:devicePixelRatio})")
    check("retina canvas uses device-resolution backing", backing["buffer"] >= backing["width"] * 1.9, backing)
    RESULT["renderer"] = page.locator(".rd-logo-canvas").first.evaluate("canvas=>{const gl=canvas.getContext('webgl2'); const ext=gl.getExtension('WEBGL_debug_renderer_info'); return {version:gl.getParameter(gl.VERSION),renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)}}")
    hover_samples(page)
    hover_samples(page, reenter=True)
    page.wait_for_timeout(250)
    image(page, "landing-desktop")
    closeup(page, "logo-webgl")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_timeout(200)
    surface(page, "landing mobile")
    image(page, "landing-mobile")
    for route in ["login", "register"]:
        page.set_viewport_size({"width":1440,"height":900})
        page.goto(BASE + "/api/auth/" + route)
        settle(page)
        page.wait_for_timeout(200)
        surface(page, route, ready=True)
        image(page, f"{route}-desktop")
        page.set_viewport_size({"width":390,"height":844})
        page.wait_for_timeout(200)
        surface(page, f"{route} mobile")
        image(page, f"{route}-mobile")
    lost = page.locator(".rd-logo-canvas").first.evaluate("canvas=>{const extension=canvas.getContext('webgl2').getExtension('WEBGL_lose_context');if(!extension)return false;extension.loseContext();return true}")
    if lost:
        page.wait_for_timeout(150)
        fallback = page.locator("[data-neon-logo]").first.evaluate("el=>({ready:el.dataset.neonReady||null,opacity:getComputedStyle(el.querySelector('.rd-logo-svg')).opacity})")
        check("actual WebGL context loss reveals vector fallback", fallback["ready"] is None and float(fallback["opacity"]) > .9, fallback)
    else:
        RESULT["context_loss_note"] = "Browser did not expose WEBGL_lose_context; unavailable-context fallback tested separately."
    context.close()


def workspace(browser):
    session = PRIVATE / "entry-theme-session.json"
    context = browser.new_context(viewport={"width":1440,"height":900}, storage_state=str(session) if session.exists() else None)
    configure(context)
    page = context.new_page()
    page.goto(BASE); settle(page)
    if not page.get_by_role("heading", name="Portfolio", exact=True).count():
        auth = json.loads((PRIVATE / "entry-theme-auth.json").read_text())
        page.goto(BASE + "/api/auth/login")
        page.wait_for_load_state("networkidle")
        if page.locator('input[name="username"]').count():
            page.locator('input[name="username"]').fill(auth["email"])
            page.locator('input[name="password"]').fill(auth["password"])
            page.locator('input[type="submit"],button[type="submit"]').first.click()
        page.wait_for_url(BASE + "/", timeout=30000)
        settle(page)
    expect(page.get_by_role("heading", name="Portfolio", exact=True)).to_be_visible()
    profile_before = page.request.get(BASE + "/api/profile").json()
    page.wait_for_timeout(200)
    surface(page, "existing QA workspace", ready=True)
    image(page, "workspace-desktop")
    page.set_viewport_size({"width":390,"height":844}); page.wait_for_timeout(200)
    surface(page, "workspace mobile")
    image(page, "workspace-mobile")
    check("workspace inspection preserves profile version and answers", page.request.get(BASE + "/api/profile").json() == profile_before)
    context.close()


def fallback_modes(browser):
    for mode, options in [
        ("reduced", {"reduced_motion":"reduce"}),
        ("touch", {"has_touch":True,"is_mobile":True,"viewport":{"width":390,"height":844}}),
        ("no-webgl", {}),
    ]:
        context = browser.new_context(viewport={"width":1440,"height":900}, **options) if "viewport" not in options else browser.new_context(**options)
        configure(context, fallback=mode=="no-webgl")
        page = context.new_page(); page.goto(BASE); settle(page)
        page.wait_for_timeout(200)
        surface(page, mode, ready=False if mode in ("reduced","no-webgl") else None)
        logo = page.locator("[data-neon-logo]").first
        if mode in ("reduced", "touch"):
            before = logo.locator(".rd-logo-dollar").get_attribute("style")
            logo.hover(); page.wait_for_timeout(1100)
            after = logo.locator(".rd-logo-dollar").get_attribute("style")
            check(f"{mode}: hover dollar rotation suppressed", before == after, {"before":before,"after":after})
        else:
            hover_samples(page, fallback=True)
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
    print(f"Passed {len(RESULT['checks'])} logo checks. Evidence: {REPORT}", flush=True)


if __name__ == "__main__":
    main()
