"""Analysis-window browser contract checks using only intercepted API fixtures.

Run against an already rebuilt local app:
  uv run --no-project --with playwright python apps/web/tests/analysis_window.py

Every /api read/write is intercepted. Dates, prices and metrics below are
synthetic response fixtures, not numerical or market validation. The separate
backend tests verify genuine recalculation. No real account/model/MCP calls run.
"""

import copy
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse

from independent_chart_cards import (
    PROFILE, USER, artifact, ask_right_click, capture_submission, card, chart_set, dashboard,
)
from holdings_valuation import priced_state, save_holdings
from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/analysis-window"
BASE_URL = os.environ.get("RISKDESK_BASE_URL", "http://localhost:8080")
NAMES = {1: "1 year", 3: "3 years", 5: "5 years"}
RETURNS = {1: "7%", 3: "12%", 5: "17%"}
WEIGHTS = {"AAPL": .2, "BTC-USD": .05, "CAT": .1, "ETH-USD": .05,
           "GOOGL": .15, "JPM": .15, "MSFT": .2, "V": .1}


def charts(years, version, scope="actual"):
    start, end = date(2026 - years, 12, 7), date(2026, 12, 7)
    dates = [(start + timedelta(days=int((end - start).days * i / 11))).isoformat() for i in range(12)]
    window = {"years": years, "version": version, "start": start.isoformat(), "end": end.isoformat()}
    result = chart_set(scope)
    for item in result:
        old_id = item["id"]
        item["id"] = old_id.replace("chart-fixture", f"window-{years}-{version}")
        item["snapshot_id"] = f"window-{years}-{version}-snapshot"
        item["analysis_window"] = window
        item["analysis_weights"] = dict(WEIGHTS)
        if "source_artifact_id" in item:
            item["source_artifact_id"] = item["source_artifact_id"].replace("chart-fixture", f"window-{years}-{version}")
        if "dates" in item["data"]:
            item["data"]["dates"] = dates
        if item["widget_id"] == "performance":
            item["data"]["performance"]["annualized_return"] = {1: .07, 3: .12, 5: .17}[years]
            item["data"]["performance"]["max_drawdown"] = -.01 * years
            item["data"]["series"][0]["values"] = [100, 104, 102, None, 108, 103, 110, 111, 115, 113, 117, 120 + years]
        elif item["widget_id"] == "drawdown":
            item["data"]["series"][0]["values"] = [0, 0, -.02, None, 0, -.01 * years, 0, 0, 0, -.01, 0, 0]
        elif item["widget_id"] == "risk":
            item["data"]["rows"][0]["actual"] = .1 + years / 100
        matrix = item["data"].get("correlation")
        if matrix:
            matrix["observations"] = years * 252
            matrix["values"][0][1] = matrix["values"][1][0] = years / 10
    scenario = artifact("scenario", "Scenario range", "scenario", scope)
    scenario.update(id=f"window-{years}-{version}-{scope}-scenario", snapshot_id=f"window-{years}-{version}-snapshot",
                    analysis_window=window, analysis_weights=dict(WEIGHTS), unit="Index (100)")
    scenario["data"] = {"dates": dates + ["2026-12-08", "2026-12-09", "2026-12-10"], "historical_count": 12,
                        "series": [{"id": "history", "label": "Historical index", "values": [100 + i for i in range(12)] + [None] * 3},
                                   {"id": "p50", "label": "50th sample percentile", "values": [None] * 11 + [111, 112 + years, 113 + years, 114 + years]}]}
    result.append(scenario)
    return result


