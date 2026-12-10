"""Focused, browser-only chart-card fixtures; never sends an API request upstream.

Run against the already rebuilt local app (does not manage services):
  uv run --no-project --with playwright python apps/web/tests/independent_chart_cards.py

All API reads and writes are intercepted. Layout persistence is an in-memory
fixture, and advisor submissions are captured then rejected before any real run.
Backend resolution/ownership is covered by the separate Python unit tests.
"""

import copy
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/independent-chart-cards"
BASE_URL = os.environ.get("RISKDESK_BASE_URL", "http://localhost:8080")
NOW = "2026-12-07T16:00:00Z"
DATES = [f"2026-{month:02d}-01" for month in range(1, 13)]
SYMBOLS = ["AAPL", "BTC-USD", "CAT", "ETH-USD", "GOOGL", "JPM", "MSFT", "V"]
USER = {
    "id": "isolated-chart-browser-fixture",
    "name": "Chart QA",
    "email": "chart-qa@example.test",
    "is_demo": False,
    "csrf_token": "browser-fixture-only",
}
PROFILE = {
    "version": 1,
    "answers": {"review_cadence": "quarterly"},
    "summary": {},
    "complete": True,
    "updated_at": NOW,
}


def artifact(widget, title, kind, state="actual"):
    return {
        "id": f"chart-fixture-{state}-{widget}",
        "widget_id": widget,
        "title": title,
        "kind": kind,
        "analysis_kind": "backtest" if widget == "performance" else widget,
        "portfolio_state": state,
        "snapshot_id": f"chart-fixture-{state}-snapshot",
        "run_id": "chart-fixture-run",
        "revision": 7,
        "profile_version": 1,
        "portfolio_version": 3,
        "unit": "USD" if kind == "line" else "Weight",
        "currency": "USD",
        "data_as_of": NOW,
        "source": "Browser fixture",
        "status": "ready",
        "method": {"name": "Isolated browser fixture", "version": "1", "assumptions": []},
        "data": {},
    }


def chart_set(state="actual"):
    backtest = artifact("performance", "Backtest", "line", state)
    backtest["status"] = "partial"
    backtest["data"] = {
        "dates": DATES,
        "series": [
            {
                "id": "portfolio",
                "label": "Portfolio",
                "values": [100, 104, 101, None, 107, 111, 108, 112, 119, 116, None, 122],
            }
        ],
        "performance": {
            "annualized_return": 0.12,
            "annualized_volatility": 0.15,
            "sharpe_ratio": 0.7,
            "max_drawdown": -0.029,
            "beta": 0.9,
            "sortino_ratio": 0.8,
        },
    }
    drawdown = copy.deepcopy(backtest)
    drawdown.update(
        id=f"{backtest['id']}:drawdown:v1",
        widget_id="drawdown",
        analysis_kind="drawdown",
        title="Drawdown",
        unit="Percent",
        source_artifact_id=backtest["id"],
    )
    drawdown["data"] = {
        "dates": DATES,
        "series": [
            {
                "id": "portfolio",
                "label": "Portfolio",
                "values": [0, 0, 101 / 104 - 1, None, 0, 0, 108 / 111 - 1, 0, 0, 116 / 119 - 1, None, 0],
                "color": "#d6af77",
            }
        ],
    }
    risk = artifact("risk", "Risk contribution", "risk", state)
    risk["data"] = {
        "rows": [
            {"symbol": symbol, "actual": weight}
            for symbol, weight in zip(
                SYMBOLS, [0.191, 0.0736, 0.1007, 0.1086, 0.1671, 0.1161, 0.1891, 0.0538], strict=True
            )
        ],
        "correlation": {
            "symbols": SYMBOLS,
            "values": [[1 if i == j else round(0.1 + (i + j) / 30, 2) for j in range(8)] for i in range(8)],
            "observations": 750,
        },
    }
    correlation = copy.deepcopy(risk)
    correlation.update(
        id=f"{risk['id']}:correlation:v1",
        widget_id="correlation",
        analysis_kind="correlation",
        kind="correlation",
        title="Correlation matrix",
        unit="Correlation (-1 to 1)",
        source_artifact_id=risk["id"],
    )
    correlation["data"] = {"correlation": copy.deepcopy(risk["data"]["correlation"])}
    return [backtest, drawdown, risk, correlation]


