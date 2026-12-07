import copy
import hashlib
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from riskdesk import store
from riskdesk.api import app
from riskdesk.config import settings
from riskdesk.profiles import asset_catalog


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "sqlite:///" + str(tmp_path / "valuation.db"))
    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "uploads"))
    store.reset_engine()
    store.migrate()
    store.ensure_account("owner", "owner@example.test", "Owner")
    store.set_holdings("owner", [{"symbol": "AAPL", "quantity": 100}], 1000)
    yield
    store.reset_engine()


def market(symbols, price=200, **extra):
    today = datetime.now(timezone.utc).date().isoformat()
    return {
        "latest_prices": {symbol: price for symbol in symbols},
        "latest_prices_as_of": {symbol: today for symbol in symbols},
        "data_as_of": today,
        "source": "Test provider", "snapshot_id": "test-snapshot",
        "fetched_at": today + "T12:00:00+00:00", "cache_hit": True,
        "delivery_source": "cache", "upstream_attempted": False, "upstream_succeeded": False,
        **extra,
    }


def fake_mcp(monkeypatch, response=None, during=None):
    from riskdesk import valuation

    calls = []

    async def call(tool, arguments, user_id, agent, emit):
        calls.append((tool, arguments, user_id, agent))
        await emit("tool_started", {"tool": tool, "arguments": arguments})
        if during:
            during()
        value = response(arguments["symbols"]) if response else market(arguments["symbols"])
        await emit("tool_completed", {
            "tool": tool, "source": value["source"], "snapshot_id": value["snapshot_id"],
            "cache_hit": value["cache_hit"], "delivery_source": value["delivery_source"],
            "upstream_attempted": value["upstream_attempted"], "upstream_succeeded": value["upstream_succeeded"],
        })
        return value

    monkeypatch.setattr(valuation, "call_mcp", call)
    return calls


def business_state():
    with store.transaction() as s:
        a = store.account(s, "owner")
        return {key: copy.deepcopy(getattr(a, key)) for key in (
            "positions", "cash", "holdings_version", "profile_version", "portfolio_version", "target",
            "proposal_id", "artifact_ids", "answers", "ledger", "generation",
        )}


async def test_automatic_valuation_uses_mcp_and_preserves_business_state(database, monkeypatch):
    from riskdesk import valuation

    before = business_state()
    calls = fake_mcp(monkeypatch)
    dashboard = await valuation.refresh_holdings("owner", 1)
    holding = dashboard["holdings"][0]
    assert holding["quantity"] == 100 and holding["price"] == 200 and holding["value"] == 20000
    assert holding["weight"] == pytest.approx(20000 / 21000)
    assert holding["source"] == "Manual" and holding["valuation_source"] == "Test provider"
    assert holding["valuation_snapshot_id"] == "test-snapshot"
    assert holding["valuation_delivery_source"] == "cache"
    assert dashboard["coverage"]["status"] == "ready"
    assert dashboard["metrics"][0]["value"] == 21000
    assert calls[0][0] == "market_get_prices" and calls[0][2:] == ("owner", "valuation")
    assert calls[0][1]["symbols"] == ["AAPL"] and calls[0][1]["refresh"] is False
    assert (datetime.fromisoformat(calls[0][1]["end"]) - datetime.fromisoformat(calls[0][1]["start"])).days == 90
    after = business_state()
    assert {k: v for k, v in before.items() if k != "positions"} == {
        k: v for k, v in after.items() if k != "positions"
    }
    with store.transaction() as s:
        assert not s.scalars(select(store.Run)).all() and not s.scalars(select(store.Message)).all()
        audit = s.scalar(select(store.Version).where(store.Version.kind == "valuation"))
        assert audit.user_id == "owner" and audit.payload["status"] == "completed"
        assert [e["type"] for e in audit.payload["events"]] == ["tool_started", "tool_completed"]


async def test_valuation_batches_owned_symbols_and_respects_explicit_refresh(database, monkeypatch):
    from riskdesk import valuation

    catalog = asset_catalog()
    catalog += [{**catalog[0], "symbol": f"TEST{i}"} for i in range(30 - len(catalog))]
    monkeypatch.setattr(store, "asset_catalog", lambda: catalog)
    symbols = [a["symbol"] for a in catalog]
    store.set_holdings("owner", [{"symbol": symbol, "quantity": 1} for symbol in symbols], 0)
    calls = fake_mcp(monkeypatch)
    dashboard = await valuation.refresh_holdings("owner", 2, refresh=True)
    assert [len(call[1]["symbols"]) for call in calls] == [24, 6]
    assert all(call[1]["refresh"] for call in calls)
    assert set(symbol for call in calls for symbol in call[1]["symbols"]) == set(symbols)
    assert all(h["price"] == 200 for h in dashboard["holdings"])


async def test_second_batch_failure_does_not_partially_apply_prices(database, monkeypatch):
    from riskdesk import valuation

    catalog = [{**asset_catalog()[0], "symbol": f"TEST{i}"} for i in range(25)]
    monkeypatch.setattr(store, "asset_catalog", lambda: catalog)
    store.set_holdings("owner", [{"symbol": a["symbol"], "quantity": 1} for a in catalog], 1000)
    before = business_state()

    def response(symbols):
        return market(symbols, latest_prices={} if len(symbols) == 1 else {s: 200 for s in symbols})

    calls = fake_mcp(monkeypatch, response)
    with pytest.raises(valuation.ValuationUnavailable):
        await valuation.refresh_holdings("owner", 2)
    assert len(calls) == 2 and business_state() == before
    with store.transaction() as s:
        audit = s.scalar(select(store.Version).where(store.Version.kind == "valuation"))
        assert audit.payload["status"] == "failed" and len(audit.payload["events"]) == 4


