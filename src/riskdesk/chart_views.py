"""Independent chart views derived only from immutable, owned analysis records."""

from copy import deepcopy
import math


_VIEW_SUFFIXES = (":drawdown:v1", ":correlation:v1")


def derived_parent_id(identifier: str) -> str | None:
    """Recognize only this version's view addresses, never arbitrary suffixes."""
    if not isinstance(identifier, str):
        return None
    for suffix in _VIEW_SUFFIXES:
        if identifier.endswith(suffix):
            return identifier[:-len(suffix)] or None
    return None


def _finite_number(value) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _view(parent: dict, name: str, title: str, kind: str, unit: str, method: str, assumptions: list[str]) -> dict:
    view = {key: deepcopy(value) for key, value in parent.items() if key not in {"data", "method"}}
    view.update(
        id=f"{parent['id']}:{name}:v1",
        source_artifact_id=parent["id"],
        widget_id=name,
        analysis_kind=name,
        title=title,
        kind=kind,
        unit=unit,
        method={
            "name": method,
            "version": "1",
            "assumptions": assumptions + deepcopy(parent.get("method", {}).get("assumptions", [])),
        },
    )
    return view


def _drawdown(parent: dict) -> dict | None:
    data = parent.get("data", {})
    dates = data.get("dates")
    series = data.get("series")
    if not isinstance(dates, list) or not dates or not isinstance(series, list):
        return None
    portfolio = next((s for s in series if isinstance(s, dict) and s.get("id") == "portfolio"), None)
    if portfolio is None or not isinstance(portfolio.get("values"), list):
        return None
    source = portfolio["values"]
    peak = 0
    values = []
    for index in range(len(dates)):
        value = source[index] if index < len(source) else None
        if not _finite_number(value) or value < 0:
            values.append(None)
            continue
        peak = max(peak, value)
        values.append(value / peak - 1 if peak > 0 else None)
    view = _view(
        parent, "drawdown", "Drawdown", "line", "Percent", "Historical running-peak drawdown",
        [
            "Saved portfolio index divided by its running peak through each observation, minus one",
            "Missing or invalid observations remain unavailable and do not reset the previous peak",
            "Values are aligned to saved dates; extra values beyond those dates are ignored",
        ],
    )
    view["data"] = {
        "dates": deepcopy(dates),
        "series": [{"id": "portfolio", "label": "Portfolio", "values": values, "color": "#dfb982"}],
    }
    if any(value is None for value in values) or len(source) != len(dates):
        view["status"] = "partial"
    return view


def _correlation(parent: dict) -> dict | None:
    matrix = parent.get("data", {}).get("correlation")
    if not isinstance(matrix, dict):
        return None
    symbols, values = matrix.get("symbols"), matrix.get("values")
    observations = matrix.get("observations")
    if (
        not isinstance(symbols, list) or not symbols
        or not all(isinstance(symbol, str) and symbol for symbol in symbols)
        or len(set(symbols)) != len(symbols)
        or not isinstance(values, list) or len(values) != len(symbols)
        # A2A's Protobuf Value decodes integral JSON numbers as floats (e.g. 750.0).
        or not _finite_number(observations) or observations < 0 or observations != int(observations)
        or any(not isinstance(row, list) or len(row) != len(symbols) for row in values)
        or any(value is not None and (not _finite_number(value) or not -1 <= value <= 1)
               for row in values for value in row)
    ):
        return None
    view = _view(
        parent, "correlation", "Correlation matrix", "correlation", "Correlation (-1 to 1)",
        "Pearson correlation of aligned asset returns",
        ["Coefficients and observation count are read unchanged from the saved risk analysis"],
    )
    view["data"] = {"correlation": deepcopy(matrix)}
    if any(value is None for row in values for value in row):
        view["status"] = "partial"
    return view


def expand_chart_views(artifact: dict) -> list[dict]:
    """Keep the parent intact and append an independently addressable available view."""
    views = [artifact]
    if not isinstance(artifact.get("id"), str) or not isinstance(artifact.get("data"), dict):
        return views
    kind = artifact.get("analysis_kind")
    view = _drawdown(artifact) if kind == "backtest" else _correlation(artifact) if kind == "risk" else None
    if view is not None:
        views.append(view)
    return views