def dashboard():
    return {
        "user": USER,
        "profile_version": 1,
        "holdings_version": 1,
        "portfolio_version": 3,
        "currency": "USD",
        "cash": 10000,
        "valuation_as_of": NOW,
        "holdings": [
            {
                "symbol": "AAPL",
                "name": "Apple",
                "asset_class": "stock",
                "sector": "Information Technology",
                "quantity": 10,
                "price": 200,
                "value": 2000,
                "weight": 1 / 6,
                "change_pct": None,
                "source": "Browser fixture",
                "data_as_of": NOW,
            }
        ],
        "metrics": [
            {
                "id": "value",
                "label": "Portfolio value",
                "value": 12000,
                "format": "currency",
                "status": "ready",
            },
            {"id": "cash", "label": "Cash", "value": 10000, "format": "currency", "status": "ready"},
        ],
        "target": None,
        "proposal": None,
        "artifacts": chart_set(),
        "layout": {"widget_order": ["performance", "drawdown", "risk", "correlation", "holdings"]},
        "messages": [],
        "active_run_id": None,
        "connections": [],
        "notices": [],
        "capabilities": {"dictation": False, "uploads": True, "okx": True},
        "coverage": {"status": "ready", "notes": []},
    }


class Fixtures:
    def __init__(self):
        self.state = dashboard()
        self.requests = []
        self.runs = []
        self.layout_writes = []
        self.unexpected = []
        self.hold_dashboard = False
        self.pending = []

    def route(self, route):
        request = route.request
        path = urlparse(request.url).path.removeprefix("/api")
        self.requests.append({"method": request.method, "path": path})
        if path == "/me" and request.method == "GET":
            result = USER
        elif path == "/profile" and request.method == "GET":
            result = PROFILE
        elif path == "/questionnaire" and request.method == "GET":
            result = {"sections": []}
        elif path == "/dashboard" and request.method == "GET":
            if self.hold_dashboard:
                self.pending.append(route)
                return
            result = self.state
        elif path == "/layout" and request.method == "PUT":
            assert request.headers.get("x-csrf-token") == USER["csrf_token"]
            self.state["layout"] = request.post_data_json
            self.layout_writes.append(copy.deepcopy(self.state["layout"]))
            result = self.state["layout"]
        elif path == "/runs" and request.method == "POST":
            assert request.headers.get("x-csrf-token") == USER["csrf_token"]
            self.runs.append(request.post_data_json)
            route.fulfill(status=409, json={"detail": "Fixture request captured; no model call."})
            return
        else:
            self.unexpected.append({"method": request.method, "path": path})
            route.fulfill(status=404, json={"detail": "Blocked by isolated chart fixtures."})
            return
        route.fulfill(json=result)


def card(page, widget):
    return page.locator(f'[data-widget-id="{widget}"]')


def order(page):
    return page.locator(".widget-grid > [data-widget-id]").evaluate_all(
        "elements => elements.map(el => el.dataset.widgetId)"
    )


def point(locator):
    box = locator.bounding_box()
    assert box
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def reload_ready(page):
    page.reload(wait_until="networkidle")
    expect(card(page, "performance")).to_be_visible()


def ask_right_click(page, widget):
    heading = card(page, widget).locator("h2")
    heading.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()


def assert_snapshot(page, widget, snapshot_id):
    card(page, widget).locator("h2").click(button="right")
    page.get_by_role("menuitem", name="Method", exact=True).click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text(snapshot_id, exact=True)).to_be_visible()
    dialog.get_by_role("button", name="Close dialog", exact=True).click()


