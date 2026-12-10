import pytest
import numpy as np
from riskdesk.quant import analyze_market, validate_weights


def test_constraints_reject_nonfinite_leverage_crypto_and_exclusions():
    profile = {"summary": {"crypto_inclusion": False, "exclusions": ["NVDA"], "max_asset_weight": 1}}
    for weights in [{"AAPL": float("nan")}, {"AAPL": 1.2, "MSFT": -0.2}, {"BTC-USD": 1}, {"NVDA": 1}]:
        with pytest.raises(ValueError):
            validate_weights(weights, profile)
    assert validate_weights({"AAPL": 0.5, "MSFT": 0.5}, profile) == {"AAPL": 0.5, "MSFT": 0.5}


def test_known_return_and_scenario_are_reproducible():
    prices = (100 * np.power(1.001, np.arange(81))).tolist()
    market = {
        "dates": np.busday_offset("2025-01-01", np.arange(81)).astype(str).tolist(),
        "prices": {"AAPL": prices},
        "snapshot_id": "test-snapshot",
        "data_as_of": "2025-03-22",
        "source": "test",
    }
    profile = {"summary": {"crypto_inclusion": False, "max_asset_weight": 1}}
    metadata = {
        "run_id": "run",
        "revision": 1,
        "profile_version": 1,
        "portfolio_version": 1,
        "portfolio_state": "proposal",
    }
    a = analyze_market(market, {"AAPL": 1}, profile, metadata)
    b = analyze_market(market, {"AAPL": 1}, profile, metadata)
    assert a == b
    assert a["metrics"]["total_return"] == pytest.approx(1.001**80 - 1)
    assert a["metrics"]["max_drawdown"] == 0
    assert a["metrics"]["annualized_return"] == pytest.approx(1.001**252 - 1)
    assert a["metrics"]["beta"] is None
    assert a["metrics"]["sharpe_ratio"] is None
    assert a["metrics"]["sortino_ratio"] is None
    assert a["artifacts"][2]["data"]["correlation"] == {
        "symbols": ["AAPL"], "values": [[None]], "observations": 80,
    }
    assert {x["snapshot_id"] for x in a["artifacts"]} == {"test-snapshot"}
    assert any(x["analysis_kind"] == "scenario" for x in a["artifacts"])
    broken = {**market, "prices": {"AAPL": [None] * 81}}
    with pytest.raises(ValueError):
        analyze_market(broken, {"AAPL": 1}, profile, metadata)


def test_actual_holdings_can_violate_new_preferences():
    dates = np.busday_offset("2025-01-01", np.arange(81)).astype(str).tolist()
    market = {
        "dates": dates,
        "prices": {"AAPL": np.linspace(100, 110, 81).tolist()},
        "snapshot_id": "actual",
        "data_as_of": dates[-1],
        "source": "test",
    }
    result = analyze_market(
        market,
        {"AAPL": 1},
        {"summary": {"exclusions": ["AAPL"]}},
        {
            "run_id": "actual",
            "revision": 1,
            "profile_version": 2,
            "portfolio_version": 1,
            "portfolio_state": "actual",
        },
    )
    assert any("excluded" in warning for warning in result["warnings"])
    assert all(artifact["status"] == "ready" for artifact in result["artifacts"])
    assert all(
        "Invested assets only; cash excluded" in artifact["method"]["assumptions"]
        for artifact in result["artifacts"]
    )


def test_every_supported_actual_asset_can_be_analyzed():
    from riskdesk.profiles import asset_catalog

    symbols = [asset["symbol"] for asset in asset_catalog()]
    weights = {symbol: 1 / len(symbols) for symbol in symbols}
    dates = np.busday_offset("2025-01-01", np.arange(81)).astype(str).tolist()
    result = analyze_market(
        {
            "dates": dates,
            "prices": {s: np.linspace(100, 110, 81).tolist() for s in symbols},
            "equity_session_dates": dates,
            "snapshot_id": "complete-catalog",
            "source": "test",
        },
        weights,
        {"summary": {"crypto_inclusion": False}},
        {"portfolio_state": "actual"},
    )
    assert len(result["artifacts"]) == 3
    assert result["metrics"]["total_return"] == pytest.approx(0.1)


def test_hedged_variance_shares_and_rebalanced_return_have_closed_form():
    # Two perfectly opposing return series give exact variance shares 8/7 and -1/7.
    moves = np.tile([0.01, -0.01], 40)
    dates = np.busday_offset("2025-01-01", np.arange(81)).astype(str).tolist()
    market = {
        "dates": dates,
        "prices": {
            "AAPL": (100 * np.r_[1, np.cumprod(1 + moves)]).tolist(),
            "MSFT": (100 * np.r_[1, np.cumprod(1 - moves / 2)]).tolist(),
            "SPY": (100 * np.r_[1, np.cumprod(1 + moves)]).tolist(),
        },
        "equity_session_dates": dates,
        "snapshot_id": "closed-form-hedge",
    }
    result = analyze_market(
        market,
        {"AAPL": 0.8, "MSFT": 0.2},
        {"summary": {"max_asset_weight": 1}},
        {"portfolio_state": "proposal"},
    )
    final_growth = (1 - 0.007**2) ** 40
    assert result["metrics"]["total_return"] == pytest.approx(final_growth - 1)
    assert result["metrics"]["annualized_volatility"] == pytest.approx(
        0.007 * np.sqrt(80 / 79) * np.sqrt(252)
    )
    assert result["metrics"]["max_drawdown"] == pytest.approx(final_growth / 1.007 - 1)
    performance = result["artifacts"][0]["data"]["performance"]
    assert performance["annualized_return"] == pytest.approx(final_growth ** (252 / 80) - 1)
    assert performance["sharpe_ratio"] == pytest.approx(0)
    assert performance["sortino_ratio"] == pytest.approx(0)
    assert performance["beta"] == pytest.approx(0.7)
    assert result["artifacts"][2]["data"]["correlation"] == {
        "symbols": ["AAPL", "MSFT"],
        "values": [[1.0, -1.0], [-1.0, 1.0]],
        "observations": 80,
    }
    risk = result["artifacts"][2]["data"]["rows"]
    assert [row["actual"] for row in risk] == pytest.approx([8 / 7, -1 / 7])
    scenario = result["artifacts"][1]["data"]
    bands = scenario["series"][1:]
    assert scenario["historical_count"] == 81
    assert all(series["values"][:80] == [None] * 80 for series in bands)
    assert all(series["values"][80] == pytest.approx(final_growth * 100) for series in bands)
    assert all(low <= middle <= high for low, middle, high in zip(
        *(series["values"][81:] for series in bands)
    ))


def test_missing_internal_session_is_not_presented_as_a_daily_return():
    dates = np.busday_offset("2025-01-01", np.arange(81)).astype(str).tolist()
    prices = np.linspace(100, 120, 81).tolist()
    prices[40] = None
    with pytest.raises(ValueError, match="Incomplete common-session prices"):
        analyze_market(
            {"dates": dates, "prices": {"AAPL": prices}, "equity_session_dates": dates,
             "snapshot_id": "missing-middle"},
            {"AAPL": 1},
            {"summary": {"max_asset_weight": 1}},
            {"portfolio_state": "proposal"},
        )
