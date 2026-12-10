from copy import deepcopy

import pytest

from riskdesk import store
from riskdesk.chart_views import expand_chart_views
from riskdesk.config import settings


def parent_chart(kind="backtest", **metadata):
    return {
        "id": f"saved-{kind}",
        "widget_id": "performance" if kind == "backtest" else "risk",
        "title": "Hypothetical backtest" if kind == "backtest" else "Risk contribution",
        "kind": "line" if kind == "backtest" else "risk",
        "analysis_kind": kind,
        "snapshot_id": "saved-snapshot",
        "revision": 1,
        "portfolio_state": "actual",
        "profile_version": 1,
        "portfolio_version": 1,
        "run_id": "saved-run",
        "unit": "Index (100)" if kind == "backtest" else "Variance share",
        "currency": "USD",
        "data_as_of": "2026-01-03",
        "source": "Test snapshot",
        "status": "ready",
        "method": {"name": "Parent method", "version": "2", "assumptions": ["Hypothetical results"]},
        "data": {
            "dates": ["2026-01-01", "2026-01-02", "2026-01-03"],
            "series": [{"id": "portfolio", "label": "Portfolio", "values": [100, 80, 120]}],
        } if kind == "backtest" else {
            "rows": [{"symbol": "AAPL", "actual": .5}, {"symbol": "MSFT", "actual": .5}],
            "correlation": {"symbols": ["AAPL", "MSFT"], "values": [[1, -.25], [-.25, 1]], "observations": 80},
        },
        **metadata,
    }


def test_drawdown_uses_saved_values_and_keeps_gaps_without_mutating_parent():
    parent = parent_chart()
    parent["data"]["dates"] = [f"2026-01-{day:02}" for day in range(1, 11)]
    parent["data"]["series"][0]["values"] = [0, 100, 80, None, 120, 0, -1, 60, 150, True]
    before = deepcopy(parent)
    original, view = expand_chart_views(parent)
    assert original == parent == before
    assert view["id"] == "saved-backtest:drawdown:v1"
    assert view["source_artifact_id"] == parent["id"]
    assert view["widget_id"] == view["analysis_kind"] == "drawdown"
    assert view["kind"] == "line" and view["unit"] == "Percent"
    assert view["data"]["dates"] == parent["data"]["dates"]
    values = view["data"]["series"][0]["values"]
    assert [values[i] for i in (0, 3, 6, 9)] == [None] * 4
    assert [values[i] for i in (1, 2, 4, 5, 7, 8)] == pytest.approx([0, -.2, 0, -1, -.5, 0])
    assert view["status"] == "partial"
    for key in ("snapshot_id", "revision", "portfolio_state", "profile_version", "portfolio_version", "run_id", "source"):
        assert view[key] == parent[key]


def test_drawdown_preserves_date_alignment_and_rejects_nonfinite_points():
    parent = parent_chart()
    parent["data"]["series"][0]["values"] = [100, float("nan")]
    assert expand_chart_views(parent)[1]["data"]["series"][0]["values"] == [0, None, None]
    parent["data"]["series"][0]["values"] = [100, float("inf"), 80, 2000]
    values = expand_chart_views(parent)[1]["data"]["series"][0]["values"]
    assert len(values) == 3 and values[1] is None and values[2] == pytest.approx(-.2)


def test_correlation_view_contains_only_exact_matrix_and_independent_method():
    parent = parent_chart("risk")
    original, view = expand_chart_views(parent)
    assert original == parent
    assert view["id"] == "saved-risk:correlation:v1"
    assert view["widget_id"] == view["analysis_kind"] == view["kind"] == "correlation"
    assert view["data"] == {"correlation": parent["data"]["correlation"]}
    assert "Pearson" in view["method"]["name"]
    assert view["method"] != parent["method"]
    view["data"]["correlation"]["values"][0][1] = .99
    assert parent["data"]["correlation"]["values"][0][1] == -.25


@pytest.mark.parametrize("observations", [0, 750, 0.0, 750.0])
def test_correlation_accepts_integral_json_numbers_without_changing_saved_data(observations):
    parent = parent_chart("risk")
    parent["data"]["correlation"]["observations"] = observations
    before = deepcopy(parent)
    views = expand_chart_views(parent)
    assert len(views) == 2
    assert views[1]["data"]["correlation"] == before["data"]["correlation"]
    assert parent == before


@pytest.mark.parametrize("observations", [True, False, -1, 750.5, "750", None, float("nan"), float("inf")])
def test_correlation_rejects_invalid_observation_counts(observations):
    parent = parent_chart("risk")
    parent["data"]["correlation"]["observations"] = observations
    assert len(expand_chart_views(parent)) == 1