def ask_drag(page, widget, reduced=False):
    handle = card(page, widget).locator(".drag-handle")
    handle.scroll_into_view_if_needed()
    x, y = point(handle)
    advisor = page.get_by_role("complementary", name="Portfolio advisor")
    expect(advisor).to_be_visible()
    box = advisor.bounding_box()
    assert box
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 140, steps=18)
    expect(page.locator(".drag-ghost")).to_be_visible()
    if reduced:
        assert "rotate(0deg)" in page.locator(".drag-ghost").get_attribute("style")
    page.mouse.up()
    expect(page.locator(".drag-ghost")).to_have_count(0)


def capture_submission(page, fixture, widget):
    artifact_value = next(a for a in fixture.state["artifacts"] if a["widget_id"] == widget)
    expect(page.locator(".composer-references .context-chip")).to_have_count(1)
    expect(page.locator(".composer-references")).to_contain_text(artifact_value["title"])
    page.get_by_role("textbox", name="Message the advisor").fill(f"Explain this {widget} chart.")
    before = len(fixture.runs)
    page.get_by_role("button", name="Send message", exact=True).click()
    expect(page.get_by_text("Fixture request captured; no model call.", exact=True)).to_be_visible()
    assert len(fixture.runs) == before + 1
    assert fixture.runs[-1]["context_refs"] == [
        {
            "kind": "artifact",
            "id": artifact_value["id"],
            "snapshot_id": artifact_value["snapshot_id"],
            "revision": artifact_value["revision"],
        }
    ]
    assert fixture.runs[-1]["attachment_ids"] == []


