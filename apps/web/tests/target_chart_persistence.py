"""Target charts survive actual-holdings edits in isolated browser fixtures.

Run against an already running app:
  uv run --no-project --with playwright python apps/web/tests/target_chart_persistence.py

All API calls are intercepted. Holding changes, quotes and layout writes exist
only in memory. Advisor submissions are captured and rejected locally to check
artifact references; no real account, MCP or model calls occur.
"""

import copy
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from independent_chart_cards import (
    Fixtures,
    USER,
    ask_drag,
    ask_right_click,
    assert_snapshot,
    capture_submission,
    card,
    chart_set,
    order,
    point,
)
from holdings_valuation import priced_state, save_holdings
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/target-chart-persistence"
BASE_URL = os.environ.get("RISKDESK_BASE_URL", "http://localhost:8080")
WIDGETS = ["performance", "drawdown", "risk", "correlation"]


class TargetFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.state["target"] = {
            "id": "accepted-target-fixture",
            "state": "target",
            "version": 3,
            "profile_version": 1,
            "holdings_version": 1,
            "source_run_id": "chart-fixture-run",
            "weights": {
                "AAPL": 0.2, "BTC-USD": 0.05, "CAT": 0.1, "ETH-USD": 0.05,
                "GOOGL": 0.15, "JPM": 0.15, "MSFT": 0.2, "V": 0.1,
            },
            "rationale": "Isolated browser fixture",
        }
        self.state["artifacts"] += chart_set("target")
        self.holding_writes = []
        self.quote_requests = []
        self.pending_quotes = []

    def route(self, route):
        request = route.request
        path = urlparse(request.url).path.removeprefix("/api")
        if path == "/holdings" and request.method == "PUT":
            assert request.headers.get("x-csrf-token") == USER["csrf_token"]
            self.requests.append({"method": request.method, "path": path})
            body = request.post_data_json
            self.holding_writes.append(body)
            self.state["holdings_version"] += 1
            self.state["cash"] = body["cash"]
            self.state["holdings"][0].update(
                quantity=body["positions"][0]["quantity"],
                price=None, value=None, weight=None, data_as_of=None,
            )
            self.state["coverage"] = {"status": "partial", "notes": []}
            self.state["metrics"][0].update(value=None, status="partial")
            self.state["metrics"][1]["value"] = body["cash"]
            # Models the fixed response contract, not an assertion about the DB.
            self.state["artifacts"] = [
                a for a in self.state["artifacts"] if a["portfolio_state"] == "target"
            ]
            route.fulfill(json={"holdings_version": self.state["holdings_version"]})
        elif path == "/holdings/refresh" and request.method == "POST":
            assert request.headers.get("x-csrf-token") == USER["csrf_token"]
            self.requests.append({"method": request.method, "path": path})
            self.quote_requests.append(request.post_data_json)
            self.pending_quotes.append(route)
        else:
            super().route(route)

    def release_quote(self):
        assert len(self.pending_quotes) == 1
        self.state = priced_state(self.state, price=250)
        self.pending_quotes.pop().fulfill(json=self.state)


