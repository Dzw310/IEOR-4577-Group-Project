"""Deterministic, versioned numerical artifacts; no model-generated price points."""

from datetime import date, timedelta
import hashlib
import json
import math
import numpy as np
from riskdesk.profiles import asset_catalog


def validate_weights(weights: dict, profile: dict) -> dict:
    policy = profile.get("summary", profile)
    catalog = {a["symbol"]: a for a in asset_catalog()}
    if not weights or len(weights) > len(catalog):
        raise ValueError(f"Provide between 1 and {len(catalog)} supported allocations.")
    for symbol, value in weights.items():
        if symbol not in catalog or type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Allocations must use supported assets and finite, nonnegative weights.")
    if not math.isclose(sum(weights.values()), 1, abs_tol=1e-6):
        raise ValueError("Allocation weights must sum to 100%.")
    exclusions = set(policy.get("exclusions") or [])
    if any(w > 0 and s in exclusions for s, w in weights.items()):
        raise ValueError("The allocation includes an excluded asset.")
    crypto = {s: w for s, w in weights.items() if catalog[s]["asset_class"] == "crypto" and w > 0}
    if crypto and policy.get("crypto_inclusion") is not True:
        raise ValueError("Cryptocurrency requires explicit opt-in.")
    if sum(crypto.values()) > float(policy.get("max_crypto_weight") or 0) + 1e-8:
        raise ValueError("The allocation exceeds the confirmed cryptocurrency limit.")
    permitted_crypto = policy.get("crypto_assets")
    if crypto and permitted_crypto is not None and set(crypto) - set(permitted_crypto):
        raise ValueError("The allocation includes a cryptocurrency outside your preferences.")
    cap = float(policy.get("max_asset_weight") or 0.25)
    if any(w > cap + 1e-8 for w in weights.values()):
        raise ValueError(f"An allocation exceeds the {cap:.0%} single-asset policy limit.")
    return {s: float(w) for s, w in sorted(weights.items()) if w > 0}


def benchmark_index(market: dict, symbol: str, dates: list[str]) -> list[float | None]:
    prices = dict(zip(market["dates"], market["prices"].get(symbol, [])))
    aligned = [prices.get(day) for day in dates]
    valid = [price if price is not None and math.isfinite(price) and price > 0 else None for price in aligned]
    base = valid[0] if valid else None
    if base is None or sum(price is not None for price in valid) < 2:
        raise ValueError(
            f"{symbol} needs a closing price on the backtest start date and at least one later date."
        )
    return [round(price / base * 100, 6) if price is not None else None for price in valid]


RETURN_STD_FLOOR = 1e-12


def benchmark_beta(market: dict, dates: list[str], growth: np.ndarray) -> float | None:
    """Compare portfolio and SPY moves over matching equity-session intervals."""
    benchmark_prices = market.get("prices", {}).get("SPY", [])
    if len(benchmark_prices) != len(market["dates"]):
        return None
    prices_by_date = dict(zip(market["dates"], benchmark_prices))
    sessions = set(market.get("equity_session_dates") or [])
    equity = np.array([
        day in sessions if sessions else date.fromisoformat(day[:10]).weekday() < 5
        for day in dates
    ])
    prices = np.array([prices_by_date[day] for day in dates], dtype=float)[equity]
    portfolio = growth[equity]
    valid = np.isfinite(prices) & (prices > 0)
    pairs = valid[1:] & valid[:-1]
    if pairs.sum() < 60:
        return None
    benchmark_returns = prices[1:][pairs] / prices[:-1][pairs] - 1
    if np.std(benchmark_returns, ddof=1) <= RETURN_STD_FLOOR:
        return None
    paired_returns = portfolio[1:][pairs] / portfolio[:-1][pairs] - 1
    covariance = np.cov(paired_returns, benchmark_returns, ddof=1)
    return float(covariance[0, 1] / covariance[1, 1])


def asset_correlation(symbols: list[str], returns: np.ndarray) -> dict:
    centered = returns - returns.mean(axis=0)
    scales = np.linalg.norm(centered, axis=0)
    valid = scales > RETURN_STD_FLOOR * math.sqrt(len(returns) - 1)
    normalized = np.divide(centered, scales, where=valid, out=np.zeros_like(centered))
    coefficients = np.clip(normalized.T @ normalized, -1, 1)
    return {
        "symbols": symbols,
        "values": [
            [round(float(value), 8) if valid[i] and valid[j] else None for j, value in enumerate(row)]
            for i, row in enumerate(coefficients)
        ],
        "observations": len(returns),
    }


