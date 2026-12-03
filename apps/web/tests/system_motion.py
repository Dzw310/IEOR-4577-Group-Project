"""Rendered normal/reduced-motion gates on real app. No paid or portfolio mutations."""

import base64
import io
import json
import math
import re
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"


def canvas_frame(page):
    data = page.locator("canvas.finance-field").evaluate('el=>el.toDataURL("image/png")')
    return Image.open(io.BytesIO(base64.b64decode(data.split(",")[1]))).convert("RGBA")


def diff_region(a, b, box):
    ax = a.load()
    bx = b.load()
    total = 0
    count = 0
    for y in range(box[1], box[3], 2):
        for x in range(box[0], box[2], 2):
            total += sum(abs(ax[x, y][i] - bx[x, y][i]) for i in range(4))
            count += 4
    return total / count


results = {}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for mode in ["no-preference", "reduce"]:
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=1,
            reduced_motion=mode,
            record_video_dir=str(REPORT / "videos"),
            record_video_size={"width": 1440, "height": 900},
        )
        ctx.add_init_script(
            """window.__scrambleSamples=[];const o=new MutationObserver(()=>{const h=document.querySelector('.login-panel h1');if(h&&!window.__scrambleSamples.includes(h.innerText))window.__scrambleSamples.push(h.innerText)});o.observe(document,{childList:true,subtree:true,characterData:true});"""
        )
        page = ctx.new_page()
        video = page.video
        page.goto(BASE, wait_until="domcontentloaded")
        page.wait_for_selector(".login-panel h1")
        first = page.locator(".login-panel h1").inner_text()
        if mode == "no-preference":
            page.wait_for_function("window.__scrambleSamples.some(s=>/[0-9$]/.test(s))")
            capture = ctx.new_cdp_session(page).send("Page.captureScreenshot", {"format": "png"})
            (REPORT / "motion-login-scramble.png").write_bytes(base64.b64decode(capture["data"]))
        page.screenshot(path=str(REPORT / f"motion-login-start-{mode}.png"))
        page.wait_for_timeout(1100)
        settled = page.locator(".login-panel h1").inner_text()
        page.evaluate("document.fonts.ready")
        page.mouse.move(20, 20)
        page.wait_for_timeout(100)
        before = canvas_frame(page)
        page.mouse.move(1120, 450)
        page.wait_for_timeout(70)
        after = canvas_frame(page)
        local = diff_region(before, after, (980, 310, 1260, 590))
        ambient = diff_region(before, after, (560, 310, 840, 590))
        beam = page.locator(".login-rule").evaluate('el=>getComputedStyle(el,"::after").animationName')
        page.screenshot(path=str(REPORT / f"motion-login-pointer-{mode}.png"))
        results[mode] = {
            "scramble_initial": first,
            "scramble_settled": settled,
            "scramble_samples": page.evaluate("window.__scrambleSamples"),
            "canvas_local_pixel_difference": round(local, 4),
            "canvas_ambient_difference": round(ambient, 4),
            "repulsion_ratio": round(local / max(0.0001, ambient), 2),
            "login_beam_animation": beam,
        }
        print(json.dumps({"mode": mode, **results[mode]}))
        (REPORT / "motion-observations.json").write_text(json.dumps(results, indent=2) + "\n")
        if mode == "no-preference":
            assert any(re.search(r"[0-9$]", value) for value in results[mode]["scramble_samples"])
            assert local > ambient and beam == "border-beam"
        else:
            assert first == settled and local == 0 and ambient == 0 and beam == "none"
        page.wait_for_timeout(300)
        ctx.close()
        Path(video.path()).rename(REPORT / "videos" / f"login-{mode}.webm")
        ctx = browser.new_context(
            storage_state=str(ROOT / ".local/qa/frontend-session.json"),
            viewport={"width": 1440, "height": 900},
            reduced_motion=mode,
            record_video_dir=str(REPORT / "videos"),
            record_video_size={"width": 1440, "height": 900},
        )
        ctx.add_init_script(
            """window.__flapSamples=[];const obs=new MutationObserver(()=>{const el=document.querySelector('.flap-digit');if(el&&!window.__flapSeen){window.__flapSeen=true;let n=0;const sample=()=>{window.__flapSamples.push({animation:getComputedStyle(el).animationName,transform:getComputedStyle(el).transform});if(++n<15)requestAnimationFrame(sample)};requestAnimationFrame(sample)}});obs.observe(document,{childList:true,subtree:true});"""
        )
        page = ctx.new_page()
        video = page.video
        page.goto(BASE)
        page.wait_for_load_state("networkidle")
        expect(page.get_by_role("heading", name="Portfolio", exact=True)).to_be_visible()
        page.wait_for_timeout(350)
        samples = page.evaluate("window.__flapSamples")
        assert samples
        button = page.locator(".workspace-toolbar .button.primary")
        box = button.bounding_box()
        page.mouse.move(box["x"] + box["width"] - 3, box["y"] + 5)
        page.wait_for_timeout(220)
        magnet = button.evaluate(
            'el=>({x:el.style.getPropertyValue("--mag-x"),y:el.style.getPropertyValue("--mag-y"),transform:getComputedStyle(el).transform})'
        )
        card = page.locator("[data-widget-id]").first
        spot = card.locator(".spotlight")
        box = spot.bounding_box()
        page.mouse.move(box["x"] + 130, box["y"] + 90)
        page.wait_for_timeout(220)
        spotlight = spot.evaluate(
            'el=>({x:el.style.getPropertyValue("--spot-x"),y:el.style.getPropertyValue("--spot-y"),opacity:getComputedStyle(el,"::before").opacity,background:getComputedStyle(el,"::before").backgroundImage})'
        )
        composer = page.get_by_role("textbox", name="Message the advisor")
        composer.focus()
        beam = page.locator(".composer").evaluate('el=>getComputedStyle(el,"::before").animationName')
        handle = card.locator(".drag-handle")
        box = handle.bounding_box()
        start = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        target = (start[0] - 330, start[1] + 110)
        layout = ctx.request.get(BASE + "/api/dashboard").json()["layout"]
        page.mouse.move(*start)
        page.mouse.down()
        page.mouse.move(*target, steps=1)
        expect(page.locator(".drag-ghost")).to_be_visible()

        def ghost():
            return page.locator(".drag-ghost").evaluate(
                "el=>{const m=new DOMMatrix(getComputedStyle(el).transform);return {x:m.m41,y:m.m42,rotation:Math.atan2(m.m12,m.m11)*180/Math.PI}}"
            )

        early = ghost()
        page.screenshot(path=str(REPORT / f"motion-drag-{mode}.png"))
        page.wait_for_timeout(220)
        late = ghost()

        def distance(g):
            return math.hypot(g["x"] - target[0] - 14, g["y"] - target[1] - 14)

        page.keyboard.press("Escape")
        page.mouse.up()
        expect(page.locator(".drag-ghost")).to_have_count(0)
        assert ctx.request.get(BASE + "/api/dashboard").json()["layout"] == layout
        results[mode].update(
            flap_samples=samples,
            magnetic=magnet,
            spotlight=spotlight,
            composer_beam_animation=beam,
            drag_early=early,
            drag_late=late,
            drag_early_lag=round(distance(early), 3),
            drag_late_lag=round(distance(late), 3),
        )
        if mode == "no-preference":
            assert any(s["animation"] == "flap" and s["transform"] != "none" for s in samples)
            assert magnet["x"] and magnet["transform"] != "none"
            assert float(spotlight["opacity"]) > 0.9 and spotlight["x"]
            assert beam == "border-beam" and abs(early["rotation"]) > 0.1 and distance(early) > distance(late)
        else:
            assert all(s["animation"] == "none" for s in samples)
            assert (
                magnet["transform"] == "none"
                and beam == "none"
                and abs(early["rotation"]) < 0.01
                and distance(early) < 0.1
            )
        page.screenshot(path=str(REPORT / f"motion-workspace-{mode}.png"))
        page.wait_for_timeout(200)
        ctx.close()
        Path(video.path()).rename(REPORT / "videos" / f"workspace-{mode}.webm")
    browser.close()
(REPORT / "motion-observations.json").write_text(json.dumps(results, indent=2) + "\n")
p = REPORT / "matrix.json"
matrix = json.loads(p.read_text())
matrix["features"].append(
    {
        "id": "normal_and_reduced_motion_effects",
        "mode": "actual",
        "status": "pass",
        "note": "Actual rendered login scramble, financial canvas displacement near pointer, magnetic button transform, spotlight position/opacity, login/composer border beams, flap keyframes, tactile lag/rotation measured. Reduced-motion comparison disables animation/lag/rotation. Four short local videos plus screenshots; no layout mutation or model call.",
    }
)
p.write_text(json.dumps(matrix, indent=2) + "\n")
print("Actual normal/reduced motion visual gates passed; videos/screenshots and measured observations saved.")
