"""Yahoo adapters with durable, explicitly dated snapshots and disposable cache."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import time
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import pandas as pd
import redis
import yfinance as yf
from curl_cffi import requests as curl_requests
from sqlalchemy import JSON, Float, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from riskdesk.config import settings


class ProviderUnavailable(ValueError):
    """No valid current response or suitable saved snapshot is available."""


class ProviderBase(DeclarativeBase):
    pass


class MarketSnapshot(ProviderBase):
    __tablename__ = "market_snapshots"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_key: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[float] = mapped_column(Float, index=True)
    payload: Mapped[dict] = mapped_column(JSON)


@lru_cache(maxsize=1)
def provider_engine():
    return create_engine(settings.database_url, pool_pre_ping=True)


def initialize_provider_tables() -> None:
    """Called by the migration command, never by ordinary API requests."""
    ProviderBase.metadata.create_all(provider_engine())


def canonical_key(kind: str, arguments: dict) -> str:
    raw = json.dumps(
        {"provider": "yahoo", "method": 1, "kind": kind, **arguments}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _redis() -> redis.Redis:
    return redis.Redis.from_url(
        settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1
    )


def _load_cache(key: str) -> dict | None:
    client = _redis()
    try:
        raw = client.get(f"market:v1:{key}")
        return json.loads(raw) if raw else None
    except (redis.RedisError, ValueError):
        return None
    finally:
        client.close()


def _save_snapshot(key: str, payload: dict, ttl: int) -> dict:
    payload = copy.deepcopy(payload)
    raw = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
    payload["snapshot_id"] = hashlib.sha256(raw.encode()).hexdigest()
    with Session(provider_engine()) as session, session.begin():
        if session.get(MarketSnapshot, payload["snapshot_id"]) is None:
            session.add(
                MarketSnapshot(
                    id=payload["snapshot_id"], request_key=key, created_at=time.time(), payload=payload
                )
            )
    client = _redis()
    try:
        client.setex(f"market:v1:{key}", ttl, json.dumps(payload, allow_nan=False))
    except redis.RedisError:
        pass
    finally:
        client.close()
    return payload


def _saved_snapshot(key: str) -> dict | None:
    with Session(provider_engine()) as session:
        row = session.scalar(
            select(MarketSnapshot)
            .where(MarketSnapshot.request_key == key)
            .order_by(MarketSnapshot.created_at.desc())
            .limit(1)
        )
        return copy.deepcopy(row.payload) if row else None


def snapshot_by_id(snapshot_id: str) -> dict:
    """Read immutable public market input for a sealed run, without refreshing it."""
    with Session(provider_engine()) as session:
        row = session.get(MarketSnapshot, snapshot_id)
        if row is None:
            raise ProviderUnavailable("The requested market snapshot is unavailable.")
        return copy.deepcopy(row.payload)


class TrackedYahooSession(curl_requests.Session):
    """Observe actual transport calls instead of inferring them from yf.download."""

    def __init__(self) -> None:
        super().__init__(impersonate="chrome")
        self.attempted = 0
        self.succeeded = 0

    def request(self, method: str, url: str, *args: Any, **kwargs: Any):
        self.attempted += 1
        response = super().request(method, url, *args, **kwargs)
        if 200 <= response.status_code < 300:
            self.succeeded += 1
        return response


def _delivery(
    payload: dict, source: str, attempted: bool = False, succeeded: bool = False, reason: str | None = None
) -> dict:
    result = copy.deepcopy(payload)
    result.update(
        delivery_source=source,
        cache_hit=source in {"cache", "library_cache", "stale_snapshot"},
        upstream_attempted=attempted,
        upstream_succeeded=succeeded,
    )
    if reason:
        result["fallback_reason"] = reason
    return result


def _validate_symbols(symbols: list[str], maximum: int = 24) -> list[str]:
    from riskdesk.profiles import asset_catalog

    catalog = {row["symbol"] for row in asset_catalog()}
    canonical = sorted(set(symbols))
    if not canonical or len(canonical) > maximum or any(s not in catalog for s in canonical):
        raise ValueError(f"Choose between 1 and {maximum} supported asset symbols.")
    return canonical


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (TypeError, ValueError):
        return None


def normalize_prices(raw: pd.DataFrame, symbols: list[str], start: str, end: str) -> dict:
    """Preserve missing observations; joint calendar decisions belong to quant."""
    if raw.empty:
        raise ProviderUnavailable("Yahoo returned no prices for this window.")
    dates = [pd.Timestamp(index).date().isoformat() for index in raw.index]
    prices: dict[str, list[float | None]] = {}
    latest: dict[str, float | None] = {}
    latest_dates: dict[str, str | None] = {}
    missing: dict[str, int] = {}
    for symbol in symbols:
        if isinstance(raw.columns, pd.MultiIndex):
            adjusted_key, close_key = ("Adj Close", symbol), ("Close", symbol)
        else:
            adjusted_key, close_key = "Adj Close", "Close"
        if adjusted_key not in raw or close_key not in raw:
            raise ProviderUnavailable(f"Adjusted and valuation prices are missing for {symbol}.")
        prices[symbol] = [_finite(v) for v in raw[adjusted_key].tolist()]
        closes = [_finite(v) for v in raw[close_key].tolist()]
        latest[symbol] = next((v for v in reversed(closes) if v is not None), None)
        latest_dates[symbol] = next(
            (day for day, value in reversed(list(zip(dates, closes))) if value is not None), None
        )
        missing[symbol] = sum(v is None for v in prices[symbol])
        if latest[symbol] is None:
            raise ProviderUnavailable(f"No valid closing price was returned for {symbol}.")
    equity_sessions = [day for day, value in zip(dates, prices.get("SPY", [])) if value is not None]
    return {
        "dates": dates,
        "prices": prices,
        "latest_prices": latest,
        "latest_prices_as_of": latest_dates,
        "equity_session_dates": equity_sessions,
        "data_as_of": max(dates),
        "currency": "USD",
        "adjustment_mode": "adjusted historical returns; latest Close for valuation",
        "coverage": {
            "status": "partial" if any(missing.values()) else "complete",
            "missing_by_symbol": missing,
            "requested_start": start,
            "requested_end": end,
            "observations": len(dates),
        },
    }


def market_prices(symbols: list[str], start: str, end: str, refresh: bool = False) -> dict:
    symbols = _validate_symbols(symbols)
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if not 60 <= (last - first).days <= 4000 or last > datetime.now(timezone.utc).date():
        raise ValueError("Choose a historical window of 60–4,000 days ending no later than today.")
    key = canonical_key("prices", {"symbols": symbols, "start": start, "end": end, "adjustment": "adj-close"})
    if not refresh and (cached := _load_cache(key)):
        return _delivery(cached, "cache")
    session = TrackedYahooSession()
    try:
        raw = yf.download(
            symbols,
            start=start,
            end=(last + timedelta(days=1)).isoformat(),
            auto_adjust=False,
            progress=False,
            threads=False,
            timeout=15,
            session=session,
            multi_level_index=True,
        )
        payload = normalize_prices(raw, symbols, start, end)
        payload.update(
            source="Yahoo Finance", provider="yahoo", fetched_at=datetime.now(timezone.utc).isoformat()
        )
        saved = _save_snapshot(key, payload, settings.market_cache_seconds)
        return _delivery(
            saved,
            "upstream" if session.attempted else "library_cache",
            session.attempted > 0,
            session.succeeded > 0,
        )
    except Exception as exc:
        previous = _saved_snapshot(key)
        if previous:
            return _delivery(
                previous,
                "stale_snapshot",
                session.attempted > 0,
                False,
                "Yahoo is unavailable; using a previously retrieved snapshot for this exact window.",
            )
        if isinstance(exc, (ProviderUnavailable, ValueError)):
            raise
        raise ProviderUnavailable(
            "Yahoo market data is temporarily unavailable. Retry the analysis."
        ) from exc
    finally:
        session.close()


def market_research(symbols: list[str], refresh: bool = False) -> dict:
    symbols = _validate_symbols(symbols, maximum=8)
    key = canonical_key(
        "research", {"symbols": symbols, "day": datetime.now(timezone.utc).date().isoformat()}
    )
    if not refresh and (cached := _load_cache(key)):
        return _delivery(cached, "cache")
    session = TrackedYahooSession()
    items: list[dict] = []
    warnings: list[str] = []
    for symbol in symbols:
        try:
            ticker = yf.Ticker(symbol, session=session)
            for entry in ticker.get_news(count=3):
                content = entry.get("content", entry)
                url = (content.get("canonicalUrl") or {}).get("url") or entry.get("link")
                if not isinstance(url, str) or not url.startswith("https://"):
                    continue
                items.append(
                    {
                        "symbol": symbol,
                        "title": str(content.get("title", ""))[:500],
                        "summary": str(content.get("summary", ""))[:1400],
                        "url": url,
                        "published_at": content.get("pubDate"),
                        "provider": (content.get("provider") or {}).get("displayName", "Yahoo Finance"),
                    }
                )
        except Exception:
            warnings.append(f"Research coverage is unavailable for {symbol}.")
    session.close()
    if not items:
        previous = _saved_snapshot(key)
        if previous:
            return _delivery(
                previous,
                "stale_snapshot",
                session.attempted > 0,
                False,
                "Yahoo research is unavailable; using the saved dated evidence.",
            )
        if warnings:
            raise ProviderUnavailable("Yahoo research evidence is temporarily unavailable for these assets.")
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "source": "Yahoo Finance",
        "provider": "yahoo",
        "items": items,
        "warnings": warnings,
        "data_as_of": now,
        "fetched_at": now,
        "coverage": {"status": "partial" if warnings or not items else "complete"},
    }
    saved = _save_snapshot(key, payload, 3600)
    return _delivery(
        saved,
        "upstream" if session.attempted else "library_cache",
        session.attempted > 0,
        session.succeeded > 0,
    )
