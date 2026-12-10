import copy
from datetime import date, timedelta
import hashlib
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from riskdesk import store
from riskdesk.api import app
from riskdesk.config import settings
from riskdesk.quant import analyze_market


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "sqlite:///" + str(tmp_path / "window.db"))
    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "uploads"))
    store.reset_engine()
    store.migrate()
    store.seed_demo()
    yield
    store.reset_engine()


def inputs():
    dashboard = store.dashboard(settings.demo_user_id)
    return {
        "expected_version": dashboard["analysis_window"]["version"],
        "expected_holdings_version": dashboard["holdings_version"],
        "expected_profile_version": dashboard["profile_version"],
        "expected_portfolio_version": dashboard["portfolio_version"],
    }


def business_state():
    with store.transaction() as s:
        a = store.account(s, settings.demo_user_id)
        result = {key: copy.deepcopy(getattr(a, key)) for key in (
            "positions", "cash", "answers", "holdings_version", "profile_version", "portfolio_version",
            "target", "proposal_id", "ledger", "generation", "widget_order",
        )}
        result["runs"] = [r.id for r in s.scalars(select(store.Run))]
        result["messages"] = [r.id for r in s.scalars(select(store.Message))]
        return result


def fake_services(monkeypatch, during=None, fail=False):
    from riskdesk import analysis_window

    calls, delegates, snapshots = [], [], {}

    async def mcp(tool, arguments, user_id, agent, emit):
        calls.append(arguments)
        await emit("tool_started", {"tool": tool})
        if during:
            during()
        if fail:
            raise ValueError("private upstream response")
        start, end = date.fromisoformat(arguments["start"]), date.fromisoformat(arguments["end"])
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        dates = [d.isoformat() for d in days if d.weekday() < 5]
        x = np.arange(len(dates))
        prices = {symbol: (100 * np.exp(.0002 * x + .07 * np.sin(x / (13 + i)))).tolist()
                  for i, symbol in enumerate(arguments["symbols"])}
        snapshot = f"synthetic-{arguments['start']}"
        result = {"dates": dates, "prices": prices, "latest_prices": {s: p[-1] for s, p in prices.items()},
                  "source": "Synthetic test fixture", "snapshot_id": snapshot, "data_as_of": dates[-1],
                  "equity_session_dates": dates, "coverage": {"requested_start": arguments["start"],
                  "requested_end": arguments["end"]}, "cache_hit": True, "delivery_source": "cache"}
        snapshots[snapshot] = result
        await emit("tool_completed", {"tool": tool, "cache_hit": True, "delivery_source": "cache"})
        return result

    async def delegate(role, payload, emit):
        delegates.append(copy.deepcopy(payload))
        assert role == "quant"
        await emit("agent_status", {"agent": "quant", "status": "working"})
        return analyze_market(snapshots[payload["snapshot_id"]], payload["weights"],
                              payload["profile"], payload["metadata"])

    monkeypatch.setattr(analysis_window, "call_mcp", mcp)
    monkeypatch.setattr(analysis_window, "delegate", delegate)
    return calls, delegates


def test_default_window_read_does_not_create_preferences(database):
    assert store.dashboard(settings.demo_user_id)["analysis_window"] == {"years": 3, "version": 0}
    with store.transaction() as s:
        assert s.scalars(select(store.AnalysisWindowPreference)).all() == []


def test_calendar_year_window_clamps_leap_day():
    from riskdesk.analysis_window import window_dates

    assert window_dates(1, date(2024, 2, 29)) == (date(2023, 2, 28), date(2024, 2, 29))
    assert window_dates(5, date(2026, 12, 7)) == (date(2021, 12, 7), date(2026, 12, 7))


