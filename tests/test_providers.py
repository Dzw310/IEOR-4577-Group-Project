from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from riskdesk import providers


def frame():
    return pd.DataFrame(
        {
            ("Adj Close", "AAPL"): [99.0, np.nan, 101.0],
            ("Close", "AAPL"): [100.0, np.nan, 102.0],
            ("Adj Close", "SPY"): [400.0, np.nan, 402.0],
            ("Close", "SPY"): [401.0, np.nan, 403.0],
        },
        index=pd.to_datetime(["2026-01-16", "2026-01-19", "2026-01-20"]),
    )


def test_prices_keep_missing_values_and_distinct_valuation_basis():
    result = providers.normalize_prices(frame(), ["AAPL", "SPY"], "2026-01-01", "2026-01-20")
    assert result["prices"]["AAPL"] == [99, None, 101]
    assert result["latest_prices"]["AAPL"] == 102
    assert result["equity_session_dates"] == ["2026-01-16", "2026-01-20"]
    assert result["coverage"]["missing_by_symbol"]["AAPL"] == 1


def test_cache_metadata_never_claims_new_upstream_request(monkeypatch):
    cached = {
        "snapshot_id": "cached",
        "source": "Yahoo Finance",
        "data_as_of": "2026-01-20",
        "prices": {"AAPL": [100.0]},
    }
    monkeypatch.setattr(providers, "_load_cache", lambda key: cached)
    monkeypatch.setattr(providers.yf, "download", lambda *a, **k: pytest.fail("Cache hit must not download"))
    end = date.today()
    result = providers.market_prices(["AAPL"], (end - timedelta(days=365)).isoformat(), end.isoformat())
    assert result["delivery_source"] == "cache"
    assert result["cache_hit"] is True
    assert result["upstream_attempted"] is False
    assert "delivery_source" not in cached


def test_yahoo_failure_only_uses_matching_dated_snapshot(monkeypatch):
    cached = {
        "snapshot_id": "saved",
        "source": "Yahoo Finance",
        "data_as_of": "2026-01-20",
        "prices": {"AAPL": [100.0]},
    }
    monkeypatch.setattr(providers, "_load_cache", lambda key: None)
    monkeypatch.setattr(providers, "_saved_snapshot", lambda key: cached)
    monkeypatch.setattr(
        providers.yf, "download", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("network"))
    )
    end = date.today()
    result = providers.market_prices(["AAPL"], (end - timedelta(days=365)).isoformat(), end.isoformat())
    assert result["delivery_source"] == "stale_snapshot"
    assert result["data_as_of"] == "2026-01-20"
    assert result["snapshot_id"] == "saved"
    assert "fallback_reason" in result


def test_missing_provider_and_snapshot_is_explicit_failure(monkeypatch):
    monkeypatch.setattr(providers, "_load_cache", lambda key: None)
    monkeypatch.setattr(providers, "_saved_snapshot", lambda key: None)
    monkeypatch.setattr(providers.yf, "download", lambda *a, **k: pd.DataFrame())
    end = date.today()
    with pytest.raises(providers.ProviderUnavailable, match="no prices"):
        providers.market_prices(["AAPL"], (end - timedelta(days=365)).isoformat(), end.isoformat())


def test_window_cache_key_is_order_independent_after_symbol_normalization():
    left = providers._validate_symbols(["MSFT", "AAPL", "AAPL"])
    right = providers._validate_symbols(["AAPL", "MSFT"])
    assert providers.canonical_key("prices", {"symbols": left}) == providers.canonical_key(
        "prices", {"symbols": right}
    )


def test_snapshot_persistence_survives_disposable_cache_loss(monkeypatch, tmp_path):
    monkeypatch.setattr(providers.settings, "database_url", f"sqlite:///{tmp_path / 'market.db'}")
    providers.provider_engine.cache_clear()
    providers.initialize_provider_tables()
    payload = {"source": "Yahoo Finance", "data_as_of": "2026-01-20", "prices": {"AAPL": [100.0]}}
    saved = providers._save_snapshot("request-key", payload, 60)
    assert providers.snapshot_by_id(saved["snapshot_id"])["prices"] == payload["prices"]
    assert providers._saved_snapshot("request-key")["snapshot_id"] == saved["snapshot_id"]
    assert providers._saved_snapshot("different-window") is None
    providers.provider_engine().dispose()
    providers.provider_engine.cache_clear()