@pytest.mark.parametrize("kind", ["backtest", "risk", "scenario"])
def test_legacy_or_unavailable_data_does_not_invent_a_chart(kind):
    parent = parent_chart(kind, data={})
    assert expand_chart_views(parent) == [parent]


@pytest.mark.parametrize("bad", [None, {}, {"symbols": ["AAPL"], "values": [[float("nan")]], "observations": 80}])
def test_unavailable_or_invalid_correlation_is_not_invented(bad):
    parent = parent_chart("risk")
    parent["data"]["correlation"] = bad
    assert expand_chart_views(parent) == [parent]


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "sqlite:///" + str(tmp_path / "charts.db"))
    store.reset_engine()
    store.migrate()
    store.seed_demo()
    yield
    store.reset_engine()


def complete_chart_run(proposal=False, through_a2a=False):
    uid = settings.demo_user_id
    store.create_run(uid, {"question": "Test chart artifacts"})
    run = store.claim_run("test-worker")
    metadata = {
        "run_id": run["id"], "revision": run["revision"],
        "profile_version": run["profile"]["version"], "portfolio_version": run["portfolio_version"],
        "portfolio_state": "proposal" if proposal else "actual",
    }
    parents = [parent_chart(kind, **metadata) for kind in ("backtest", "risk")]
    result = {"artifacts": parents}
    if proposal:
        result["proposal"] = {"weights": {s: .2 for s in ("AAPL", "MSFT", "NVDA", "JNJ", "JPM")}}
    if through_a2a:
        from riskdesk.agent_client import data_part, part_data

        result = part_data(data_part(result))
        parents = result["artifacts"]
    store.complete_run(run["id"], run["lease_token"], result)
    return run, parents


def accepted_target():
    uid = settings.demo_user_id
    run, parents = complete_chart_run(proposal=True)
    before = store.dashboard(uid)
    store.accept_proposal(uid, before["proposal"]["id"], before["profile_version"], before["holdings_version"])
    charts = [a for a in store.dashboard(uid)["artifacts"] if a["portfolio_state"] == "target"]
    return run, parents, charts


def test_holdings_edit_preserves_fixed_target_charts_and_invalidates_other_analysis(database):
    uid = settings.demo_user_id
    _, parents, charts = accepted_target()
    target = store.dashboard(uid)["target"]
    with store.transaction() as s:
        a = store.account(s, uid, True)
        for state in ("actual", "proposal"):
            payload = {**parents[0], "id": f"obsolete-{state}", "portfolio_state": state}
            s.add(store.Artifact(id=payload["id"], user_id=uid, payload=payload))
            a.artifact_ids = [*a.artifact_ids, payload["id"]]
    store.set_holdings(uid, [{"symbol": "AAPL", "quantity": 10}], 1000)
    after = store.dashboard(uid)
    assert after["target"] == target
    assert {a["id"]: a for a in after["artifacts"] if a["portfolio_state"] == "target"} == {
        a["id"]: a for a in charts
    }
    assert all(a["portfolio_state"] == "target" or a["widget_id"] == "allocation" for a in after["artifacts"])
    with store.transaction() as s:
        assert set(store.account(s, uid).artifact_ids) == {a["id"] for a in charts if "source_artifact_id" not in a}


def test_cleared_target_links_recover_read_only_with_resolvable_independent_views(database):
    uid = settings.demo_user_id
    _, _, charts = accepted_target()
    with store.transaction() as s:
        store.account(s, uid, True).artifact_ids = []
    profile = store.get_profile(uid)
    store.update_profile(uid, profile["version"], {"review_cadence": "monthly"})
    restored = [a for a in store.dashboard(uid)["artifacts"] if a["portfolio_state"] == "target"]
    assert {a["id"]: a for a in restored} == {a["id"]: a for a in charts}
    with store.transaction() as s:
        assert store.account(s, uid).artifact_ids == []  # Dashboard recovery is a pure read.
    children = [a for a in restored if a["widget_id"] in {"drawdown", "correlation"}]
    assert len(children) == 2
    for child in children:
        assert store.read_artifact(uid, child["id"]) == child
    refs = [{"kind": "artifact", "id": a["id"], "snapshot_id": a["snapshot_id"], "revision": a["revision"]}
            for a in children]
    store.create_run(uid, {"question": "Explain these target charts", "context_refs": refs})
    claimed = store.claim_run("test-worker")
    assert [ref["content"] for ref in claimed["context_refs"]] == children


