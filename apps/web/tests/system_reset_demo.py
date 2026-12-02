"""Actual demo reset and cross-account isolation, authorized after QA moved off demo."""

import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"
env = {}
for line in (ROOT / ".env.local").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    qa = b.new_context(storage_state=str(ROOT / ".local/qa/frontend-session.json"))
    before_qa = qa.request.get(BASE + "/api/dashboard").json()
    c = b.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = c.new_page()
    page.goto(BASE)
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.wait_for_load_state("networkidle")
    page.locator('input[name="username"]').fill(env["DEMO_EMAIL"])
    page.locator('input[name="password"]').fill(env["DEMO_PASSWORD"])
    page.locator('input[type="submit"],button[type="submit"]').first.click()
    page.wait_for_url(BASE + "/")
    page.wait_for_load_state("networkidle")
    before = page.request.get(BASE + "/api/dashboard").json()
    (ROOT / ".local/qa/demo-before-reset.json").write_text(json.dumps(before))
    page.get_by_role("button", name="Reset demo", exact=True).click()
    expect(page.get_by_role("dialog", name="Reset demo workspace?")).to_be_visible()
    page.keyboard.press("Escape")
    assert page.request.get(BASE + "/api/dashboard").json()["holdings_version"] == before["holdings_version"]
    page.get_by_role("button", name="Reset demo", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Reset demo", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.wait_for_load_state("networkidle")
    after = page.request.get(BASE + "/api/dashboard").json()
    assert (
        after["holdings_version"] > before["holdings_version"]
        and len(after["holdings"]) == 7
        and after["target"]["id"].startswith("demo-target-")
        and after["target"]["profile_version"] == after["profile_version"]
        and after["proposal"] is None
        and after["active_run_id"] is None
    )
    assert all(a["widget_id"] == "allocation" for a in after["artifacts"])
    page.screenshot(path=str(REPORT / "actual-reset-demo.png"))
    after_qa = qa.request.get(BASE + "/api/dashboard").json()
    for key in ["holdings_version", "profile_version", "cash"]:
        assert before_qa[key] == after_qa[key]
    assert [(h["symbol"], h["quantity"]) for h in before_qa["holdings"]] == [
        (h["symbol"], h["quantity"]) for h in after_qa["holdings"]
    ]
    c.storage_state(path=str(ROOT / ".local/qa/demo-session.json"))
    (ROOT / ".local/qa/demo-session.json").chmod(0o600)
    matrix = json.loads((REPORT / "matrix.json").read_text())
    item = next(x for x in matrix["features"] if x["id"] == "reset_demo_isolation")
    note = "Actual Reset demo cancel leaves state unchanged; confirmation reseeds only demo including its seeded target, clears proposal/runs/historical artifacts, advances holdings version, and preserves isolated QA profile/holdings/cash. Non-demo reset403 verified separately."
    item.update(status="pass", note=note)
    item.setdefault("attempts", []).append({"status": "pass", "note": note})
    (REPORT / "matrix.json").write_text(json.dumps(matrix, indent=2) + "\n")
    b.close()
print("Actual demo reset/cancel and QA isolation passed. Main demo requires cache-backed graph warmup.")