def state(years=3, version=0, *, empty=False):
    result = dashboard()
    result["analysis_window"] = {"years": years, "version": version}
    result["layout"]["widget_order"] = ["performance", "drawdown", "risk", "correlation", "scenario", "holdings"]
    result["target"] = {"id": "target-fixture", "state": "target", "version": 3, "profile_version": 1,
                        "holdings_version": 1, "source_run_id": "accepted-fixture-run", "weights": WEIGHTS, "rationale": "Fixture"}
    result["proposal"] = {**result["target"], "id": "proposal-fixture", "state": "proposal", "version": 4}
    result["artifacts"] = [item for scope in ("actual", "target", "proposal") for item in charts(years, version, scope)]
    if empty:
        result.update(holdings=[], artifacts=[], target=None, proposal=None)
        result["metrics"][0]["value"] = result["cash"]
    return result


def changed(source, years):
    result = copy.deepcopy(source)
    version = source.get("analysis_window", {"version": 0})["version"] + 1
    result["analysis_window"] = {"years": years, "version": version}
    scopes = (["actual"] if source["holdings"] else []) + (["target"] if source["target"] else []) + (["proposal"] if source["proposal"] else [])
    result["artifacts"] = [item for scope in scopes for item in charts(years, version, scope)]
    return result


class Fixtures:
    def __init__(self, initial=None):
        self.state = initial if initial is not None else state()
        self.requests, self.changes, self.pending, self.runs, self.writes, self.unexpected = [], [], [], [], [], []
        self.aborted = False

    def route(self, route):
        request = route.request
        path = urlparse(request.url).path.removeprefix("/api")
        self.requests.append({"method": request.method, "path": path})
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            assert request.headers.get("x-csrf-token") == USER["csrf_token"]
        if path == "/me" and request.method == "GET":
            result = USER
        elif path == "/profile" and request.method == "GET":
            result = PROFILE
        elif path == "/questionnaire" and request.method == "GET":
            result = {"sections": []}
        elif path == "/dashboard" and request.method == "GET":
            result = self.state
        elif path == "/analysis/window" and request.method == "POST":
            body = request.post_data_json
            self.changes.append(body)
            self.pending.append((route, copy.deepcopy(self.state), body))
            return
        elif path == "/holdings" and request.method == "PUT":
            body = request.post_data_json
            self.writes.append(body)
            self.state["holdings_version"] += 1
            self.state["holdings"][0].update(quantity=body["positions"][0]["quantity"], price=None, value=None, weight=None)
            self.state["cash"] = body["cash"]
            self.state["artifacts"] = [a for a in self.state["artifacts"] if a["portfolio_state"] == "target"]
            self.state["coverage"] = {"status": "partial", "notes": []}
            result = {"holdings_version": self.state["holdings_version"]}
        elif path == "/holdings/refresh" and request.method == "POST":
            self.state = priced_state(self.state)
            result = self.state
        elif path == "/runs" and request.method == "POST":
            self.runs.append(request.post_data_json)
            route.fulfill(status=409, json={"detail": "Fixture request captured; no model call."})
            return
        elif path == "/layout" and request.method == "PUT":
            self.state["layout"] = request.post_data_json
            result = self.state["layout"]
        else:
            self.unexpected.append({"method": request.method, "path": path})
            route.fulfill(status=404, json={"detail": "Blocked by isolated browser fixtures."})
            return
        route.fulfill(json=result)

    def release(self, *, status=200, commit=True):
        route, original, body = self.pending.pop(0)
        if status != 200:
            route.fulfill(status=status, json={"detail": "Analysis could not be updated. Try again."})
            return
        result = changed(original, body["years"])
        if commit:
            self.state = copy.deepcopy(result)
        try:
            route.fulfill(json=result)
        except Error as error:
            if commit:
                raise
            assert any(word in str(error).lower() for word in ("closed", "invalid", "abort"))
            self.aborted = True


def group(page):
    return page.get_by_role("group", name="Analysis window", exact=True)


def choice(page, years):
    return group(page).get_by_role("button", name=NAMES[years], exact=True)


def selected(page, years):
    for candidate in NAMES:
        expect(choice(page, candidate)).to_have_attribute("aria-pressed", "true" if candidate == years else "false")