@pytest.mark.parametrize("mismatch", ["owner", "version", "run", "generation", "no_source"])
def test_target_recovery_excludes_unrelated_saved_charts(database, mismatch):
    uid = settings.demo_user_id
    _, _, charts = accepted_target()
    with store.transaction() as s:
        a = store.account(s, uid, True)
        a.artifact_ids = []
        bad = deepcopy(next(c for c in charts if "source_artifact_id" not in c))
        bad["id"] = "unrelated-target-chart"
        owner = uid
        if mismatch == "owner":
            owner = "another-user"
        elif mismatch == "version":
            bad["portfolio_version"] -= 1
        elif mismatch == "run":
            bad["run_id"] = "another-run"
        elif mismatch == "generation":
            bad["revision"] -= 1
        else:
            a.target = {k: v for k, v in a.target.items() if k != "source_run_id"}
        s.add(store.Artifact(id=bad["id"], user_id=owner, payload=bad))
    visible = [a for a in store.dashboard(uid)["artifacts"] if a["portfolio_state"] == "target"]
    if mismatch == "no_source":
        assert visible == []
    else:
        assert {a["id"] for a in visible} == {a["id"] for a in charts}


def test_new_target_replaces_recovered_old_target_charts(database):
    uid = settings.demo_user_id
    _, _, old_charts = accepted_target()
    store.create_run(uid, {"question": "Revise target"})
    run = store.claim_run("test-worker")
    chart = parent_chart(id="new-target-analysis", portfolio_state="proposal", run_id=run["id"],
                         revision=run["revision"], profile_version=run["profile"]["version"],
                         portfolio_version=run["portfolio_version"] + 1)
    store.complete_run(run["id"], run["lease_token"], {"artifacts": [chart], "proposal": {
        "weights": {s: .2 for s in ("AAPL", "MSFT", "NVDA", "JNJ", "JPM")}
    }})
    before = store.dashboard(uid)
    store.accept_proposal(uid, before["proposal"]["id"], before["profile_version"], before["holdings_version"])
    with store.transaction() as s:
        store.account(s, uid, True).artifact_ids = []
    restored = [a for a in store.dashboard(uid)["artifacts"] if a["portfolio_state"] == "target"]
    assert len(restored) == 2
    assert all(a["run_id"] == run["id"] for a in restored)
    assert not {a["id"] for a in restored} & {a["id"] for a in old_charts}


def test_late_actual_review_cannot_remove_target_or_restore_old_actual_charts(database):
    uid = settings.demo_user_id
    _, _, charts = accepted_target()
    store.create_run(uid, {"question": "Review actual holdings"})
    run = store.claim_run("test-worker")
    old_actual = parent_chart(id="late-actual", run_id=run["id"], revision=run["revision"],
                              profile_version=run["profile"]["version"])
    store.set_holdings(uid, [{"symbol": "AAPL", "quantity": 10}], 1000)
    store.complete_run(run["id"], run["lease_token"], {"artifacts": [old_actual]})
    after = store.dashboard(uid)
    assert {a["id"] for a in after["artifacts"] if a["portfolio_state"] == "target"} == {a["id"] for a in charts}
    assert not any(a["id"].startswith("late-actual") for a in after["artifacts"])


def test_a2a_numeric_roundtrip_keeps_correlation_visible_and_resolvable(database):
    uid = settings.demo_user_id
    run, parents = complete_chart_run(proposal=True, through_a2a=True)
    matrix = parents[1]["data"]["correlation"]
    assert type(matrix["observations"]) is float  # Protobuf Value represents JSON numbers as doubles.
    views = [a for a in store.dashboard(uid)["artifacts"] if a["widget_id"] == "correlation"]
    assert len(views) == 1
    view = views[0]
    assert view["portfolio_state"] == "proposal"
    assert view["data"]["correlation"] == matrix
    assert store.read_artifact(uid, view["id"]) == view
    emitted = [e["payload"]["artifact"] for e in store.get_events(uid, run["id"]) if e["type"] == "artifact_ready"]
    assert view in emitted
    ref = {"kind": "artifact", "id": view["id"], "snapshot_id": view["snapshot_id"], "revision": view["revision"]}
    store.create_run(uid, {"question": "Explain the matrix", "context_refs": [ref]})
    next_run = store.claim_run("test-worker")
    assert next_run["context_refs"][0]["content"] == view


