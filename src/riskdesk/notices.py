"""On-visit portfolio reminders; no external notifications or model calls."""

from calendar import monthrange
from datetime import datetime, timezone
import math


def invested_allocation(holdings):
    """Targets describe invested assets; cash has no implied target weight."""
    values = [h.get("value") for h in holdings]
    if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in values):
        return None
    total = sum(values)
    return {h["symbol"]: h["value"] / total for h in holdings} if total > 0 else None


def portfolio_notices(*, profile, holdings, cash, target, anchor, last_review_at=None, now=None):
    now = now or datetime.now(timezone.utc)
    policy = profile.get("summary", {})
    notices = []
    actual = invested_allocation(holdings)
    if policy.get("material_deviation_alerts") is True and target and actual:
        weights = target["weights"]
        changes = [
            {
                "symbol": symbol,
                "actual": actual.get(symbol, 0),
                "target": weights.get(symbol, 0),
                "drift": abs(actual.get(symbol, 0) - weights.get(symbol, 0)),
            }
            for symbol in sorted(set(actual) | set(weights))
        ]
        threshold = policy.get("deviation_threshold", 0.05)
        changed = [c for c in changes if c["drift"] > 1e-8 and c["drift"] + 1e-8 >= threshold]
        if changed:
            maximum = max(c["drift"] for c in changed)
            dates = [h["data_as_of"] for h in holdings if h.get("data_as_of")]
            notices.append(
                {
                    "id": "allocation-drift",
                    "kind": "allocation_drift",
                    "basis": "invested_assets_excluding_cash",
                    "title": f"Allocation drift · {maximum * 100:.1f} pp",
                    "max_drift": maximum,
                    "symbols": [c["symbol"] for c in changed],
                    "changes": changed,
                    "data_as_of": min(dates) if dates else None,
                }
            )
    cadence = policy.get("review_cadence")
    if profile.get("complete") and cadence in {"monthly", "quarterly"}:
        previous = last_review_at or datetime.fromisoformat(anchor)
        if previous.tzinfo is None:
            previous = previous.replace(tzinfo=timezone.utc)
        month_index = previous.year * 12 + previous.month - 1 + (1 if cadence == "monthly" else 3)
        year, month_zero = divmod(month_index, 12)
        month = month_zero + 1
        due = previous.replace(year=year, month=month, day=min(previous.day, monthrange(year, month)[1]))
        if now >= due:
            notices.append(
                {
                    "id": "review-due",
                    "kind": "review_due",
                    "title": "Review due",
                    "due_at": due.date().isoformat(),
                }
            )
    return notices
