"""Browser-only holdings valuation checks with explicitly synthetic fixtures.

Run against an already rebuilt app (this script does not start services):
  uv run --no-project --with playwright python apps/web/tests/holdings_valuation.py

Every /api request is intercepted, including account writes and price refreshes.
The $200 quote is a test fixture, never a claim about the live market. No model,
MCP, upstream quote, or real account mutation is performed by this script.
"""

import copy
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from independent_chart_cards import NOW, PROFILE, USER, dashboard
from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/holdings-valuation"
BASE_URL = os.environ.get("RISKDESK_BASE_URL", "http://localhost:8080")


def unpriced_state(*, cash=1000, quantity=100):
    state = dashboard()
    state.update(cash=cash, valuation_as_of=None, artifacts=[], messages=[])
    state["layout"] = {"widget_order": ["holdings"]}
    state["coverage"] = {"status": "partial", "notes": ["AAPL has no price."]}
    state["holdings"][0].update(
        quantity=quantity, price=None, value=None, weight=None, source=None, data_as_of=None
    )
    state["metrics"][0].update(value=None, status="partial")
    state["metrics"][1]["value"] = cash
    return state


def priced_state(state, price=200):
    result = copy.deepcopy(state)
    total = result["cash"] + sum(h["quantity"] * price for h in result["holdings"])
    for holding in result["holdings"]:
        value = holding["quantity"] * price
        holding.update(
            price=price,
            value=value,
            weight=value / total if total else 0,
            source="Isolated browser fixture; not market data",
            data_as_of=NOW,
        )
    result["valuation_as_of"] = NOW
    result["coverage"] = {"status": "ready", "notes": []}
    result["metrics"][0].update(value=total, status="ready")
    return result


class Fixtures:
    """Hold refresh responses so loading and stale-response races are observable."""

    def __init__(self, state=None):
        self.state = state if state is not None else unpriced_state()
        self.requests = []
        self.refreshes = []
        self.writes = []
        self.unexpected = []
        self.runs = []
        self.pending = []
        self.old_response_aborted = False

    def route(self, route):
        request = route.request
        path = urlparse(request.url).path.removeprefix("/api")
        self.requests.append({"method": request.method, "path": path})
        if request.method in {"POST", "PUT", "DELETE"}:
            assert request.headers.get("x-csrf-token") == USER["csrf_token"]
        if path == "/me" and request.method == "GET":
            result = USER
        elif path == "/profile" and request.method == "GET":
            result = PROFILE
        elif path == "/questionnaire" and request.method == "GET":
            result = {"sections": []}
        elif path == "/dashboard" and request.method == "GET":
            result = self.state
        elif path == "/holdings/refresh" and request.method == "POST":
            body = request.post_data_json
            self.refreshes.append(body)
            self.pending.append((route, copy.deepcopy(self.state)))
            return
        elif path == "/holdings" and request.method == "PUT":
            body = request.post_data_json
            self.writes.append(body)
            next_state = unpriced_state(cash=body["cash"], quantity=body["positions"][0]["quantity"])
            next_state["holdings_version"] = self.state["holdings_version"] + 1
            next_state["holdings"][0]["symbol"] = body["positions"][0]["symbol"]
            self.state = next_state
            result = {"holdings_version": self.state["holdings_version"]}
        elif path == "/layout" and request.method == "PUT":
            self.state["layout"] = request.post_data_json
            result = self.state["layout"]
        else:
            if path.startswith("/runs"):
                self.runs.append({"method": request.method, "path": path})
            self.unexpected.append({"method": request.method, "path": path})
            route.fulfill(status=404, json={"detail": "Blocked by isolated browser fixture."})
            return
        route.fulfill(status=200, json=result)

    def release(self, index=0, *, price=200, status=200, commit=True):
        route, captured = self.pending.pop(index)
        if status != 200:
            route.fulfill(status=status, json={"detail": "Prices could not be updated. Try again."})
            return
        result = priced_state(captured, price)
        if commit and result["holdings_version"] == self.state["holdings_version"]:
            self.state = copy.deepcopy(result)
        try:
            route.fulfill(status=200, json=result)
        except Error as error:
            # AbortController may cancel the old route before a held response is released.
            if commit:
                raise
            self.old_response_aborted = True
            assert "closed" in str(error).lower() or "invalid" in str(error).lower() or "abort" in str(error).lower()


