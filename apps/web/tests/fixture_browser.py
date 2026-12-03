"""Explicit browser-only fixtures for deterministic UI states. No runtime fallback.

Run with the Vite dev server on 127.0.0.1:5173:
uv run --no-project --with playwright python apps/web/tests/fixture_browser.py
"""

import copy
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[3]
REPORT = Path(os.environ.get("RISKDESK_REPORT_DIR", str(ROOT / "reports/frontend-validation")))
REPORT.mkdir(parents=True, exist_ok=True)
NOW = "2026-12-01T16:00:00Z"
USER = {
    "id": "fixture-user",
    "name": "Alex Morgan",
    "email": "fixture@example.test",
    "is_demo": True,
    "csrf_token": "test-only-token",
}
PROFILE = {
    "version": 1,
    "answers": {"review_cadence": "quarterly"},
    "summary": {},
    "complete": True,
    "updated_at": NOW,
}
QUESTIONNAIRE = {
    "sections": [
        {
            "id": "review",
            "title": "Review preferences",
            "questions": [
                {
                    "id": "review_cadence",
                    "title": "Review schedule",
                    "type": "single",
                    "required": True,
                    "options": [
                        {"value": "monthly", "label": "Monthly"},
                        {"value": "quarterly", "label": "Quarterly"},
                    ],
                }
            ],
        }
    ]
}
DATES = [f"2026-{month:02d}-01" for month in range(1, 13)]


def artifact(widget, title, kind="line", state="actual", status="ready"):
    return {
        "id": f"fixture-{widget}-{state}",
        "widget_id": widget,
        "title": title,
        "kind": kind,
        "portfolio_state": state,
        "analysis_kind": "scenario"
        if kind == "scenario"
        else "backtest"
        if kind == "line"
        else "risk"
        if kind == "risk"
        else "valuation",
        "snapshot_id": "fixture-snapshot",
        "run_id": "fixture-run",
        "revision": 1,
        "profile_version": 1,
        "portfolio_version": 1,
        "unit": "USD" if kind in ("line", "scenario") else "weight",
        "currency": "USD",
        "data_as_of": NOW,
        "source": "Test fixture",
        "status": status,
        "method": {
            "name": "UI fixture",
            "version": "1",
            "assumptions": ["Synthetic values used only by browser tests."],
        },
        "data": {},
    }