async def test_true_recomputation_preserves_allocations_and_provenance(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    before = business_state()
    calls, delegates = fake_services(monkeypatch)
    one = await change_window(settings.demo_user_id, 1, **inputs())
    five = await change_window(settings.demo_user_id, 5, **inputs())
    assert five["analysis_window"] == {"years": 5, "version": 2}
    assert business_state() == before
    assert len(calls) == 2 and len(delegates) == 4
    for state in ("actual", "target"):
        a = next(x for x in one["artifacts"] if x["widget_id"] == "performance" and x["portfolio_state"] == state)
        b = next(x for x in five["artifacts"] if x["widget_id"] == "performance" and x["portfolio_state"] == state)
        assert len(b["data"]["dates"]) > len(a["data"]["dates"]) * 4
        assert b["data"]["performance"] != a["data"]["performance"]
        assert b["analysis_weights"] == a["analysis_weights"]
        assert b["id"] != a["id"] and b["snapshot_id"] != a["snapshot_id"]
        assert store.read_artifact(settings.demo_user_id, a["id"]) == a
    assert all(x["analysis_window"]["years"] == 5 for x in five["artifacts"] if x["widget_id"] != "allocation")
    assert {x["widget_id"] for x in five["artifacts"] if x["portfolio_state"] == "target"} == {
        "performance", "scenario", "risk", "drawdown", "correlation"}
    with store.transaction() as s:
        audit = s.scalars(select(store.Version).where(store.Version.kind == "analysis_window")).all()
        assert len(audit) == 2 and all(a.payload["status"] == "completed" for a in audit)


async def test_failed_lookup_keeps_previous_window_and_graphs(database, monkeypatch):
    from riskdesk import analysis_window

    fake_services(monkeypatch)
    await analysis_window.change_window(settings.demo_user_id, 1, **inputs())
    before = store.dashboard(settings.demo_user_id)
    fake_services(monkeypatch, fail=True)
    with pytest.raises(analysis_window.AnalysisWindowUnavailable):
        await analysis_window.change_window(settings.demo_user_id, 5, **inputs())
    after = store.dashboard(settings.demo_user_id)
    assert after["analysis_window"] == before["analysis_window"] and after["artifacts"] == before["artifacts"]


async def test_holdings_edit_during_lookup_discards_results(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    expected = inputs()
    fake_services(monkeypatch, during=lambda: store.set_holdings(settings.demo_user_id, [{"symbol": "AAPL", "quantity": 10}], 1000))
    with pytest.raises(ValueError, match="changed"):
        await change_window(settings.demo_user_id, 1, **expected)
    assert store.dashboard(settings.demo_user_id)["analysis_window"] == {"years": 3, "version": 0}


def test_endpoint_is_strict_authenticated_and_csrf_protected(database, monkeypatch):
    fake_services(monkeypatch)
    with store.transaction() as s:
        s.add(store.LoginSession(id=hashlib.sha256(b"window-session").hexdigest(), user_id=settings.demo_user_id,
                                 csrf="csrf", expires=time.time() + 300))
    body = {"years": 1, **inputs()}
    with TestClient(app) as client:
        assert client.post("/api/analysis/window", json=body).status_code == 401
        client.cookies.set("riskdesk_session", "window-session")
        assert client.post("/api/analysis/window", json=body).status_code == 403
        client.headers["X-CSRF-Token"] = "csrf"
        for invalid in (True, "1", 2, 1.0):
            assert client.post("/api/analysis/window", json={**body, "years": invalid}).status_code == 422
        assert client.post("/api/analysis/window", json={**body, "user_id": "other"}).status_code == 422
        assert client.post("/api/analysis/window", json=body).status_code == 200
        assert client.post("/api/analysis/window", json={**body, "years": 5}).status_code == 409


def create_proposal():
    uid = settings.demo_user_id
    store.create_run(uid, {"question": "Test proposal"})
    run = store.claim_run("test-worker")
    weights = {symbol: .2 for symbol in ("AAPL", "MSFT", "NVDA", "JNJ", "JPM")}
    store.complete_run(run["id"], run["lease_token"], {"proposal": {"weights": weights}, "artifacts": []})
    return store.dashboard(uid)["proposal"]


async def test_all_scopes_recompute_and_recalculated_proposal_can_be_accepted(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    proposal = create_proposal()
    before = business_state()
    calls, delegates = fake_services(monkeypatch)
    dashboard = await change_window(settings.demo_user_id, 1, **inputs())
    assert len(calls) == 1 and len(delegates) == 3
    assert {p["metadata"]["portfolio_state"] for p in delegates} == {"actual", "target", "proposal"}
    assert business_state() == before
    proposal_charts = [x for x in dashboard["artifacts"] if x["portfolio_state"] == "proposal"]
    assert all(a["analysis_weights"] == proposal["weights"] for a in proposal_charts)
    store.accept_proposal(settings.demo_user_id, proposal["id"], dashboard["profile_version"], dashboard["holdings_version"])
    accepted = store.dashboard(settings.demo_user_id)
    target_charts = [x for x in accepted["artifacts"] if x["portfolio_state"] == "target"]
    assert len(target_charts) == 5
    assert all(x["analysis_window"]["years"] == 1 and x["allocation_id"] == proposal["id"] for x in target_charts)
    assert not any(x["portfolio_state"] == "proposal" for x in accepted["artifacts"])
    store.set_holdings(settings.demo_user_id, [{"symbol": "AAPL", "quantity": 10}], 1000)
    after = store.dashboard(settings.demo_user_id)
    assert {x["id"] for x in after["artifacts"] if x["portfolio_state"] == "target"} == {x["id"] for x in target_charts}


async def test_target_uses_acceptance_profile_and_ask_ai_preserves_window(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    uid = settings.demo_user_id
    proposal = create_proposal()
    old = store.dashboard(uid)
    store.accept_proposal(uid, proposal["id"], old["profile_version"], old["holdings_version"])
    store.update_profile(uid, old["profile_version"], {"exclusions": ["AAPL"]})
    _, delegates = fake_services(monkeypatch)
    result = await change_window(uid, 5, **inputs())
    target_payload = next(p for p in delegates if p["metadata"]["portfolio_state"] == "target")
    assert target_payload["profile"]["version"] == old["profile_version"]
    assert "AAPL" not in target_payload["profile"]["summary"]["exclusions"]
    child = next(a for a in result["artifacts"] if a["portfolio_state"] == "target" and a["widget_id"] == "correlation")
    assert store.read_artifact(uid, child["id"]) == child
    store.create_run(uid, {"question": "Explain the matrix", "context_refs": [{
        "kind": "artifact", "id": child["id"], "snapshot_id": child["snapshot_id"], "revision": child["revision"]
    }]})
    claimed = store.claim_run("test-worker")
    assert claimed["analysis_window"] == {"years": 5, "version": 1}
    assert claimed["context_refs"][0]["content"]["analysis_window"] == child["analysis_window"]


async def test_late_worker_cannot_replace_new_window_or_emit_old_charts(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    uid = settings.demo_user_id
    store.create_run(uid, {"question": "Earlier review"})
    run = store.claim_run("old-worker")
    fake_services(monkeypatch)
    before = await change_window(uid, 1, **inputs())
    artifact = {"id": "old-window-artifact", "run_id": run["id"], "revision": run["revision"],
                "profile_version": run["profile"]["version"], "portfolio_state": "actual", "widget_id": "performance",
                "analysis_kind": "backtest", "data": {}, "snapshot_id": "old-snapshot"}
    store.complete_run(run["id"], run["lease_token"], {"artifacts": [artifact], "proposal": {
        "weights": {symbol: .2 for symbol in ("AAPL", "MSFT", "NVDA", "JNJ", "JPM")}
    }})
    after = store.dashboard(uid)
    assert after["artifacts"] == before["artifacts"] and after["proposal"] == before["proposal"]
    assert not any(e["type"] in {"artifact_ready", "proposal_ready"} for e in store.get_events(uid, run["id"]))


@pytest.mark.parametrize("change", ["profile", "target", "generation", "window", "proposal"])
async def test_concurrent_changes_fence_commit(database, monkeypatch, change):
    from riskdesk.analysis_window import change_window

    def mutate():
        with store.transaction() as s:
            a = store.account(s, settings.demo_user_id, True)
            if change == "profile":
                a.profile_version += 1
            elif change == "target":
                a.portfolio_version += 1
            elif change == "generation":
                a.generation += 1
            elif change == "proposal":
                a.proposal_id = "new-proposal"
            else:
                s.add(store.AnalysisWindowPreference(user_id=a.id, years=5, version=1))

    expected = inputs()
    fake_services(monkeypatch, during=mutate)
    with pytest.raises(ValueError, match="Workspace changed"):
        await change_window(settings.demo_user_id, 1, **expected)
    with store.transaction() as s:
        assert store.account(s, settings.demo_user_id).artifact_ids == []


async def test_empty_account_saves_preference_without_services_or_cross_user_changes(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    uid = "empty-owner"
    store.ensure_account(uid, "empty@example.test", "Empty")
    calls, delegates = fake_services(monkeypatch)
    result = await change_window(uid, 5, 0, 0, 0, 0)
    assert result["analysis_window"] == {"years": 5, "version": 1}
    assert result["artifacts"] == [] and not calls and not delegates
    assert store.dashboard(settings.demo_user_id)["analysis_window"] == {"years": 3, "version": 0}


async def test_missing_valuation_uses_quotes_without_saving_holdings_prices(database, monkeypatch):
    from riskdesk.analysis_window import change_window

    uid = settings.demo_user_id
    store.set_holdings(uid, [{"symbol": "AAPL", "quantity": 10}], 1000)
    before = business_state()
    _, delegates = fake_services(monkeypatch)
    await change_window(uid, 1, **inputs())
    assert business_state() == before
    assert next(p for p in delegates if p["metadata"]["portfolio_state"] == "actual")["weights"] == {"AAPL": 1}


async def test_second_scope_failure_is_atomic_and_reset_restores_default(database, monkeypatch):
    from riskdesk import analysis_window

    fake_services(monkeypatch)
    await analysis_window.change_window(settings.demo_user_id, 1, **inputs())
    before = store.dashboard(settings.demo_user_id)
    original = analysis_window.delegate

    async def fail_target(role, payload, emit):
        if payload["metadata"]["portfolio_state"] == "target":
            raise ValueError("Synthetic Quant failure")
        return await original(role, payload, emit)

    monkeypatch.setattr(analysis_window, "delegate", fail_target)
    with pytest.raises(analysis_window.AnalysisWindowUnavailable):
        await analysis_window.change_window(settings.demo_user_id, 5, **inputs())
    assert store.dashboard(settings.demo_user_id)["artifacts"] == before["artifacts"]
    assert store.dashboard(settings.demo_user_id)["analysis_window"] == before["analysis_window"]
    store.seed_demo(reset=True)
    reset = store.dashboard(settings.demo_user_id)
    assert reset["analysis_window"] == {"years": 3, "version": 2}
    assert not any(a["widget_id"] != "allocation" for a in reset["artifacts"])