def holdings(page):
    return page.locator('[data-widget-id="holdings"]')


def row(page):
    return holdings(page).locator("tbody tr").first


def wait_for_pending(page, fixture, count):
    for _ in range(100):
        if len(fixture.pending) == count:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Expected {count} pending refreshes, got {len(fixture.pending)}")


def ready(page):
    expect(holdings(page)).to_be_visible()
    holdings(page).scroll_into_view_if_needed()


def assert_values(page, *, quantity="100", price="$200.00", value="$20,000.00", weight="95.24%"):
    cells = row(page).locator("td")
    expect(cells.nth(1)).to_have_text(quantity)
    expect(cells.nth(2)).to_have_text(price)
    expect(cells.nth(3)).to_have_text(value)
    expect(cells.nth(4)).to_have_text(weight)
    expect(holdings(page).locator(".table-coverage")).to_have_text("ready")


def save_holdings(page, *, quantity="200", cash="2500"):
    page.get_by_role("button", name="Edit holdings", exact=True).click()
    page.get_by_label("Quantity 1", exact=True).fill(quantity)
    page.get_by_label("Cash · USD", exact=True).fill(cash)
    page.get_by_role("button", name="Save holdings", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)


def new_page(browser, fixture, width=1440, height=900):
    context = browser.new_context(
        viewport={"width": width, "height": height},
        reduced_motion="reduce",
        service_workers="block",
    )
    context.route("**/api/**", fixture.route)
    page = context.new_page()
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.goto(BASE_URL, wait_until="domcontentloaded")
    ready(page)
    return context, page, page_errors