def test_dashboard_and_sse_expand_without_rewriting_or_persisting_derived_records(database):
    uid = settings.demo_user_id
    run, parents = complete_chart_run()
    expected = [view for parent in parents for view in expand_chart_views(parent)]
    visible = store.dashboard(uid)["artifacts"]
    assert all(view in visible for view in expected)
    emitted = [e["payload"]["artifact"] for e in store.get_events(uid, run["id"]) if e["type"] == "artifact_ready"]
    assert emitted == expected
    with store.transaction() as s:
        assert store.account(s, uid).artifact_ids == [p["id"] for p in parents]
        for parent in parents:
            assert s.get(store.Artifact, parent["id"]).payload == parent
        for view in expected:
            if "source_artifact_id" in view:
                assert s.get(store.Artifact, view["id"]) is None


@pytest.mark.parametrize("kind", ["drawdown", "correlation"])
def test_selected_chart_context_matches_displayed_data_exactly(database, kind):
    from riskdesk.agent_models import analysis_references

    uid = settings.demo_user_id
    complete_chart_run()
    view = next(a for a in store.dashboard(uid)["artifacts"] if a["widget_id"] == kind)
    assert store.read_artifact(uid, view["id"]) == view
    ref = {"kind": "artifact", "id": view["id"], "snapshot_id": view["snapshot_id"], "revision": view["revision"]}
    store.create_run(uid, {"question": "Explain this chart", "context_refs": [ref]})
    run = store.claim_run("test-worker")
    assert analysis_references(run["context_refs"]) == [{"reference": ref, "content": view}]


@pytest.mark.parametrize("case", ["foreign", "snapshot", "revision", "missing", "wrong-kind", "nested", "version"])
def test_invalid_derived_references_rejected_before_messages_or_runs(database, case):
    uid = settings.demo_user_id
    complete_chart_run()
    ref = {"kind": "artifact", "id": "saved-backtest:drawdown:v1", "snapshot_id": "saved-snapshot", "revision": 1}
    if case == "foreign":
        uid = "different-owner"
        store.ensure_account(uid, "different@example.test", "Different")
    elif case == "snapshot":
        ref["snapshot_id"] = "wrong"
    elif case == "revision":
        ref["revision"] = 999
    else:
        ref["id"] = {
            "missing": "missing:drawdown:v1", "wrong-kind": "saved-risk:drawdown:v1",
            "nested": "saved-backtest:drawdown:v1:drawdown:v1", "version": "saved-backtest:drawdown:v99",
        }[case]

    def counts():
        with store.transaction() as s:
            return tuple(len(s.scalars(store.select(model)).all()) for model in (store.Message, store.Run))

    before = counts()
    with pytest.raises(ValueError, match="Content reference"):
        store.create_run(uid, {"question": "Explain", "context_refs": [ref]})
    assert counts() == before
    if case in {"foreign", "missing", "wrong-kind", "nested", "version"}:
        with pytest.raises(KeyError):
            store.read_artifact(uid, ref["id"])


def test_legacy_layout_gets_adjacent_new_cards_and_custom_order_persists(database):
    uid = settings.demo_user_id
    old = ["risk", "holdings", "performance", "allocation", "scenario"]
    with store.transaction() as s:
        store.account(s, uid).widget_order = old
    expected = ["risk", "correlation", "holdings", "performance", "drawdown", "allocation", "scenario"]
    assert store.dashboard(uid)["layout"]["widget_order"] == expected
    with store.transaction() as s:
        assert store.account(s, uid).widget_order == old
    custom = ["correlation", "holdings", "performance", "allocation", "scenario", "risk", "drawdown"]
    before = store.get_user_portfolio(uid)
    assert store.save_layout(uid, custom)["widget_order"] == custom
    assert store.dashboard(uid)["layout"]["widget_order"] == custom
    after = store.get_user_portfolio(uid)
    assert before["holdings"] == after["holdings"] and before["profile"] == after["profile"]


def test_proposal_promotion_derives_target_charts_from_new_target_identity(database):
    uid = settings.demo_user_id
    before = store.dashboard(uid)
    complete_chart_run(proposal=True)
    proposal = store.dashboard(uid)["proposal"]
    store.accept_proposal(uid, proposal["id"], before["profile_version"], before["holdings_version"])
    after = store.dashboard(uid)
    for kind in ("drawdown", "correlation"):
        view = next(a for a in after["artifacts"] if a["widget_id"] == kind)
        assert view["portfolio_state"] == "target"
        assert ":target:" in view["source_artifact_id"]
        assert view["portfolio_version"] == after["portfolio_version"]
        assert store.read_artifact(uid, view["id"]) == view
    assert after["holdings"] == before["holdings"]
