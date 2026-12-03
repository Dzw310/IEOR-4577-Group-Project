from datetime import datetime, timezone
from riskdesk.notices import portfolio_notices


def test_drift_compares_invested_weights_without_inventing_a_cash_target():
    profile = {"complete": True, "summary": {"material_deviation_alerts": True, "deviation_threshold": 0.05}}
    holdings = [{"symbol": "AAPL", "value": 40, "data_as_of": "2026-12-01"},
                {"symbol": "MSFT", "value": 60, "data_as_of": "2026-12-01"}]
    kwargs = dict(
        profile=profile,
        holdings=holdings,
        cash=400,
        target={"weights": {"AAPL": 0.4, "MSFT": 0.6}},
        anchor="2026-12-01T00:00:00+00:00",
        now=datetime(2026, 12, 2, tzinfo=timezone.utc),
    )
    assert portfolio_notices(**kwargs) == []
    kwargs["target"] = {"weights": {"AAPL": 0.6, "MSFT": 0.4}}
    notice = portfolio_notices(**kwargs)[0]
    assert notice["kind"] == "allocation_drift"
    assert abs(notice["max_drift"] - 0.2) < 1e-8
    assert notice["symbols"] == ["AAPL", "MSFT"]
    assert notice["basis"] == "invested_assets_excluding_cash"
    profile["summary"]["material_deviation_alerts"] = False
    assert portfolio_notices(**kwargs) == []
    profile["summary"]["material_deviation_alerts"] = True
    holdings[0]["value"] = None
    assert portfolio_notices(**kwargs) == []
    holdings[0]["value"] = 0
    holdings[1]["value"] = 0
    assert portfolio_notices(**kwargs) == []


def test_review_cadence_uses_calendar_months_and_completed_analysis_time():
    profile = {"complete": True, "summary": {"review_cadence": "monthly"}}
    kwargs = dict(
        profile=profile,
        holdings=[],
        cash=100,
        target=None,
        anchor="2026-01-31T12:00:00+00:00",
        now=datetime(2026, 2, 28, 12, tzinfo=timezone.utc),
    )
    assert portfolio_notices(**kwargs)[0]["due_at"] == "2026-02-28"
    kwargs["last_review_at"] = datetime(2026, 2, 1, tzinfo=timezone.utc)
    assert portfolio_notices(**kwargs) == []
    profile["summary"]["review_cadence"] = "quarterly"
    kwargs["last_review_at"] = None
    assert portfolio_notices(**kwargs) == []
    kwargs["now"] = datetime(2026, 4, 30, 12, tzinfo=timezone.utc)
    assert portfolio_notices(**kwargs)[0]["due_at"] == "2026-04-30"
    profile["complete"] = False
    assert portfolio_notices(**kwargs) == []