performance = artifact("performance", "Historical performance", status="partial")
performance["data"] = {
    "dates": DATES,
    "series": [
        {
            "id": "portfolio",
            "label": "Portfolio",
            "values": [
                100000,
                104000,
                101000,
                None,
                107000,
                111000,
                108000,
                112000,
                119000,
                116000,
                120000,
                122000,
            ],
        },
        {
            "id": "benchmark",
            "label": "S&P 500",
            "values": [
                100000,
                103000,
                104000,
                102000,
                106000,
                107000,
                110000,
                111000,
                113000,
                116000,
                117000,
                119000,
            ],
            "color": "#7e9bea",
        },
    ],
}
allocation = artifact("allocation", "Allocation", "allocation")
allocation["data"] = {
    "rows": [
        {"symbol": "AAPL", "actual": 0.28},
        {"symbol": "MSFT", "actual": 0.26},
        {"symbol": "NVDA", "actual": 0.20},
        {"symbol": "VTI", "actual": 0.12},
        {"symbol": "BTC-USD", "actual": 0.04},
        {"symbol": "CASH", "actual": 0.10},
    ]
}
scenario = artifact("scenario", "Forward scenarios", "scenario")
scenario["data"] = {
    "dates": DATES,
    "historical_count": 6,
    "series": [
        {
            "id": "p50",
            "label": "Median",
            "values": [
                100000,
                102000,
                103000,
                104000,
                105000,
                106000,
                107000,
                108000,
                109000,
                110000,
                111000,
                112000,
            ],
        },
        {
            "id": "p10",
            "label": "P10",
            "values": [None] * 5 + [106000, 102000, 99000, 96000, 93000, 90000, 87000],
            "color": "#7e9bea",
        },
        {
            "id": "p90",
            "label": "P90",
            "values": [None] * 5 + [106000, 112000, 116000, 120000, 124000, 128000, 132000],
            "color": "#7e9bea",
        },
    ],
}
risk = artifact("risk", "Risk contribution", "risk")
risk["data"] = {
    "rows": [
        {"symbol": "AAPL", "actual": 0.31},
        {"symbol": "MSFT", "actual": 0.25},
        {"symbol": "NVDA", "actual": 0.42},
        {"symbol": "VTI", "actual": -0.02},
        {"symbol": "BTC-USD", "actual": 0.04},
    ]
}
proposal_artifact = copy.deepcopy(allocation)
proposal_artifact.update(
    id="fixture-allocation-proposal", portfolio_state="proposal", title="Proposed allocation"
)
proposal_artifact["data"] = {
    "rows": [
        {"symbol": "AAPL", "actual": 0.28, "proposal": 0.20},
        {"symbol": "MSFT", "actual": 0.26, "proposal": 0.20},
        {"symbol": "VTI", "actual": 0.12, "proposal": 0.50},
        {"symbol": "CASH", "actual": 0.10, "proposal": 0.10},
    ]
}
DASH = {
    "user": USER,
    "profile_version": 1,
    "holdings_version": 1,
    "portfolio_version": 1,
    "currency": "USD",
    "cash": 10000,
    "valuation_as_of": NOW,
    "holdings": [
        {
            "symbol": symbol,
            "name": name,
            "asset_class": "crypto" if symbol == "BTC-USD" else "etf" if symbol == "VTI" else "stock",
            "sector": "Information Technology",
            "quantity": 10,
            "price": None if symbol == "NVDA" else 200,
            "value": None if symbol == "NVDA" else 2000,
            "weight": None if symbol == "NVDA" else 0.20,
            "change_pct": None,
            "source": "Test fixture",
            "data_as_of": NOW,
        }
        for symbol, name in [
            ("AAPL", "Apple"),
            ("MSFT", "Microsoft"),
            ("NVDA", "NVIDIA Corporation with a deliberately long asset name"),
            ("VTI", "Vanguard Total Stock Market ETF"),
            ("BTC-USD", "Bitcoin"),
        ]
    ],
    "metrics": [
        {
            "id": "value",
            "label": "Portfolio value",
            "value": 122000,
            "format": "currency",
            "status": "partial",
        },
        {"id": "cash", "label": "Cash", "value": 10000, "format": "currency", "status": "ready"},
        {"id": "assets", "label": "Assets", "value": 5, "format": "number", "status": "ready"},
        {"id": "crypto", "label": "Crypto exposure", "value": 0.04, "format": "percent", "status": "ready"},
    ],
    "target": None,
    "proposal": {
        "id": "fixture-proposal",
        "version": 1,
        "state": "proposal",
        "weights": {"AAPL": 0.20, "MSFT": 0.20, "VTI": 0.50, "CASH": 0.10},
        "rationale": "Fixture proposal.",
        "profile_version": 1,
        "holdings_version": 1,
    },
    "artifacts": [performance, allocation, scenario, risk, proposal_artifact],
    "layout": {"widget_order": ["performance", "allocation", "scenario", "risk", "holdings"]},
    "messages": [],
    "active_run_id": None,
    "connections": [],
    "capabilities": {"dictation": False, "uploads": True, "okx": True},
    "coverage": {"status": "partial", "notes": ["Missing fixture quote."]},
}
observations, errors, requests = [], [], []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    context.add_init_script(
        """window.__streams=[]; class TestEventSource {constructor(url){this.url=url;this.listeners={};window.__streams.push(this);setTimeout(()=>this.onopen?.(),1)}addEventListener(type,fn){this.listeners[type]=fn}close(){}emit(type,payload,id){this.listeners[type]?.({lastEventId:String(id),data:JSON.stringify(payload)})}};window.EventSource=TestEventSource;"""
    )
    page = context.new_page()
    # Explicit browser-only image fixture; no external host or model is contacted.
    page.route(
        "https://raw.githubusercontent.com/python-pillow/Pillow/main/Tests/images/hopper.png",
        lambda route: route.fulfill(
            content_type="image/png", body=(ROOT / "apps/web/tests/fixtures/hopper.png").read_bytes()
        ),
    )
    page.on("pageerror", lambda e: errors.append(str(e)))
    state = copy.deepcopy(DASH)
    state["notices"] = [
        {
            "id": "fixture-drift",
            "kind": "allocation_drift",
            "title": "Allocation drift · 12 pp",
            "data_as_of": NOW,
        },
        {"id": "fixture-due", "kind": "review_due", "title": "Review due", "due_at": NOW},
    ]
    failed = [False]
    pending_dashboard = []
    hold_dashboard = [False]

    def route_api(route):
        req = route.request
        path = urlparse(req.url).path.removeprefix("/api")
        requests.append(
            {"path": path, "method": req.method, "body": req.post_data if req.method != "GET" else None}
        )
        if req.method != "GET":
            assert req.headers.get("x-csrf-token") == USER["csrf_token"]
        if path == "/me":
            result = USER
        elif path == "/profile":
            result = PROFILE
        elif path == "/questionnaire":
            result = QUESTIONNAIRE
        elif path == "/dashboard":
            if hold_dashboard[0]:
                pending_dashboard.append(route)
                return
            if failed[0]:
                route.fulfill(status=503, json={"detail": "Test service unavailable."})
                return
            result = state
        elif path == "/layout":
            state["layout"] = req.post_data_json
            result = state["layout"]
        elif path == "/runs":
            result = {"run_id": "fixture-run", "status": "queued"}
        elif path == "/runs/fixture-run/cancel":
            result = {"status": "cancelling"}
        elif path == "/proposals/fixture-proposal/accept":
            state["target"] = {**state["proposal"], "state": "target"}
            result = state["target"]
        elif path == "/uploads/fixture-persisted-image":
            route.fulfill(
                content_type="image/png", body=(ROOT / "apps/web/tests/fixtures/hopper.png").read_bytes()
            )
            return
        else:
            route.fulfill(status=404, json={"detail": "Unconfigured test fixture."})
            return
        route.fulfill(json=result)

    page.route("**/api/**", route_api)
    hold_dashboard[0] = True
    page.goto("http://127.0.0.1:5173")
    expect(page.get_by_label("Loading workspace")).to_be_visible()
    page.screenshot(path=str(REPORT / "fixture-loading-desktop.png"))
    hold_dashboard[0] = False
    for route in pending_dashboard:
        route.fulfill(json=state)
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="Review reminders, 2", exact=True).click()
    expect(page.get_by_role("region", name="Review reminders")).to_contain_text("Allocation drift · 12 pp")
    expect(page.get_by_role("region", name="Review reminders")).to_contain_text("Review due")
    page.keyboard.press("Escape")
    expect(page.get_by_role("region", name="Review reminders")).to_have_count(0)
    expect(page.get_by_role("heading", name="Historical performance", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Proposed allocation", exact=True)).to_have_count(0)
    expect(page.locator('tr[data-content-id="NVDA"]')).to_contain_text("—")
    path = page.locator('[data-widget-id="performance"] svg path').first.get_attribute("d")
    assert path.count("M") >= 2, path
    page.screenshot(path=str(REPORT / "fixture-charts-desktop.png"))
    page.locator('[data-widget-id="scenario"]').screenshot(path=str(REPORT / "fixture-scenario-card.png"))
    page.locator('[data-widget-id="risk"]').screenshot(path=str(REPORT / "fixture-risk-card.png"))
    page.locator('[data-widget-id="performance"]').scroll_into_view_if_needed()
    observations.append(
        "Browser-only fixtures: loading skeleton, partial quote em dashes and chart gaps; actual/proposal artifacts with the same widget ID remain separate."
    )
    # Chart keyboard navigation and visible focus.
    chart = page.locator('[data-widget-id="performance"] svg[role="img"]')
    chart.focus()
    assert page.evaluate("document.activeElement.matches(':focus-visible')")
    chart.press("ArrowRight")
    expect(page.locator('[data-widget-id="performance"] .chart-footer')).to_contain_text("Feb")
    handle = page.locator('[data-widget-id="performance"] .drag-handle')
    handle.focus()
    handle.press("Enter")
    move = page.get_by_role("menuitem", name="Move down", exact=True)
    move.focus()
    move.press("Enter")
    expect(page.locator("[data-widget-id]").first).to_have_attribute("data-widget-id", "allocation")
    page.locator(".drag-handle").first.focus()
    page.keyboard.press("Enter")
    reset = page.get_by_role("menuitem", name="Reset layout", exact=True)
    reset.focus()
    reset.press("Enter")
    expect(page.locator("[data-widget-id]").first).to_have_attribute("data-widget-id", "performance")
    # Forward pointer sorting and keyboard controls still work after a drag.
    source = page.locator('[data-widget-id="performance"] .drag-handle').bounding_box()
    target = page.locator('[data-widget-id="allocation"] .widget-header').bounding_box()
    page.mouse.move(source["x"] + source["width"] / 2, source["y"] + source["height"] / 2)
    page.mouse.down()
    page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2, steps=15)
    page.mouse.up()
    expect(page.locator("[data-widget-id]").first).to_have_attribute("data-widget-id", "allocation")
    page.locator(".drag-handle").first.focus()
    page.keyboard.press("Enter")
    reset = page.get_by_role("menuitem", name="Reset layout", exact=True)
    reset.focus()
    reset.press("Enter")
    expect(page.locator("[data-widget-id]").first).to_have_attribute("data-widget-id", "performance")
    # Drag chart to chat keeps card order unchanged and attaches immutable artifact version.
    original = page.locator("[data-widget-id]").evaluate_all("els=>els.map(e=>e.dataset.widgetId)")
    source = page.locator('[data-widget-id="performance"] .drag-handle').bounding_box()
    target = page.locator(".composer").bounding_box()
    page.mouse.move(source["x"] + source["width"] / 2, source["y"] + source["height"] / 2)
    page.mouse.down()
    page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2, steps=12)
    expect(page.locator(".drag-ghost")).to_be_visible()
    page.mouse.up()
    expect(page.locator(".context-chip")).to_contain_text("Historical performance")
    assert page.locator("[data-widget-id]").evaluate_all("els=>els.map(e=>e.dataset.widgetId)") == original
    text = page.get_by_role("textbox", name="Message the advisor")
    text.fill("Explain this chart.")
    text.press("Enter")
    expect(page.get_by_role("button", name="Stop analysis")).to_be_visible()
    run_request = next(r for r in reversed(requests) if r["path"] == "/runs")
    refs = json.loads(run_request["body"])["context_refs"]
    assert refs == [
        {
            "kind": "artifact",
            "id": "fixture-performance-actual",
            "snapshot_id": "fixture-snapshot",
            "revision": 1,
        }
    ]

    def emit(kind, payload, ident):
        page.evaluate(
            "([kind,payload,id])=>window.__streams.at(-1).emit(kind,payload,id)", [kind, payload, ident]
        )

    emit(
        "agent_status",
        {"agent": "Research Analyst", "status": "working", "activity": "Checking market coverage"},
        1,
    )
    emit(
        "tool_started",
        {"agent": "Research Analyst", "tool": "market.history", "arguments": {"symbols": ["AAPL"]}},
        2,
    )
    emit(
        "tool_completed",
        {
            "agent": "Research Analyst",
            "tool": "market.history",
            "cache_hit": True,
            "delivery_source": "cache",
            "data_as_of": NOW,
        },
        3,
    )
    emit("text_delta", {"delta": "Discarded partial."}, 4)
    emit("run_started", {"attempt": 2}, 5)
    expect(page.get_by_text("Discarded partial.", exact=True)).to_have_count(0)
    emit("tool_started", {"agent": "Quant and Forecast", "tool": "quant.risk"}, 6)
    emit(
        "tool_completed",
        {
            "agent": "Quant and Forecast",
            "tool": "quant.risk",
            "delivery_source": "stale_snapshot",
            "source": "Yahoo Finance",
        },
        7,
    )
    markdown = "## Portfolio review\n\n**Concentration** is the priority.\n\n| Asset | Weight | Rationale |\n| --- | ---: | --- |\n| Johnson & Johnson (JNJ) | 15% | Diversified health care exposure with a deliberately long explanation that should wrap normally inside a horizontally scrollable table. |\n\n![Risk Desk chart](/api/uploads/fixture-persisted-image)\n\n![Public image](https://raw.githubusercontent.com/python-pillow/Pillow/main/Tests/images/hopper.png)\n\n![Unsupported image](/favicon.svg)\n\n<iframe src='https://invalid.example'></iframe>"
    emit("text_delta", {"delta": markdown}, 8)
    expect(page.locator(".message-assistant table")).to_be_visible()
    table = page.locator(".message-assistant .markdown-table")
    assert table.evaluate("el=>el.scrollWidth > el.clientWidth")
    for cell in page.locator(".message-assistant tbody tr").first.locator("td").all()[:2]:
        assert (
            cell.evaluate(
                "el=>{const r=document.createRange();r.selectNodeContents(el);return r.getClientRects().length}"
            )
            == 1
        )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.locator(".message-assistant img").first).to_be_visible()
    expect(page.locator(".message-assistant iframe")).to_have_count(0)
    expect(page.locator(".tool-source")).to_have_text("Snapshot")
    page.screenshot(path=str(REPORT / "fixture-streaming-desktop.png"))
    page.evaluate("window.__streams.at(-1).onerror()")
    expect(page.get_by_role("status").filter(has_text="Reconnecting")).to_be_visible()
    page.wait_for_function("window.__streams.length === 2")
    assert page.evaluate("window.__streams.at(-1).url.endsWith('after=8')")
    emit("text_delta", {"delta": "Duplicate cursor text"}, 8)
    expect(page.get_by_text("Duplicate cursor text", exact=True)).to_have_count(0)
    emit("suggestion", {"text": "How would this change my concentration?"}, 9)
    text.focus()
    text.press("Tab")
    assert text.input_value() == "How would this change my concentration?"
    assert len([r for r in requests if r["path"] == "/runs"]) == 1
    observations.append(
        "Fixture streaming: model Markdown tables/images render with raw HTML inert; recovery clears old partial text, genuine event metadata labels Snapshot, and Tab accepts a follow-up without sending."
    )
    observations.append(
        "Fixture EventSource reconnect preserves cursor=8 and ignores duplicate event 8; reconnecting status is visible."
    )
    page.get_by_role("button", name="Stop analysis").click()
    assert any(r["path"].endswith("/cancel") for r in requests)
    state["messages"] = [
        {"id": "fixture-persisted-message", "role": "assistant", "content": markdown, "created_at": NOW}
    ]
    emit("run_completed", {}, 10)
    expect(page.get_by_role("button", name="Send message")).to_be_visible()
    expect(page.locator('[data-content-id="fixture-persisted-message"]')).to_be_visible()
    text.fill("")
    page.locator('[data-content-id="fixture-persisted-message"] strong').evaluate(
        "el=>{const r=document.createRange();r.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(r);el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}))}"
    )
    expect(page.locator(".selection-ask")).to_be_visible()
    page.get_by_role("heading", name="Portfolio", exact=True).evaluate(
        "el=>{const r=document.createRange();r.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(r);el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}))}"
    )
    expect(page.locator(".selection-ask")).to_have_count(0)
    page.locator('[data-content-id="fixture-persisted-message"] strong').evaluate(
        "el=>{const r=document.createRange();r.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(r);el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}))}"
    )
    expect(page.locator(".selection-ask")).to_be_visible()
    # Selection can collapse while the floating action remains visible. The
    # action must use its captured reference, not unmount itself on mouseup.
    page.evaluate("getSelection().removeAllRanges()")
    page.locator(".selection-ask").click()
    expect(page.locator(".context-chip")).to_contain_text("Concentration")
    page.get_by_role("button", name="Remove Concentration reference", exact=True).click()
    message_image = page.locator('[data-content-id="fixture-persisted-message"] img').first
    message_image.scroll_into_view_if_needed()
    source = message_image.bounding_box()
    target = page.locator(".composer").bounding_box()
    page.mouse.move(source["x"] + source["width"] / 2, source["y"] + source["height"] / 2)
    page.mouse.down()
    page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2, steps=12)
    expect(page.locator(".drag-ghost")).to_be_visible()
    page.mouse.up()
    expect(page.locator(".context-chip")).to_contain_text("Attached image")
    page.get_by_role("button", name="Remove Attached image reference", exact=True).click()
    message_image.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text("Attached image")
    text.fill("Describe the attached chart")
    page.get_by_role("button", name="Send message", exact=True).click()
    submitted_image = json.loads(next(r["body"] for r in reversed(requests) if r["path"] == "/runs"))
    assert submitted_image["context_refs"] == [{"kind": "image", "id": "fixture-persisted-image"}]
    page.get_by_role("button", name="Stop analysis", exact=True).click()
    emit("run_completed", {}, 1)
    page.locator('[data-content-id="fixture-persisted-message"] img').nth(1).click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text("Image")
    text.fill("Describe this public image")
    page.get_by_role("button", name="Send message", exact=True).click()
    submitted_remote = json.loads(next(r["body"] for r in reversed(requests) if r["path"] == "/runs"))
    assert submitted_remote["context_refs"] == [
        {
            "kind": "image",
            "id": "fixture-persisted-message",
            "text": "https://raw.githubusercontent.com/python-pillow/Pillow/main/Tests/images/hopper.png",
        }
    ]
    page.get_by_role("button", name="Stop analysis", exact=True).click()
    emit("run_completed", {}, 1)
    page.locator('[data-content-id="fixture-persisted-message"] img').last.click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text("Image link")
    page.get_by_role("button", name="Remove Image link reference", exact=True).click()
    observations.append(
        "Pointer drag-to-advisor preserves layout and sends immutable artifact references; persisted-message text selection attaches context; uploaded images send exact owned upload ref, HTTPS Markdown image sends owning message id and exact URL, unsupported image remains explicitly labeled Image link; cancellation reaches endpoint."
    )
    observations.append(
        "Persisted advisor images support the same tactile drag-to-composer and right-click context actions as dashboard cards."
    )
    page.get_by_role("button", name="Proposal", exact=True).click()
    expect(page.get_by_role("heading", name="Proposed allocation", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Historical performance", exact=True)).to_have_count(0)
    page.locator(".allocation-summary").click(button="right")
    page.get_by_role("menuitem", name="Ask AI", exact=True).click()
    expect(page.locator(".context-chip")).to_contain_text("Proposed allocation")
    text.fill("Explain this proposed allocation.")
    text.press("Enter")
    expect(page.get_by_role("button", name="Stop analysis")).to_be_visible()
    request = next(r for r in reversed(requests) if r["path"] == "/runs")
    assert json.loads(request["body"])["context_refs"] == [
        {"kind": "allocation", "id": "fixture-proposal", "revision": 1}
    ]
    emit("run_cancelled", {}, 11)
    expect(page.get_by_role("button", name="Send message")).to_be_visible()
    page.get_by_role("button", name="Save as target", exact=True).click()
    expect(page.get_by_text("Accepted · v1", exact=True)).to_be_visible()
    assert any(r["path"].endswith("/accept") for r in requests)
    observations.append(
        "Proposal acceptance calls version-checked endpoint and switches to the accepted target without altering actual holdings."
    )
    page.get_by_role("button", name="Actual holdings", exact=True).click()
    page.set_viewport_size({"width": 390, "height": 844})
    if page.get_by_role("button", name="Close advisor", exact=True).is_visible():
        page.get_by_role("button", name="Close advisor", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "fixture-charts-mobile.png"))
    page.get_by_role("button", name="Review reminders, 2", exact=True).click()
    popover = page.get_by_role("region", name="Review reminders").bounding_box()
    assert popover["x"] >= 0 and popover["x"] + popover["width"] <= 390
    page.screenshot(path=str(REPORT / "fixture-reminders-mobile.png"))
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Open advisor", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "fixture-advisor-mobile.png"))
    page.get_by_role("button", name="Close advisor", exact=True).click()
    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("textbox", name="Filter holdings").fill("NO_MATCH")
    expect(page.get_by_text("No matching assets", exact=True)).to_be_visible()
    failed[0] = True
    page.get_by_role("button", name="Reload workspace", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text("Test service unavailable.")
    failed[0] = False
    page.get_by_role("button", name="Retry", exact=True).click()
    expect(page.get_by_role("alert")).to_have_count(0)
    observations.append(
        "Fixture desktop/mobile layouts contain long labels and Markdown tables with no page overflow; search empty state and recoverable API error retain safe actions."
    )
    state.update(holdings=[], cash=0, target=None, proposal=None, artifacts=[], valuation_as_of=None)
    state["metrics"] = [{**metric, "value": 0, "status": "ready"} for metric in state["metrics"]]
    page.get_by_role("button", name="Reload workspace", exact=True).click()
    build = page.locator(".workspace-toolbar").get_by_role("button", name="Build portfolio", exact=True)
    expect(build).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(REPORT / "fixture-new-portfolio-mobile.png"))
    build.click()
    expect(page.get_by_role("button", name="Stop analysis", exact=True)).to_be_visible()
    assert (
        json.loads(next(r for r in reversed(requests) if r["path"] == "/runs")["body"])["intent"]
        == "generate"
    )
    emit("run_cancelled", {}, 12)
    observations.append(
        "Empty complete-profile fixture exposes Build portfolio as the primary action, fits 390px and sends intent generate only after explicit click."
    )
    assert not re.search(r"[\u3400-\u9fff]", page.locator("body").inner_text())
    assert not errors, errors
    browser.close()
(REPORT / "fixture-observations.json").write_text(
    json.dumps(
        {
            "scope": "Browser-only deterministic fixtures; not proof of live model or market results.",
            "observations": observations,
            "page_errors": errors,
        },
        indent=2,
    )
    + "\n"
)
print(f"Passed {len(observations)} fixture browser observations; no page errors.")
