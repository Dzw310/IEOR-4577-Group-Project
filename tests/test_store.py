import pytest
from riskdesk import store
from riskdesk.config import settings


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "sqlite:///" + str(tmp_path / "test.db"))
    store.reset_engine()
    store.migrate()
    store.seed_demo()
    yield
    store.reset_engine()


def test_seed_is_idempotent_and_layout_does_not_change_profile(database):
    before = store.dashboard(settings.demo_user_id)
    store.seed_demo()
    assert store.dashboard(settings.demo_user_id)["cash"] == before["cash"]
    store.save_layout(settings.demo_user_id, ["allocation", "performance", "scenario", "risk"])
    after = store.dashboard(settings.demo_user_id)
    assert after["profile_version"] == before["profile_version"]
    assert after["holdings"] == before["holdings"]


def test_run_isolation_cancel_and_reset_fence_late_worker(database):
    uid = settings.demo_user_id
    run = store.create_run(uid, {"question": "Review my portfolio", "context_refs": [], "attachment_ids": []})
    claim = store.claim_run("worker")
    assert claim["id"] == run["run_id"]
    with pytest.raises(KeyError):
        store.get_run("another-user", run["run_id"])
    store.cancel_run(uid, claim["id"])
    assert not store.heartbeat(claim["id"], claim["lease_token"])
    with pytest.raises(store.LeaseLost):
        store.complete_run(claim["id"], claim["lease_token"], {"content": "late", "artifacts": []})
    second = store.create_run(uid, {"question": "Review again", "context_refs": [], "attachment_ids": []})
    worker = store.claim_run("worker")
    store.seed_demo(reset=True)
    assert store.get_run(uid, second["run_id"])["status"] == "cancelled"
    with pytest.raises(store.LeaseLost):
        store.checkpoint_run(worker["id"], worker["lease_token"], {"done": True})


def test_stale_proposal_rejected_and_accept_does_not_trade(database):
    uid = settings.demo_user_id
    before = store.dashboard(uid)
    run = store.create_run(uid, {"question": "Propose weights", "context_refs": [], "attachment_ids": []})
    worker = store.claim_run("worker")
    weights = {"AAPL": 0.2, "MSFT": 0.2, "NVDA": 0.2, "JNJ": 0.2, "JPM": 0.2}
    store.complete_run(
        run["run_id"],
        worker["lease_token"],
        {"content": "Proposal", "artifacts": [], "proposal": {"weights": weights, "rationale": "Test"}},
    )
    proposal = store.dashboard(uid)["proposal"]
    store.accept_proposal(uid, proposal["id"], before["profile_version"], before["holdings_version"])
    after = store.dashboard(uid)
    assert after["holdings"] == before["holdings"] and after["cash"] == before["cash"]
    with pytest.raises(ValueError):
        store.accept_proposal(uid, proposal["id"], 0, before["holdings_version"])


def test_chat_context_freezes_current_proposal_and_filters_stale_drafts(database):
    uid = settings.demo_user_id
    store.create_run(uid, {"question": "Create a proposal"})
    worker = store.claim_run("worker")
    weights = {symbol: 0.2 for symbol in ["AAPL", "MSFT", "NVDA", "JNJ", "JPM"]}
    store.complete_run(
        worker["id"],
        worker["lease_token"],
        {"content": "Proposal", "proposal": {"weights": weights}, "artifacts": []},
    )
    portfolio = store.get_user_portfolio(uid)
    assert portfolio["proposal"]["weights"] == weights
    assert portfolio["target"]["state"] == "target"
    store.create_run(uid, {"question": "Reduce NVDA in this proposal"})
    refinement = store.claim_run("worker")
    store.update_profile(uid, portfolio["profile"]["version"], {"crypto_inclusion": False})
    assert refinement["proposal"]["weights"] == weights
    assert store.get_user_portfolio(uid)["proposal"] is None
    assert refinement["profile"]["version"] < store.get_profile(uid)["version"]


def test_accept_promotes_only_matching_proposal_charts_without_editing_actual(database):
    uid = settings.demo_user_id
    before = store.dashboard(uid)
    store.create_run(uid, {"question": "Create a proposal"})
    worker = store.claim_run("worker")

    def artifact(identifier, state):
        return {
            "id": identifier,
            "widget_id": "performance",
            "portfolio_state": state,
            "run_id": worker["id"],
            "profile_version": worker["profile"]["version"],
            "revision": worker["revision"],
            "portfolio_version": worker["portfolio_version"],
            "snapshot_id": "test-snapshot",
            "data": {"series": []},
        }

    actual = artifact("actual-test-chart", "actual")
    candidate = artifact("proposal-test-chart", "proposal")
    store.complete_run(
        worker["id"],
        worker["lease_token"],
        {
            "content": "Proposal",
            "artifacts": [actual, candidate],
            "proposal": {"weights": {symbol: 0.2 for symbol in ["AAPL", "MSFT", "NVDA", "JNJ", "JPM"]}},
        },
    )
    proposal = store.dashboard(uid)["proposal"]
    store.accept_proposal(uid, proposal["id"], before["profile_version"], before["holdings_version"])
    after = store.dashboard(uid)
    assert after["holdings"] == before["holdings"]
    assert actual in after["artifacts"]
    target = next(a for a in after["artifacts"] if a["portfolio_state"] == "target")
    assert target["data"] == candidate["data"] and target["id"] != candidate["id"]
    assert target["portfolio_version"] == after["portfolio_version"]
    assert not any(a["portfolio_state"] == "proposal" for a in after["artifacts"])


def test_allocation_reference_preserves_selected_weights_and_rejects_changed_version(database):
    uid = settings.demo_user_id
    target = store.get_user_portfolio(uid)["target"]
    ref = {"kind": "allocation", "id": target["id"], "revision": target["version"]}
    store.create_run(uid, {"question": "Explain these target weights", "context_refs": [ref]})
    run = store.claim_run("worker")
    assert run["context_refs"][0]["content"] == target
    store.cancel_run(uid, run["id"])
    ref["revision"] += 1
    with pytest.raises(ValueError, match="Allocation changed"):
        store.create_run(uid, {"question": "Explain", "context_refs": [ref]})
    store.ensure_account("another-allocation-user", "another@example.test", "Another")
    ref["revision"] = target["version"]
    with pytest.raises(ValueError, match="Allocation changed"):
        store.create_run("another-allocation-user", {"question": "Explain", "context_refs": [ref]})


def test_demo_market_initialization_does_not_invent_conversation_and_rejects_stale_input(database):
    uid = settings.demo_user_id
    portfolio = store.get_user_portfolio(uid)
    result = {
        "expected_profile_version": portfolio["profile"]["version"],
        "expected_holdings_version": portfolio["holdings_version"],
        "expected_revision": portfolio["revision"],
        "artifacts": [],
        "valuation": {
            "snapshot_id": "test-live-boundary",
            "source": "Test provider",
            "data_as_of": "2026-12-02",
            "prices": {p["symbol"]: 100 for p in portfolio["holdings"]},
        },
    }
    store.publish_demo_snapshot(uid, result)
    holdings = store.dashboard(uid)["holdings"]
    assert all(p["source"] == "Demo" for p in holdings)
    assert all(p["valuation_source"] == "Test provider" for p in holdings)
    assert store.dashboard(uid)["messages"] == []
    assert store.dashboard(uid)["cash"] == portfolio["cash"]
    store.update_profile(uid, portfolio["profile"]["version"], {"crypto_inclusion": False})
    with pytest.raises(ValueError, match="changed during initialization"):
        store.publish_demo_snapshot(uid, result)