def assert_target(page):
    expect(page.locator(".target-weights")).to_contain_text("AAPL20%")
    expect(page.locator(".target-weights")).to_contain_text("MSFT20%")
    expect(page.get_by_text("Analysis pending", exact=True)).to_have_count(0)
    for widget in WIDGETS:
        expect(card(page, widget)).to_have_count(1)
        assert_snapshot(page, widget, "chart-fixture-target-snapshot")
        expect(card(page, widget).locator(".drag-handle")).to_have_count(1)


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    fixture = TargetFixtures()
    original_target = copy.deepcopy(fixture.state["target"])
    original_charts = copy.deepcopy(chart_set("target"))
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            reduced_motion="reduce", service_workers="block",
        )
        context.route("**/api/**", fixture.route)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(BASE_URL, wait_until="networkidle")
            page.get_by_role("button", name="Target", exact=True).click()
            assert_target(page)
            save_holdings(page, quantity="25", cash="1500")
            expect(page.get_by_label("Updating AAPL price", exact=True)).to_have_count(1)
            assert_target(page)
            assert fixture.state["target"] == original_target
            assert fixture.state["artifacts"] == original_charts
            fixture.release_quote()
            page.wait_for_load_state("networkidle")
            expect(card(page, "holdings").locator("tbody td").nth(3)).to_have_text("$6,250.00")
            assert_target(page)
            assert fixture.state["target"] == original_target
            assert fixture.state["artifacts"] == original_charts
            assert fixture.quote_requests == [{"expected_holdings_version": 2, "refresh": False}]
            page.get_by_role("button", name="Actual holdings", exact=True).click()
            expect(card(page, "performance")).to_have_count(0)
            expect(page.get_by_text("Analysis pending", exact=True)).to_have_count(1)
            page.get_by_role("button", name="Target", exact=True).click()
            assert_target(page)
            page.locator(".target-weights").scroll_into_view_if_needed()
            page.screenshot(path=str(REPORT / "desktop-target-after-save.png"))
            card(page, "correlation").screenshot(path=str(REPORT / "target-correlation.png"))

            for widget in ("drawdown", "correlation"):
                ask_right_click(page, widget)
                capture_submission(page, fixture, widget)
                page.reload(wait_until="networkidle")
                page.get_by_role("button", name="Target", exact=True).click()
                assert_target(page)
                ask_drag(page, widget, reduced=True)
                capture_submission(page, fixture, widget)
                page.reload(wait_until="networkidle")
                page.get_by_role("button", name="Target", exact=True).click()

            handle = card(page, "correlation").locator(".drag-handle")
            handle.scroll_into_view_if_needed()
            page.mouse.move(*point(handle))
            page.mouse.down()
            page.mouse.move(*point(handle), steps=2)
            destination = card(page, "risk").locator(".widget-header")
            destination.scroll_into_view_if_needed()
            page.mouse.move(*point(destination), steps=18)
            with page.expect_response("**/api/layout"):
                page.mouse.up()
            assert order(page) == ["performance", "drawdown", "correlation", "risk", "holdings"]
            page.reload(wait_until="networkidle")
            page.get_by_role("button", name="Target", exact=True).click()
            assert_target(page)
            assert order(page) == fixture.state["layout"]["widget_order"]
            assert fixture.state["target"] == original_target
            assert fixture.state["artifacts"] == original_charts
            assert fixture.holding_writes == [
                {"positions": [{"symbol": "AAPL", "quantity": 25}], "cash": 1500}
            ]
            assert len(fixture.runs) == 4 and not fixture.unexpected and not errors
        finally:
            context.close()
            browser.close()

    evidence = {
        "status": "pass",
        "viewport": "1440x900",
        "scope": "All API calls intercepted; synthetic fixture data. No real account, MCP or model calls.",
        "checks": [
            "Target weights and four independent chart cards remain present while saved holdings await valuation.",
            "Target chart IDs, snapshots and numeric data remain unchanged after fixture valuation.",
            "Actual analysis is invalidated; switching back to Target preserves its charts.",
            "Drawdown and Correlation each support right-click Ask AI and pointer drag to the advisor, with exact target artifact references.",
            "Correlation sorts independently of Risk and layout survives reload in fixture state.",
            "No unexpected API requests or browser page errors.",
        ],
        "holding_writes": fixture.holding_writes,
        "quote_requests": fixture.quote_requests,
        "intercepted_advisor_submissions": fixture.runs,
        "layout_writes": fixture.layout_writes,
        "requests": fixture.requests,
        "screenshots": ["desktop-target-after-save.png", "target-correlation.png"],
        "limitations": [
            "This verifies frontend handling of the fixed server response contract; backend persistence/recovery is tested separately.",
            "Advisor submissions were locally rejected with 409 after reference capture; no model execution was performed.",
        ],
    }
    (REPORT / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    (REPORT / "README.md").write_text(
        "# Target chart persistence browser verification\n\n"
        "All API calls use isolated fixtures. Quotes, holdings and target charts are synthetic; no real account, MCP or model calls occur.\n\n"
        + "\n".join(f"- PASS: {check}" for check in evidence["checks"])
        + "\n\nThe browser checks the fixed response contract; backend recovery requires separate tests. See `evidence.json` and the captured screenshots.\n"
    )
    print(json.dumps({"status": "pass", "report": str(REPORT)}))


if __name__ == "__main__":
    main()