def analyze_market(market: dict, weights: dict, profile: dict, metadata: dict) -> dict:
    constraint_warnings = []
    if metadata.get("portfolio_state") == "actual":
        try:
            validate_weights(weights, profile)
        except ValueError as exc:
            constraint_warnings.append("Current holdings: " + str(exc))
        weights = validate_weights(
            weights, {"summary": {"crypto_inclusion": True, "max_crypto_weight": 1, "max_asset_weight": 1}}
        )
    else:
        weights = validate_weights(weights, profile)
    symbols = list(weights)
    dates = market.get("dates", [])
    if len(dates) != len(set(dates)) or dates != sorted(dates):
        raise ValueError("Market dates must be unique and ordered.")
    arrays = []
    for symbol in symbols:
        raw = market.get("prices", {}).get(symbol)
        if raw is None or len(raw) != len(dates):
            raise ValueError(f"Missing price coverage for {symbol}.")
        arrays.append([float(x) if x is not None else np.nan for x in raw])
    if not dates:
        raise ValueError("No market observations available.")
    matrix = np.array(arrays, dtype=float).T
    catalog = {a["symbol"]: a for a in asset_catalog()}
    all_crypto = all(catalog[s]["asset_class"] == "crypto" for s in symbols)
    sessions = set(market.get("equity_session_dates") or [])
    calendar = np.array(
        [
            all_crypto or (d in sessions if sessions else date.fromisoformat(d[:10]).weekday() < 5)
            for d in dates
        ]
    )
    valid = np.all(np.isfinite(matrix) & (matrix > 0), axis=1) & calendar
    available = int(valid.sum())
    requested = int(calendar.sum())
    if available < 61 or available < requested * 0.8:
        raise ValueError("At least 60 daily returns with 80% common-session coverage are required.")
    values = matrix[valid]
    aligned_dates = [d for d, keep in zip(dates, valid) if keep]
    asset_returns = values[1:] / values[:-1] - 1
    # Reject a missing internal trading session rather than treating a multi-day move as one day.
    internal_missing = [
        i
        for i in range(np.flatnonzero(valid)[0], np.flatnonzero(valid)[-1] + 1)
        if calendar[i] and not valid[i]
    ]
    if internal_missing:
        raise ValueError("Incomplete common-session prices; refresh or narrow the date range.")
    portfolio_returns = asset_returns @ np.array(list(weights.values()))
    growth = np.concatenate([[1.0], np.cumprod(1 + portfolio_returns)])
    annual_sessions = 365 if all_crypto else 252
    annual_scale = math.sqrt(annual_sessions)
    daily_mean = float(portfolio_returns.mean())
    daily_volatility = float(np.std(portfolio_returns, ddof=1))
    downside = float(np.sqrt(np.mean(np.minimum(portfolio_returns, 0) ** 2)))
    drawdown = growth / np.maximum.accumulate(growth) - 1
    performance = {
        "annualized_return": float(growth[-1] ** (annual_sessions / len(portfolio_returns)) - 1),
        "annualized_volatility": daily_volatility * annual_scale,
        "sharpe_ratio": daily_mean * annual_scale / daily_volatility if daily_volatility > RETURN_STD_FLOOR else None,
        "max_drawdown": float(drawdown.min()),
        "beta": benchmark_beta(market, aligned_dates, growth),
        "sortino_ratio": daily_mean * annual_scale / downside if downside > RETURN_STD_FLOOR else None,
    }
    warnings = constraint_warnings
    if available < requested:
        warnings.append(f"{available} of {requested} common-calendar observations available.")
    if any(catalog[s]["asset_class"] == "crypto" for s in symbols) and not all_crypto:
        warnings.append(
            "Mixed assets use common equity sessions; cryptocurrency weekend moves aggregate into the next session."
        )
    snapshot = market["snapshot_id"]
    identity = hashlib.sha256(json.dumps([snapshot, weights, metadata], sort_keys=True).encode()).hexdigest()[
        :16
    ]
    base = {
        **metadata,
        "snapshot_id": snapshot,
        "currency": "USD",
        "data_as_of": aligned_dates[-1],
        "source": market.get("source", "unknown"),
        "status": "partial" if available < requested else "ready",
    }
    assumptions = [
        "Daily rebalanced fixed weights",
        "Adjusted price returns",
        "No fees or taxes",
        f"{annual_sessions} annual sessions",
        "Hypothetical results, not account profit",
    ] + warnings
    if metadata.get("portfolio_state") == "actual":
        assumptions.append("Invested assets only; cash excluded")
    if not all_crypto and not sessions:
        assumptions.append("Weekday calendar fallback; exchange session reference unavailable")
    history = (growth * 100).round(6).tolist()
    backtest = {
        **base,
        "id": f"backtest-{identity}",
        "widget_id": "performance",
        "title": "Hypothetical backtest",
        "kind": "line",
        "analysis_kind": "backtest",
        "unit": "Index (100)",
        "method": {
            "name": "Fixed-weight daily rebalanced",
            "version": "2",
            "assumptions": assumptions + [
                "Sharpe and Sortino use a 0% annual risk-free rate and downside target",
                "Beta uses SPY over matching equity-session intervals",
            ],
        },
        "data": {
            "dates": aligned_dates,
            "performance": performance,
            "series": [{"id": "portfolio", "label": "Portfolio", "values": history}],
        },
    }
    horizon = 63
    scenario_seed = json.dumps([snapshot, weights, "bootstrap-v1"], sort_keys=True)
    rng = np.random.default_rng(int(hashlib.sha256(scenario_seed.encode()).hexdigest()[:16], 16))
    blocks = rng.integers(0, len(portfolio_returns), size=(1000, math.ceil(horizon / 5)))
    indices = (blocks[:, :, None] + np.arange(5)) % len(portfolio_returns)
    samples = portfolio_returns[indices.reshape(1000, -1)[:, :horizon]]
    paths = growth[-1] * 100 * np.cumprod(1 + samples, axis=1)
    bands = np.quantile(paths, [0.1, 0.5, 0.9], axis=0)
    future = []
    day = date.fromisoformat(aligned_dates[-1][:10])
    while len(future) < horizon:
        day += timedelta(days=1)
        if all_crypto or day.weekday() < 5:
            future.append(day.isoformat())
    scenario = {
        **base,
        "id": f"scenario-{identity}",
        "widget_id": "scenario",
        "title": "Scenario range",
        "kind": "scenario",
        "analysis_kind": "scenario",
        "unit": "Index (100)",
        "method": {
            "name": "Historical block bootstrap",
            "version": "1",
            "assumptions": [
                "1,000 paths; 5-session circular blocks; 63 future sessions",
                "10th / 50th / 90th sample percentiles, not calibrated probabilities",
                "Future session labels exclude weekends for equities; exchange holidays are not modeled",
            ]
            + assumptions,
        },
        "data": {
            "dates": aligned_dates + future,
            "historical_count": len(aligned_dates),
            "series": [
                {"id": "history", "label": "Historical index", "values": history + [None] * horizon},
                *[
                    {
                        "id": f"p{q}",
                        "label": f"{q}th sample percentile",
                        "values": [None] * (len(history) - 1) + [history[-1]] + line.round(6).tolist(),
                    }
                    for q, line in zip([10, 50, 90], bands)
                ],
            ],
        },
    }
    variance = float(np.var(portfolio_returns, ddof=1))
    contributions = np.array(list(weights.values())) * np.array(
        [np.cov(asset_returns[:, i], portfolio_returns, ddof=1)[0, 1] for i in range(len(symbols))]
    )
    contributions = contributions / variance if variance > 1e-16 else np.zeros(len(symbols))
    risk = {
        **base,
        "id": f"risk-{identity}",
        "widget_id": "risk",
        "title": "Risk contribution",
        "kind": "risk",
        "analysis_kind": "risk",
        "unit": "Variance share",
        "method": {
            "name": "Covariance contribution",
            "version": "2",
            "assumptions": assumptions + ["Pearson correlation of aligned asset returns"],
        },
        "data": {
            "rows": [{"symbol": s, "actual": round(float(v), 8)} for s, v in zip(symbols, contributions)],
            "correlation": asset_correlation(symbols, asset_returns),
        },
    }
    metrics = {
        "total_return": float(growth[-1] - 1),
        **performance,
        "observations": available,
        "annual_sessions": annual_sessions,
    }
    return {"artifacts": [backtest, scenario, risk], "metrics": metrics, "warnings": warnings}