def screenshot(page, name, *, full_page=False):
    page.screenshot(path=str(REPORT / name), full_page=full_page)


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    observations, page_errors = [], []
    fixture = Fixtures()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, reduced_motion="reduce", service_workers="block"
        )
        context.add_init_script("""
            window.__chartStreams = [];
            class ChartFixtureEventSource {
              constructor(url) {
                this.url = url; this.listeners = {};
                window.__chartStreams.push(this);
                setTimeout(() => this.onopen?.(), 0);
              }
              addEventListener(type, listener) { this.listeners[type] = listener; }
              close() {}
              emit(payload, id) {
                this.listeners.artifact_ready?.({lastEventId:String(id), data:JSON.stringify({artifact:payload})});
              }
            }
            window.EventSource = ChartFixtureEventSource;
        """)
        context.route("**/api/**", fixture.route)
        page = context.new_page()
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        try:
            fixture.hold_dashboard = True
            page.goto(BASE_URL)
            expect(page.get_by_label("Loading workspace")).to_be_visible()
            screenshot(page, "desktop-loading.png")
            fixture.hold_dashboard = False
            for route in fixture.pending:
                route.fulfill(json=fixture.state)
            fixture.pending.clear()
            page.wait_for_load_state("networkidle")
            expected = ["performance", "drawdown", "risk", "correlation", "holdings"]
            assert order(page) == expected
            for widget in expected[:-1]:
                expect(card(page, widget)).to_have_count(1)
                expect(card(page, widget).locator("[data-widget-id]")).to_have_count(0)
                expect(card(page, widget).locator(".drag-handle")).to_have_count(1)
            expect(
                card(page, "performance").get_by_role("heading", name="Drawdown", exact=True)
            ).to_have_count(0)
            expect(
                card(page, "risk").get_by_role("heading", name="Correlation matrix", exact=True)
            ).to_have_count(0)
            expect(card(page, "performance").get_by_role("button", name="Add benchmark")).to_have_count(1)
            expect(card(page, "drawdown").get_by_role("button", name="Add benchmark")).to_have_count(0)
            path = card(page, "drawdown").locator("svg path[stroke]").first.get_attribute("d")
            assert path and path.count("M") >= 3 and "NaN" not in path
            screenshot(page, "desktop-independent-cards.png", full_page=True)
            for widget in ["drawdown", "risk", "correlation"]:
                card(page, widget).screenshot(path=str(REPORT / f"desktop-{widget}-card.png"))
            observations.append(
                "Four separate sibling chart widgets, each with one drag handle; parent charts contain no appended child chart. Drawdown has three path segments for two null gaps."
            )

            for widget in ["drawdown", "correlation"]:
                ask_right_click(page, widget)
                capture_submission(page, fixture, widget)
                screenshot(page, f"desktop-{widget}-context.png")
                reload_ready(page)
                ask_drag(page, widget, reduced=True)
                capture_submission(page, fixture, widget)
                reload_ready(page)
            observations.append(
                "Right-click Ask AI and real pointer drag to advisor each submit only the chosen derived artifact ID, exact snapshot and revision. All four POST /runs requests were fulfilled locally with 409 before any real run."
            )

            # Real pointer sort across scrollable cards; persistence is fixture-only.
            handle = card(page, "correlation").locator(".drag-handle")
            handle.scroll_into_view_if_needed()
            page.mouse.move(*point(handle))
            page.mouse.down()
            page.mouse.move(*point(handle), steps=2)
            target = card(page, "risk").locator(".widget-header")
            target.scroll_into_view_if_needed()
            page.mouse.move(*point(target), steps=18)
            with page.expect_response("**/api/layout"):
                page.mouse.up()
            expect(page.locator(".widget-grid > [data-widget-id]").nth(2)).to_have_attribute(
                "data-widget-id", "correlation"
            )
            assert fixture.layout_writes[-1]["widget_order"] == [
                "performance",
                "drawdown",
                "correlation",
                "risk",
                "holdings",
            ]
            reload_ready(page)
            assert order(page) == fixture.state["layout"]["widget_order"]

            # Keyboard-only action menu moves the child without moving its parent.
            handle = card(page, "drawdown").locator(".drag-handle")
            handle.focus()
            page.keyboard.press("Enter")
            move_up = page.get_by_role("menuitem", name="Move up", exact=True)
            move_up.focus()
            with page.expect_response("**/api/layout"):
                page.keyboard.press("Enter")
            expect(page.locator(".widget-grid > [data-widget-id]").first).to_have_attribute(
                "data-widget-id", "drawdown"
            )
            reload_ready(page)
            assert order(page) == ["drawdown", "performance", "correlation", "risk", "holdings"]
            observations.append(
                "Pointer sorting moves Correlation independently of Risk; keyboard actions move Drawdown independently of Backtest. Both order changes survive reload using intercepted GET dashboard / PUT layout state. No database writes occurred."
            )

            # Artifact-only SSE fixture: no model replies or agent/tool progress.
            fixture.state = dashboard()
            fixture.state["artifacts"] += chart_set("target") + chart_set("proposal")
            fixture.state["active_run_id"] = "chart-fixture-stream-only"
            reload_ready(page)
            page.wait_for_function("window.__chartStreams.length === 1")
            new_charts = chart_set()
            for value in new_charts:
                value["id"] = value["id"].replace("chart-fixture", "chart-replacement")
                value["snapshot_id"] = value["snapshot_id"].replace("chart-fixture", "chart-replacement")
                value["revision"] = 8
                if "source_artifact_id" in value:
                    value["source_artifact_id"] = value["source_artifact_id"].replace(
                        "chart-fixture", "chart-replacement"
                    )
            for event_id, (parent_widget, child_widget) in enumerate(
                [("risk", "correlation"), ("performance", "drawdown")], start=1
            ):
                parent = next(a for a in new_charts if a["widget_id"] == parent_widget)
                if parent_widget == "risk":
                    parent["data"].pop("correlation")
                page.evaluate(
                    "([artifact,id]) => window.__chartStreams.at(-1).emit(artifact,id)", [parent, event_id]
                )
                expect(card(page, child_widget)).to_have_count(0)
                expect(card(page, parent_widget)).to_have_count(1)
                for view in ["Target", "Proposal"]:
                    page.get_by_role("button", name=view, exact=True).click()
                    expect(card(page, child_widget)).to_have_count(1)
                    assert_snapshot(page, child_widget, f"chart-fixture-{view.lower()}-snapshot")
                page.get_by_role("button", name="Actual holdings", exact=True).click()
                expect(card(page, child_widget)).to_have_count(0)
            for event_id, child_widget in enumerate(["drawdown", "correlation"], start=3):
                child = next(a for a in new_charts if a["widget_id"] == child_widget)
                page.evaluate(
                    "([artifact,id]) => window.__chartStreams.at(-1).emit(artifact,id)", [child, event_id]
                )
                expect(card(page, child_widget)).to_have_count(1)
                assert_snapshot(page, child_widget, child["snapshot_id"])
            observations.append(
                "Four browser-only artifact_ready events verify SSE replacement: fresh actual Risk/Backtest removes its stale actual child, retains target/proposal children with their original snapshots, and later child events restore the actual cards with replacement snapshots. No EventSource request, model reply, or agent progress was sent to a server."
            )

            # Saved artifacts without a correlation matrix expose no invented card.
            fixture.state = dashboard()
            fixture.state["artifacts"] = [
                a for a in fixture.state["artifacts"] if a["widget_id"] != "correlation"
            ]
            next(a for a in fixture.state["artifacts"] if a["widget_id"] == "risk")["data"].pop("correlation")
            reload_ready(page)
            expect(card(page, "correlation")).to_have_count(0)
            expect(card(page, "risk")).to_have_count(1)
            screenshot(page, "desktop-legacy-missing-matrix.png", full_page=True)
            observations.append(
                "Legacy fixture without a saved matrix renders Risk normally and omits Correlation, even with its old layout entry present; no additional API request was made."
            )

            fixture.state = dashboard()
            page.set_viewport_size({"width": 390, "height": 844})
            reload_ready(page)
            assert order(page) == expected
            card(page, "correlation").scroll_into_view_if_needed()
            matrix = page.get_by_role("region", name="Asset correlations")
            expect(matrix).to_be_visible()
            dimensions = matrix.evaluate("el => ({client:el.clientWidth, scroll:el.scrollWidth})")
            assert dimensions["scroll"] > dimensions["client"]
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            matrix.focus()
            expect(matrix).to_be_focused()
            page.keyboard.press("ArrowRight")
            page.wait_for_function("document.querySelector('.correlation-scroll').scrollLeft > 0")
            screenshot(page, "mobile-correlation.png")
            screenshot(page, "mobile-independent-cards.png", full_page=True)
            ask_right_click(page, "drawdown")
            expect(page.get_by_role("complementary", name="Portfolio advisor")).to_be_visible()
            expect(page.locator(".composer-references")).to_contain_text("Drawdown")
            screenshot(page, "mobile-advisor-context.png")
            observations.append(
                "At 390x844 the matrix scrolls horizontally inside its keyboard-focusable region without document overflow. Right-click Ask AI opens the mobile advisor with Drawdown attached. Reduced motion leaves drag-ghost rotation at zero."
            )

            assert not fixture.unexpected, fixture.unexpected
            assert not page_errors, page_errors
            report = {
                "contract": "Independent analytical chart cards; browser-only fixture responses served to the real built frontend. No authenticated API read, real API mutation, market request, paid model call, or service restart.",
                "targetViewports": ["1440x900", "390x844"],
                "accessibility": {
                    "status": "pass",
                    "evidence": "Named drag handles and action menu support keyboard sorting; correlation region accepts keyboard focus and horizontal scrolling; reduced-motion drag rotation is zero. This is a focused check, not a full accessibility audit.",
                },
                "responsive": {
                    "status": "pass",
                    "evidence": "All four cards render separately at desktop and mobile widths; 390px matrix scroll remains contained, page has no horizontal overflow; mobile advisor receives context.",
                },
                "contentStates": {
                    "loading": {
                        "status": "pass",
                        "evidence": "Intercepted dashboard request was held until workspace loading skeleton was captured.",
                    },
                    "empty": {
                        "status": "pass",
                        "evidence": "Legacy missing-matrix fixture omits Correlation without fabricating an empty child artifact or requesting data.",
                    },
                    "error": {
                        "status": "pass",
                        "evidence": "Advisor POST /runs was locally rejected with explicit fixture 409 and visible composer error, preventing paid execution.",
                    },
                    "partial": {
                        "status": "pass",
                        "evidence": "Drawdown fixture has two null values; rendered SVG keeps three disconnected segments without NaN.",
                    },
                    "success": {
                        "status": "pass",
                        "evidence": "Four independent cards, exact context refs from both gestures, independent pointer/keyboard sorting and fixture reload persistence passed.",
                    },
                    "permission": {
                        "status": "not-applicable",
                        "reason": "Fixture browser owns no server account and tests no authorization. Owned-parent, stale/forged reference checks belong to scoped backend unit tests.",
                    },
                },
                "renderedEvidence": [
                    {
                        "viewport": "1440x900",
                        "artifact": "desktop-independent-cards.png",
                        "observation": "Workspace entry with Backtest. This application scrolls the workspace internally; the other cards have separate captures.",
                    },
                    {
                        "viewport": "1440x900",
                        "artifact": "desktop-drawdown-card.png",
                        "observation": "Standalone Drawdown card with independent header, drag handle, percentage axis and disconnected segments for null observations.",
                    },
                    {
                        "viewport": "1440x900",
                        "artifact": "desktop-risk-card.png",
                        "observation": "Risk contribution card ends after the bar chart; the correlation table is not appended.",
                    },
                    {
                        "viewport": "1440x900",
                        "artifact": "desktop-correlation-card.png",
                        "observation": "Standalone Correlation matrix card with its own title, provenance, drag handle and complete matrix.",
                    },
                    {
                        "viewport": "390x844",
                        "artifact": "mobile-correlation.png",
                        "observation": "Narrow correlation card with contained horizontal table and separate title/drag handle.",
                    },
                    {
                        "viewport": "390x844",
                        "artifact": "mobile-advisor-context.png",
                        "observation": "Mobile advisor with only Drawdown attached.",
                    },
                ],
                "observations": observations,
                "capturedRunPayloads": fixture.runs,
                "fixtureLayoutWrites": fixture.layout_writes,
                "apiRequests": fixture.requests,
                "unexpectedApiRequests": fixture.unexpected,
                "browserPageErrors": page_errors,
            }
            (REPORT / "evidence.json").write_text(json.dumps(report, indent=2) + "\n")
            (REPORT / "README.md").write_text(
                "# Independent chart cards — focused browser verification\n\nBrowser-only API fixtures against the locally served production frontend. Layout changes were held in test memory; `/api/runs` submissions were intercepted and rejected before any real model request. This does not claim live authentication, database persistence, backend authorization, market/provider or model verification.\n\n"
                + "\n\n".join(observations)
                + "\n\nSee `evidence.json` for captured references, fixture layout writes, requests and screenshot links.\n"
            )
            print(
                json.dumps(
                    {
                        "status": "pass",
                        "run_payloads": len(fixture.runs),
                        "fixture_layout_writes": len(fixture.layout_writes),
                        "report": str(REPORT),
                    }
                )
            )
        except Exception:
            screenshot(page, "failure.png", full_page=True)
            (REPORT / "failure.json").write_text(
                json.dumps(
                    {
                        "requests": fixture.requests,
                        "unexpected": fixture.unexpected,
                        "page_errors": page_errors,
                        "order": order(page),
                    },
                    indent=2,
                )
                + "\n"
            )
            raise
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