async def test_cash_only_account_does_not_query_market(database, monkeypatch):
    from riskdesk import valuation

    store.set_holdings("owner", [], 1234)
    calls = fake_mcp(monkeypatch)
    dashboard = await valuation.refresh_holdings("owner", 2)
    assert not calls and dashboard["metrics"][0]["value"] == 1234


@pytest.mark.parametrize("case", ["missing", "zero", "bool", "nan", "date", "snapshot", "source"])
async def test_malformed_quotes_never_change_existing_holdings(database, monkeypatch, case):
    from riskdesk import valuation

    fake_mcp(monkeypatch)
    await valuation.refresh_holdings("owner", 1)
    before = business_state()

    def response(symbols):
        result = market(symbols)
        if case == "missing":
            result["latest_prices"].clear()
        elif case in {"zero", "bool", "nan"}:
            result["latest_prices"]["AAPL"] = {"zero": 0, "bool": True, "nan": float("nan")}[case]
        elif case == "date":
            result["latest_prices_as_of"]["AAPL"] = "invalid"
        else:
            result["snapshot_id" if case == "snapshot" else "source"] = ""
        return result

    fake_mcp(monkeypatch, response)
    with pytest.raises(valuation.ValuationUnavailable):
        await valuation.refresh_holdings("owner", 1)
    assert business_state() == before


async def test_stale_version_rejected_before_mcp_and_late_reply_fenced(database, monkeypatch):
    from riskdesk import valuation

    calls = fake_mcp(monkeypatch)
    with pytest.raises(ValueError, match="Holdings changed"):
        await valuation.refresh_holdings("owner", 0)
    assert not calls
    fake_mcp(monkeypatch, during=lambda: store.set_holdings("owner", [{"symbol": "MSFT", "quantity": 2}], 55))
    with pytest.raises(ValueError, match="Holdings changed"):
        await valuation.refresh_holdings("owner", 1)
    data = store.dashboard("owner")
    assert data["cash"] == 55 and data["holdings"][0]["symbol"] == "MSFT"
    assert data["holdings"][0]["price"] is None
    with store.transaction() as s:
        audit = s.scalar(select(store.Version).where(store.Version.kind == "valuation"))
        assert audit.payload["status"] == "discarded" and len(audit.payload["events"]) == 2


async def test_account_generation_change_fences_reply(database, monkeypatch):
    from riskdesk import valuation

    def reset_generation():
        with store.transaction() as s:
            store.account(s, "owner", True).generation += 1

    fake_mcp(monkeypatch, during=reset_generation)
    with pytest.raises(ValueError, match="Holdings changed"):
        await valuation.refresh_holdings("owner", 1)
    assert store.dashboard("owner")["holdings"][0]["price"] is None


async def test_older_quote_and_late_review_cannot_overwrite_newer_prices(database, monkeypatch):
    from riskdesk import valuation

    fake_mcp(monkeypatch)
    await valuation.refresh_holdings("owner", 1)
    before = business_state()
    fake_mcp(monkeypatch, lambda symbols: market(symbols, 1, fetched_at="2000-01-01T00:00:00+00:00"))
    await valuation.refresh_holdings("owner", 1)
    assert business_state() == before
    store.create_run("owner", {"question": "Review holdings"})
    run = store.claim_run("test-worker")
    store.complete_run(run["id"], run["lease_token"], {
        "valuation": {"prices": {"AAPL": 1}, "data_as_of": "2000-01-01", "source": "Old snapshot"},
    })
    assert store.dashboard("owner")["holdings"] == before["positions"]


def test_refresh_endpoint_auth_csrf_and_no_cross_user_input(database, monkeypatch):
    fake_mcp(monkeypatch)
    with store.transaction() as s:
        s.add(store.LoginSession(id=hashlib.sha256(b"valuation-session").hexdigest(), user_id="owner",
                                 csrf="csrf", expires=time.time() + 300))
    with TestClient(app) as client:
        body = {"expected_holdings_version": 1}
        assert client.post("/api/holdings/refresh", json=body).status_code == 401
        client.cookies.set("riskdesk_session", "valuation-session")
        assert client.post("/api/holdings/refresh", json=body).status_code == 403
        client.headers["X-CSRF-Token"] = "csrf"
        assert client.post("/api/holdings/refresh", json={**body, "user_id": "another-user"}).status_code == 422
        assert client.post("/api/holdings/refresh", json={"expected_holdings_version": 0}).status_code == 409
        response = client.post("/api/holdings/refresh", json=body)
        assert response.status_code == 200 and response.json()["holdings"][0]["value"] == 20000


def test_upstream_failure_returns_retryable_error_and_preserves_saved_holdings(database, monkeypatch):
    from riskdesk import valuation

    async def fail(*args, **kwargs):
        raise ValueError("Provider secret response must not leak")

    monkeypatch.setattr(valuation, "call_mcp", fail)
    with store.transaction() as s:
        s.add(store.LoginSession(id=hashlib.sha256(b"valuation-session").hexdigest(), user_id="owner",
                                 csrf="csrf", expires=time.time() + 300))
    before = business_state()
    with TestClient(app) as client:
        client.cookies.set("riskdesk_session", "valuation-session")
        client.headers["X-CSRF-Token"] = "csrf"
        response = client.post("/api/holdings/refresh", json={"expected_holdings_version": 1})
        assert response.status_code == 503
        assert response.json()["detail"] == "Prices could not be updated. Try again."
    assert business_state() == before