def assert_charts(page, years):
    for widget in ("performance", "drawdown", "risk", "correlation", "scenario"):
        expect(card(page, widget)).to_have_count(1)
    expect(card(page, "performance").locator(".performance-summary dd").first).to_have_text(RETURNS[years])
    expect(card(page, "performance").locator(".source-label")).to_contain_text("Partial")
    expect(card(page, "performance").locator("svg[role='img']")).to_have_attribute("aria-label", re.compile(str(2026 - years)))
    expect(card(page, "correlation").locator("caption")).to_contain_text(f"{years * 252:,} return observations")
    expect(card(page, "correlation").locator("tbody tr").first.locator("td").nth(1)).to_have_text(f"{years / 10:.2f}")


def wait_pending(page, fixture):
    for _ in range(100):
        if fixture.pending:
            return
        page.wait_for_timeout(30)
    raise AssertionError("No intercepted window request arrived")


def new_page(browser, fixture, *, width=1440, height=900):
    context = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce", service_workers="block")
    context.add_init_script("""
      window.__windowStreams = [];
      class WindowFixtureEventSource {
        constructor(url) { this.url = url; this.listeners = {}; window.__windowStreams.push(this); setTimeout(() => this.onopen?.(), 0); }
        addEventListener(type, listener) { this.listeners[type] = listener; }
        close() {}
        emit(artifact, id) { this.listeners.artifact_ready?.({lastEventId:String(id), data:JSON.stringify({artifact})}); }
      }
      window.EventSource = WindowFixtureEventSource;
    """)
    context.route("**/api/**", fixture.route)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE_URL, wait_until="networkidle")
    expect(group(page)).to_be_visible()
    return context, page, errors


def capture(page, name):
    group(page).scroll_into_view_if_needed()
    page.screenshot(path=str(REPORT / name))