def capture(page, name):
    page.screenshot(path=str(REPORT / name))


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    scenarios = []
    rendered = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            wait_for_pending(page, fixture, 1)
            expect(page.get_by_label("Updating AAPL price", exact=True)).to_be_visible()
            expect(page.get_by_label("Updating AAPL value", exact=True)).to_be_visible()
            expect(page.get_by_role("button", name="Refresh prices", exact=True)).to_be_disabled()
            expect(holdings(page).get_by_role("status")).to_have_text("Updating prices…")
            capture(page, "desktop-loading.png")
            fixture.release()
            page.wait_for_load_state("networkidle")
            assert_values(page)
            expect(holdings(page).locator(".holdings-footer")).to_contain_text("$1,000.00")
            capture(page, "desktop-success.png")
            assert fixture.refreshes == [{"expected_holdings_version": 1, "refresh": False}]
            save_holdings(page)
            wait_for_pending(page, fixture, 1)
            assert fixture.refreshes[-1] == {"expected_holdings_version": 2, "refresh": False}
            expect(row(page).locator("td").nth(1)).to_have_text("200")
            fixture.release(price=250)
            assert_values(page, quantity="200", price="$250.00", value="$50,000.00", weight="95.24%")
            expect(holdings(page).locator(".holdings-footer")).to_contain_text("$2,500.00")
            capture(page, "desktop-after-save.png")
            assert fixture.writes == [{"positions": [{"symbol": "AAPL", "quantity": 200}], "cash": 2500}]
            assert not fixture.runs and not fixture.unexpected and not errors
            scenarios.append({"name": "initial-load-and-save", "status": "pass", "refreshes": fixture.refreshes, "writes": fixture.writes, "requests": fixture.requests})
            context.close()
            rendered.extend([
                {"viewport": "1440x900", "artifact": "desktop-loading.png", "observation": "Price and Value retain table structure while accessible skeleton labels and Updating prices signal pending quotes."},
                {"viewport": "1440x900", "artifact": "desktop-success.png", "observation": "Synthetic AAPL 100 at $200 produces $20,000 and 95.24% account weight with $1,000 cash."},
                {"viewport": "1440x900", "artifact": "desktop-after-save.png", "observation": "Saving AAPL 200 and $2,500 cash triggers valuation for holdings version 2 and shows the new total."},
            ])

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            wait_for_pending(page, fixture, 1)
            fixture.release(status=503)
            expect(page.get_by_role("alert")).to_contain_text("Prices could not be updated. Try again.")
            expect(row(page).locator("td").nth(2)).to_have_text("—")
            expect(row(page).locator("td").nth(3)).to_have_text("—")
            expect(holdings(page).locator(".table-coverage")).to_have_text("partial")
            page.wait_for_timeout(1200)
            assert len(fixture.refreshes) == 1 and not fixture.pending, "Failed automatic quote refresh looped"
            capture(page, "desktop-error.png")
            retry = page.get_by_role("button", name="Retry", exact=True)
            retry.focus()
            expect(retry).to_be_focused()
            retry.press("Enter")
            wait_for_pending(page, fixture, 1)
            assert fixture.refreshes[-1] == {"expected_holdings_version": 1, "refresh": True}
            fixture.release()
            assert_values(page)
            expect(page.get_by_role("alert")).to_have_count(0)
            assert not fixture.runs and not fixture.unexpected and not errors
            scenarios.append({"name": "failure-and-keyboard-retry", "status": "pass", "refreshes": fixture.refreshes, "requests": fixture.requests})
            context.close()
            rendered.append({"viewport": "1440x900", "artifact": "desktop-error.png", "observation": "503 preserves quantity and cash, leaves unknown values as dashes, and offers one explicit retry without looping."})

            state = unpriced_state()
            state["holdings"] = []
            state["coverage"] = {"status": "ready", "notes": []}
            state["metrics"][0].update(value=state["cash"], status="ready")
            fixture = Fixtures(state)
            context, page, errors = new_page(browser, fixture)
            page.wait_for_load_state("networkidle")
            expect(holdings(page).get_by_text("No holdings", exact=True)).to_be_visible()
            expect(holdings(page).get_by_role("button", name="Add holdings", exact=True)).to_be_visible()
            page.get_by_role("button", name="Refresh prices", exact=True).click()
            page.wait_for_load_state("networkidle")
            assert not fixture.refreshes, "Cash-only account requested market data"
            capture(page, "desktop-cash-only.png")
            assert not fixture.runs and not fixture.unexpected and not errors
            scenarios.append({"name": "cash-only-no-market-request", "status": "pass", "requests": fixture.requests})
            context.close()
            rendered.append({"viewport": "1440x900", "artifact": "desktop-cash-only.png", "observation": "Cash-only account retains cash and Add holdings action; both initial load and manual refresh avoid price POST."})

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture)
            wait_for_pending(page, fixture, 1)
            save_holdings(page)
            wait_for_pending(page, fixture, 2)
            fixture.release(index=1, price=250)
            assert_values(page, quantity="200", price="$250.00", value="$50,000.00", weight="95.24%")
            fixture.release(index=0, price=200, commit=False)
            page.wait_for_timeout(300)
            assert_values(page, quantity="200", price="$250.00", value="$50,000.00", weight="95.24%")
            assert fixture.state["holdings_version"] == 2
            assert fixture.refreshes == [
                {"expected_holdings_version": 1, "refresh": False},
                {"expected_holdings_version": 2, "refresh": False},
            ]
            assert not fixture.runs and not fixture.unexpected and not errors
            scenarios.append({"name": "late-version-1-response-does-not-overwrite-version-2", "status": "pass", "refreshes": fixture.refreshes, "requests": fixture.requests, "old_route_was_already_aborted": fixture.old_response_aborted})
            context.close()

            fixture = Fixtures()
            context, page, errors = new_page(browser, fixture, width=390, height=844)
            wait_for_pending(page, fixture, 1)
            expect(page.get_by_label("Updating AAPL price", exact=True)).to_be_visible()
            fixture.release()
            assert_values(page)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Page overflows horizontally"
            capture(page, "mobile-holdings.png")
            scroll = holdings(page).locator(".holdings-scroll")
            assert scroll.evaluate("element => element.scrollWidth > element.clientWidth")
            scroll.evaluate("element => { element.scrollLeft = element.scrollWidth; }")
            capture(page, "mobile-values.png")
            assert not fixture.runs and not fixture.unexpected and not errors
            scenarios.append({"name": "mobile-contained-table", "status": "pass", "refreshes": fixture.refreshes, "requests": fixture.requests})
            context.close()
            rendered.extend([
                {"viewport": "390x844", "artifact": "mobile-holdings.png", "observation": "Holdings card stays within the mobile viewport and retains symbol, quantity, cash, and compact controls."},
                {"viewport": "390x844", "artifact": "mobile-values.png", "observation": "Horizontal scrolling inside the table reveals populated price, value and weight without widening the page."},
            ])
        finally:
            browser.close()

    report = {
        "contract": "Existing English portfolio workbench: saving or reopening unpriced actual holdings requests quotes automatically, then fills Price, Value and cash-inclusive Account weight. Saved input remains intact on failures and stale responses. All values and sessions in this report are isolated browser fixtures, not live-market verification.",
        "targetViewports": ["1440x900", "390x844"],
        "accessibility": {"status": "pass", "evidence": "Price/value skeletons have asset-specific accessible labels, Refresh prices is a named disabled control while busy, error uses alert semantics, and Retry works with keyboard Enter. Focused behavioral check, not a full accessibility audit."},
        "responsive": {"status": "pass", "evidence": "1440px and 390px screenshots captured. Mobile document width stays at viewport width; holdings table scroll contains its wide numerical columns."},
        "contentStates": {
            "loading": {"status": "pass", "evidence": "Held quote response displays Updating AAPL price/value skeletons and Updating prices status; no duplicate request."},
            "empty": {"status": "pass", "evidence": "Cash-only account displays No holdings and Add holdings, preserving cash without issuing a quote POST."},
            "error": {"status": "pass", "evidence": "Intercepted 503 displays a retry alert without auto-loop; keyboard retry sends refresh:true and restores values."},
            "partial": {"status": "pass", "evidence": "Failed refresh preserves AAPL quantity/cash and renders unavailable Price and Value as dashes with Partial status."},
            "success": {"status": "pass", "evidence": "Initial and saved holdings versions show exact fixture price/value/weight; old version response cannot replace new holdings; no model runs requested."},
            "permission": {"status": "not-applicable", "reason": "This UI change adds no permission surface. Session ownership and CSRF rejection are server tests outside the intercepted browser scope; this script checks each write carries the fixture CSRF token."},
        },
        "renderedEvidence": rendered,
        "scenarios": scenarios,
        "limitations": ["All API routes are intercepted; no live auth, market provider, MCP, real account writes or model calls are validated here.", "Quotes $200 and $250 and account data are synthetic test fixtures.", "Screenshots require separate visual inspection; the evidence schema checker cannot establish visual quality."],
    }
    (REPORT / "evidence.json").write_text(json.dumps(report, indent=2) + "\n")
    (REPORT / "README.md").write_text(
        "# Holdings valuation browser verification\n\n"
        "All API routes were intercepted. The $200/$250 prices are synthetic test fixtures, not live market data. No real account mutations, MCP requests, or model runs occurred.\n\n"
        + "\n".join(f"- PASS: {item['name']}" for item in scenarios)
        + "\n\nSee `evidence.json` for requests, assertions and rendered screenshots.\n"
    )
    print(json.dumps({"status": "pass", "scenarios": len(scenarios), "report": str(REPORT)}, indent=2))


if __name__ == "__main__":
    main()