def record(scenarios, name, fixture, errors):
    assert not fixture.unexpected and not errors
    scenarios.append({"name": name, "status": "pass", "changes": fixture.changes,
                      "requests": fixture.requests, "intercepted_advisor_requests": fixture.runs})


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    scenarios, rendered = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            fixture = Fixtures()
            fixture.state.pop("analysis_window")
            for item in fixture.state["artifacts"]:
                item.pop("analysis_window")
            context, page, errors = new_page(browser, fixture)
            selected(page, 3)
            assert_charts(page, 3)
            original_business = copy.deepcopy({k: fixture.state[k] for k in ("holdings", "cash", "target", "proposal")})
            choice(page, 1).focus()
            expect(choice(page, 1)).to_be_focused()
            choice(page, 1).press("Enter")
            wait_pending(page, fixture)
            selected(page, 3)
            assert_charts(page, 3)
            for years in NAMES:
                expect(choice(page, years)).to_be_disabled()
            expect(page.get_by_role("status").filter(has_text="Recalculating 1Y analysis")).to_have_count(1)
            capture(page, "desktop-pending.png")
            assert fixture.changes[-1] == {"years": 1, "expected_version": 0, "expected_holdings_version": 1,
                                           "expected_profile_version": 1, "expected_portfolio_version": 3}
            fixture.release()
            selected(page, 1)
            assert_charts(page, 1)
            capture(page, "desktop-success.png")
            for name in ("Target", "Proposal"):
                page.get_by_role("button", name=name, exact=True).click()
                assert_charts(page, 1)
            page.get_by_role("button", name="Actual holdings", exact=True).click()
            ask_right_click(page, "correlation")
            expect(page.locator(".composer-references")).to_contain_text("1Y")
            capture_submission(page, fixture, "correlation")
            assert {k: fixture.state[k] for k in original_business} == original_business
            page.reload(wait_until="networkidle")
            selected(page, 1)
            assert_charts(page, 1)
            choice(page, 5).click()
            wait_pending(page, fixture)
            fixture.release()
            selected(page, 5)
            assert_charts(page, 5)
            assert len(fixture.runs) == 1  # Only explicit locally rejected Ask AI verification.
            record(scenarios, "legacy-default-atomic-recompute-all-scopes-persistence-context", fixture, errors)
            context.close()
            rendered += [{"viewport": "1440x900", "artifact": "desktop-pending.png", "observation": "Requested 1Y shows compact pending feedback while 3Y and its original metrics remain selected."},
                         {"viewport": "1440x900", "artifact": "desktop-success.png", "observation": "1Y becomes selected only after the fixture response; chart dates and numerical metrics update together. Partial chart data remains marked."}]

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            choice(page, 5).click()
            wait_pending(page, fixture)
            fixture.release(status=503)
            selected(page, 3)
            assert_charts(page, 3)
            expect(page.get_by_role("alert")).to_contain_text("Analysis could not be updated. Try again.")
            page.wait_for_timeout(750)
            assert len(fixture.changes) == 1
            capture(page, "desktop-error.png")
            page.get_by_role("button", name="Retry", exact=True).focus()
            page.keyboard.press("Enter")
            wait_pending(page, fixture)
            assert fixture.changes[-1]["years"] == 5
            fixture.release()
            selected(page, 5)
            assert_charts(page, 5)
            assert not fixture.runs
            record(scenarios, "failure-keeps-window-and-keyboard-retry", fixture, errors)
            context.close()
            rendered.append({"viewport": "1440x900", "artifact": "desktop-error.png", "observation": "A failed 5Y request preserves the selected3Y charts and presents a retry alert without automatic looping."})

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            choice(page, 1).click()
            wait_pending(page, fixture)
            fixture.state = changed(fixture.state, 5)
            fixture.release(status=409)
            selected(page, 5)
            assert_charts(page, 5)
            assert not fixture.runs
            record(scenarios, "conflict-reloads-newer-server-window", fixture, errors)
            context.close()

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            choice(page, 1).click()
            wait_pending(page, fixture)
            save_holdings(page, quantity="25", cash="1500")
            expect(card(page, "holdings").locator("tbody td").nth(1)).to_have_text("25")
            fixture.release(commit=False)
            page.wait_for_timeout(300)
            selected(page, 3)
            expect(card(page, "holdings").locator("tbody td").nth(1)).to_have_text("25")
            page.get_by_role("button", name="Target", exact=True).click()
            assert_charts(page, 3)
            assert not fixture.runs
            record(scenarios, "late-window-response-cannot-replace-edited-holdings", fixture, errors)
            context.close()

            fixture = Fixtures(state(1, 2))
            fixture.state["active_run_id"] = "browser-stream-only"
            context, page, errors = new_page(browser, fixture)
            page.wait_for_function("window.__windowStreams.length > 0")
            for event_id, stale in enumerate([charts(3, 0)[0], charts(1, 1)[0]], start=1):
                stale["title"] = "Obsolete analysis window"
                page.evaluate("([item,id]) => window.__windowStreams.at(-1).emit(item,id)", [stale, event_id])
            assert_charts(page, 1)
            expect(page.get_by_role("heading", name="Obsolete analysis window")).to_have_count(0)
            selected(page, 1)
            assert not fixture.runs
            record(scenarios, "late-sse-from-other-window-or-version-is-ignored", fixture, errors)
            context.close()

            fixture = Fixtures(state(empty=True))
            context, page, errors = new_page(browser, fixture)
            choice(page, 1).click()
            wait_pending(page, fixture)
            fixture.release()
            selected(page, 1)
            expect(card(page, "performance")).to_have_count(0)
            expect(card(page, "holdings").get_by_text("No holdings", exact=True)).to_be_visible()
            capture(page, "desktop-empty.png")
            assert not fixture.runs
            record(scenarios, "empty-portfolio-saves-preference-without-inventing-charts", fixture, errors)
            context.close()
            rendered.append({"viewport": "1440x900", "artifact": "desktop-empty.png", "observation": "Empty holdings retain their empty-state action while the1Y preference is saved without invented charts."})

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            choice(page, 1).click()
            wait_pending(page, fixture)
            fixture.release(status=401)
            expect(group(page)).to_have_count(0)
            expect(page.get_by_role("link", name="Sign in", exact=True)).to_be_visible()
            assert fixture.state["analysis_window"] == {"years": 3, "version": 0}
            assert not fixture.runs
            record(scenarios, "expired-session-returns-to-sign-in", fixture, errors)
            context.close()

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture, width=390, height=844)
            for years in NAMES:
                expect(choice(page, years)).to_be_visible()
                box = choice(page, years).bounding_box()
                assert box and box["width"] >= 40 and box["height"] >= 36
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            choice(page, 1).click()
            wait_pending(page, fixture)
            capture(page, "mobile-pending.png")
            fixture.release()
            selected(page, 1)
            assert_charts(page, 1)
            capture(page, "mobile-success.png")
            assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            assert not fixture.runs
            record(scenarios, "mobile-control-fit-and-reduced-motion", fixture, errors)
            context.close()
            rendered += [{"viewport": "390x844", "artifact": "mobile-pending.png", "observation": "All three window controls stay visible while the pending state retains3Y; toolbar wraps inside the viewport."},
                         {"viewport": "390x844", "artifact": "mobile-success.png", "observation": "Committed1Y and new chart metrics fit the narrow viewport with reduced motion enabled."}]
        finally:
            browser.close()

    evidence = {
        "contract": "docs/superpowers/specs/2026-12-07-analysis-window-design.md; isolated browser API fixtures only, not market or numerical validation.",
        "targetViewports": ["1440x900", "390x844"],
        "accessibility": {"status": "pass", "evidence": "Named analysis-window group, committed aria-pressed state, disabled pending controls, live calculation status, keyboard activation/retry and reduced-motion mode checked. Focused checks, not a full accessibility audit."},
        "responsive": {"status": "pass", "evidence": "All1Y/3Y/5Y controls remain visible at390px, hit targets checked, no document horizontal overflow; desktop/mobile screenshots captured for visual review."},
        "contentStates": {
            "loading": {"status": "pass", "evidence": "Held response retains committed3Y and unchanged original chart metrics; requested1Y announces recalculation and disables repeats."},
            "empty": {"status": "pass", "evidence": "Empty fixture saves1Y preference with no invented charts and retains Add holdings action."},
            "error": {"status": "pass", "evidence": "503 retains prior range and charts; keyboard Retry resends desired5Y once and succeeds."},
            "partial": {"status": "pass", "evidence": "Response fixtures retain partial charts/gaps and their Partial marker while new analysis dates and metrics update."},
            "success": {"status": "pass", "evidence": "All three portfolio scopes use new fixture dates and values; preference survives reload, Ask AI captures selected artifact snapshot, stale response/SSE rejected."},
            "permission": {"status": "pass", "evidence": "An intercepted401 returns the UI to Sign in without applying the requested window. CSRF headers are checked on every intercepted write; real authentication and ownership remain separate backend tests."},
        },
        "renderedEvidence": rendered,
        "scenarios": scenarios,
        "limitations": ["All API calls were intercepted; fixtures prove frontend response handling, not calculation correctness or real authentication.",
                        "Only the explicit Ask AI reference check posts/runs, and that request is rejected locally before any model call.",
                        "Screenshots require visual inspection; schema validation alone does not establish visual quality."],
    }
    (REPORT / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    (REPORT / "README.md").write_text("# Analysis window browser verification\n\nAll API traffic is intercepted. Dates, metrics, matrix values and account state are synthetic response fixtures. No real account, MCP or model calls occur.\n\n" + "\n".join(f"- PASS: {s['name']}" for s in scenarios) + "\n\nBackend tests verify actual recomputation separately. See `evidence.json` and screenshots for frontend evidence.\n")
    print(json.dumps({"status": "pass", "scenarios": len(scenarios), "report": str(REPORT)}))


if __name__ == "__main__":
    main()
