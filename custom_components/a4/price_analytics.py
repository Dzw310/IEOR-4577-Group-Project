"""Assignment 4: Price Analytics, a pandas tool an agent can call.

Reads daily adjusted closes from one CSV and returns risk and return metrics.
Every number is computed here, by code, with one fixed definition, so the same
question gets the same answer on every run. That is the whole point of a tool.

Four actions. The agent sees each one as a separate tool:

    risk_return_metrics     return, volatility, Sharpe, max drawdown    (given)
    compare_to_benchmark    beta, correlation, tracking error vs SPY    (TODO: you write this one)
    volatility_forecast     GARCH(1,1) volatility forecast              (needs the `arch` package)
    portfolio_metrics       the same metrics for a weighted portfolio   (given)

FOUR RULES. Each is a real failure mode, and three of them fail silently.

RULE 1  Module-level imports must be flat and at the top of the file. Langflow
        runs only the top-level `import` / `from ... import` lines, then the
        class body. An import inside `try:` or `if:` never runs, and the
        component quietly disappears from the menu.

RULE 2  Import heavy or optional packages INSIDE the method that uses them.
        `import pandas` inside `_load()` below is fine. This is also why the
        component still loads when `arch` is missing: only volatility_forecast
        needs it, and only when it is called.

RULE 3  The tool NAME the agent sees is the Output's `method`, e.g.
        `risk_return_metrics`. Not display_name, not the class name.

RULE 4  The tool DESCRIPTION is `Output(info=...)`. Langflow builds one argument
        list shared by all four actions, so each info says which inputs it
        reads. Leave info off and the action inherits the component's
        description, and the agent can no longer tell your tools apart.

Install:

    custom_components/a4/__init__.py          <- an empty file, REQUIRED
    custom_components/a4/price_analytics.py   <- this file

then `docker compose restart langflow`. Langflow loads components at startup,
so every edit to this file needs a restart.
"""

from lfx.custom import Component
from lfx.io import MessageTextInput, Output
from lfx.schema import Data

DEFAULT_CSV = "/app/workspace/a4/a4_prices.csv"
TRADING_DAYS = 252          # annualisation factor, used everywhere
MIN_DAYS = 60               # refuse windows too short to mean anything
FORECAST_DAYS = 21          # volatility_forecast horizon, about one month

_DESC_METRICS = (
    "Return and risk of ONE ticker over a date window, from daily adjusted closes. "
    "Returns: total_return, annualised_return (CAGR), annualised_volatility, "
    "sharpe_ratio, max_drawdown and its peak/trough dates. Definitions: simple daily "
    "returns; volatility = sample std of daily returns x sqrt(252); Sharpe = "
    "(mean daily return x 252) / annualised volatility, risk-free rate 0; max drawdown "
    "= worst fall from a running peak. Reads ticker, start_date, end_date. Ignores benchmark."
)

# TODO (Step 1): write this description. It is the only thing the agent reads
# to decide when to call compare_to_benchmark. Copy the shape of _DESC_METRICS:
# what it returns, the definitions, and which inputs it reads.
_DESC_BENCHMARK = (
    "Compare ONE ticker against a benchmark over a date window using daily "
    "adjusted-close returns. Returns beta (covariance of ticker and benchmark "
    "daily returns divided by benchmark variance), correlation (Pearson "
    "correlation of daily returns), and tracking_error (sample standard "
    "deviation of ticker minus benchmark daily returns times sqrt(252), "
    "annualised). Reads ticker, benchmark, start_date, end_date. "
    "Defaults benchmark to SPY. Ignores holdings."
)

_DESC_FORECAST = (
    "Forward-looking volatility for ONE ticker: fits a GARCH(1,1) model to daily "
    "returns in the window and forecasts annualised volatility over the next 21 "
    "trading days after `end_date`. Also returns the window's realised volatility for "
    "comparison and the fitted parameters. Use for 'what volatility should we "
    "expect' questions, not for past performance. Reads ticker, start_date, end_date. "
    "Ignores benchmark."
)

_DESC_PORTFOLIO = (
    "Return and risk of a PORTFOLIO of several tickers held at fixed weights "
    "(rebalanced daily) over a date window, against a benchmark (default SPY). Returns: "
    "annualised_return, annualised_volatility, sharpe_ratio, max_drawdown, beta, the "
    "benchmark's annualised return, and per holding its weight, annualised return and "
    "share of portfolio risk (risk_contribution: w_i x cov(r_i, r_p) / var(r_p), sums to 1). "
    "Same definitions as risk_return_metrics. Reads holdings, benchmark, start_date, "
    "end_date. Ignores ticker."
)


class PriceAnalytics(Component):
    display_name = "Price Analytics"
    description = "Risk and return metrics for US equities, computed with pandas from a price CSV."
    icon = "chart-line"
    name = "PriceAnalytics"

    inputs = [
        MessageTextInput(
            name="ticker",
            display_name="Ticker",
            info=("One ticker symbol, e.g. NVDA. Available: NVDA, AMD, INTC, AAPL, MSFT, SPY. "
                  "Needed by every action except portfolio_metrics."),
            tool_mode=True,
        ),
        MessageTextInput(
            name="benchmark",
            display_name="Benchmark",
            info="Benchmark ticker for compare_to_benchmark and portfolio_metrics. Defaults to SPY.",
            value="SPY",
            tool_mode=True,
        ),
        MessageTextInput(
            name="start_date",
            display_name="Start date",
            info="First date of the window, YYYY-MM-DD. Empty means the first date in the data (2016-01-04).",
            tool_mode=True,
        ),
        MessageTextInput(
            name="end_date",
            display_name="End date",
            info="Last date of the window, YYYY-MM-DD. Empty means the last date in the data (2026-11-17).",
            tool_mode=True,
        ),
        MessageTextInput(
            name="holdings",
            display_name="Holdings",
            info=("Portfolio weights as TICKER:weight pairs, e.g. 'NVDA:0.4, MSFT:0.3, SPY:0.3'. "
                  "Percentages work too; weights are scaled to sum to 1. Read only by "
                  "portfolio_metrics."),
            tool_mode=True,
        ),
        MessageTextInput(
            name="csv_path",
            display_name="Price CSV",
            info="Path INSIDE the container. ./workspace on your machine is /app/workspace.",
            value=DEFAULT_CSV,
            advanced=True,
        ),
    ]

    # The method name is the tool name; info is the tool description.
    outputs = [
        Output(display_name="Risk and return", name="risk_return_metrics",
               method="risk_return_metrics", info=_DESC_METRICS),
        Output(display_name="Compare to benchmark", name="compare_to_benchmark",
               method="compare_to_benchmark", info=_DESC_BENCHMARK),
        Output(display_name="Volatility forecast", name="volatility_forecast",
               method="volatility_forecast", info=_DESC_FORECAST),
        Output(display_name="Portfolio", name="portfolio_metrics",
               method="portfolio_metrics", info=_DESC_PORTFOLIO),
    ]

    # -- helpers ------------------------------------------------------------

    def _load(self):
        """The whole CSV as a DataFrame of prices, one column per ticker."""
        import pathlib

        import pandas as pd

        path = str(self.csv_path or DEFAULT_CSV).strip()
        if not pathlib.Path(path).exists():
            msg = (f"Price file not found at {path}. Put a4_prices.csv in workspace/a4/ "
                   "next to your docker-compose.yaml.")
            raise ValueError(msg)
        return pd.read_csv(path, index_col="date", parse_dates=True).sort_index()

    def _window(self, *tickers):
        """Prices for the given tickers between start and end, NaN rows dropped."""
        import pandas as pd

        prices = self._load()
        missing = [t for t in tickers if t not in prices.columns]
        if missing:
            msg = f"Unknown ticker(s) {missing}. Available: {', '.join(prices.columns)}."
            raise ValueError(msg)
        start = str(self.start_date or "").strip() or None
        end = str(self.end_date or "").strip() or None
        window = prices.loc[pd.Timestamp(start) if start else None:
                            pd.Timestamp(end) if end else None, list(tickers)].dropna()
        if len(window) < MIN_DAYS:
            msg = (f"Only {len(window)} trading days between {start or 'the start'} and "
                   f"{end or 'the end'}; need at least {MIN_DAYS}. Data covers "
                   f"{prices.index[0].date()} to {prices.index[-1].date()}.")
            raise ValueError(msg)
        return window

    def _ticker(self, value, default=""):
        ticker = str(value or default).strip().upper()
        if not ticker:
            msg = "This action needs `ticker`, e.g. NVDA."
            raise ValueError(msg)
        return ticker

    def _holdings(self):
        """Parse 'NVDA:0.4, MSFT:30%' into {ticker: weight}, weights summing to 1."""
        import re

        pairs = re.findall(r"([A-Za-z.]+)\s*[:=]?\s*(-?\d+(?:\.\d+)?)\s*%?",
                           str(self.holdings or ""))
        weights = {}
        for ticker, weight in pairs:
            weights[ticker.upper()] = weights.get(ticker.upper(), 0.0) + float(weight)
        total = sum(weights.values())
        if not weights or total <= 0:
            msg = "portfolio_metrics needs `holdings`, e.g. 'NVDA:0.4, MSFT:0.3, SPY:0.3'."
            raise ValueError(msg)
        return {t: w / total for t, w in weights.items()}

    @staticmethod
    def _annualised_return(price):
        days = len(price) - 1
        return float((price.iloc[-1] / price.iloc[0]) ** (TRADING_DAYS / days) - 1)

    # -- actions ------------------------------------------------------------

    def risk_return_metrics(self) -> Data:
        ticker = self._ticker(self.ticker)
        price = self._window(ticker)[ticker]
        returns = price.pct_change().dropna()

        volatility = float(returns.std() * TRADING_DAYS ** 0.5)
        drawdown = price / price.cummax() - 1
        trough = drawdown.idxmin()
        peak = price.loc[:trough].idxmax()

        result = {
            "ticker": ticker,
            "start": str(price.index[0].date()),
            "end": str(price.index[-1].date()),
            "trading_days": len(returns),
            "total_return": round(float(price.iloc[-1] / price.iloc[0] - 1), 4),
            "annualised_return": round(self._annualised_return(price), 4),
            "annualised_volatility": round(volatility, 4),
            "sharpe_ratio": round(float(returns.mean() * TRADING_DAYS) / volatility, 3),
            "max_drawdown": round(float(drawdown.min()), 4),
            "max_drawdown_peak": str(peak.date()),
            "max_drawdown_trough": str(trough.date()),
            "note": "Returns and drawdown are fractions: 0.25 means 25%.",
        }
        self.status = result
        return Data(data=result)

    def compare_to_benchmark(self) -> Data:
        ticker = self._ticker(self.ticker)
        benchmark = self._ticker(self.benchmark, "SPY")
        prices = self._window(ticker, benchmark)
        returns = prices.pct_change().dropna()
        r, b = returns[ticker], returns[benchmark]

        result = {
            "ticker": ticker,
            "benchmark": benchmark,
            "start": str(prices.index[0].date()),
            "end": str(prices.index[-1].date()),
            "beta": round(float(r.cov(b) / b.var()), 3),
            "correlation": round(float(r.corr(b)), 3),
            "tracking_error": round(
                float((r - b).std() * TRADING_DAYS ** 0.5), 4
            ),
            "note": "Tracking error is annualised; 0.25 means 25%.",
        }
        self.status = result
        return Data(data=result)

    def volatility_forecast(self) -> Data:
        # RULE 2: imported here, at call time. If `arch` is not installed the
        # component still loads; only this action fails, with a message the
        # agent can repeat to the user.
        try:
            from arch import arch_model
        except ImportError:
            msg = ("volatility_forecast needs the `arch` package, which is not installed "
                   "in this Langflow container. See Step 2 of the assignment.")
            raise ValueError(msg) from None

        ticker = self._ticker(self.ticker)
        price = self._window(ticker)[ticker]
        # Percent returns: GARCH optimisers are badly scaled on raw fractions.
        returns = price.pct_change().dropna() * 100

        fit = arch_model(returns, mean="Constant", vol="GARCH", p=1, q=1,
                         dist="normal").fit(disp="off")
        variance = fit.forecast(horizon=FORECAST_DAYS).variance.iloc[-1]   # %^2 per day
        forecast = float((variance.mean() * TRADING_DAYS) ** 0.5 / 100)
        params = fit.params

        result = {
            "ticker": ticker,
            "fitted_on": f"{price.index[0].date()} to {price.index[-1].date()}",
            "horizon_trading_days": FORECAST_DAYS,
            "forecast_annualised_volatility": round(forecast, 4),
            "realised_annualised_volatility": round(
                float(returns.std() / 100 * TRADING_DAYS ** 0.5), 4),
            "garch_alpha": round(float(params["alpha[1]"]), 4),
            "garch_beta": round(float(params["beta[1]"]), 4),
            "persistence": round(float(params["alpha[1]"] + params["beta[1]"]), 4),
            "note": "Forecast is the average daily variance over the horizon, annualised.",
        }
        self.status = result
        return Data(data=result)

    def portfolio_metrics(self) -> Data:
        weights = self._holdings()
        benchmark = self._ticker(self.benchmark, "SPY")
        tickers = list(weights)
        prices = self._window(*dict.fromkeys(tickers + [benchmark]))
        returns = prices.pct_change().dropna()
        w = [weights[t] for t in tickers]

        # Fixed weights, rebalanced daily: the portfolio's return is the weighted sum.
        port = returns[tickers].mul(w, axis=1).sum(axis=1)
        value = (1 + port).cumprod()                      # growth of $1 invested on day 0
        days = len(port)
        volatility = float(port.std() * TRADING_DAYS ** 0.5)
        bench = returns[benchmark]
        contribution = {t: float(weights[t] * returns[t].cov(port) / port.var()) for t in tickers}

        result = {
            "holdings": {t: round(weights[t], 4) for t in tickers},
            "rebalancing": "daily, back to the stated weights",
            "benchmark": benchmark,
            "start": str(prices.index[0].date()),
            "end": str(prices.index[-1].date()),
            "trading_days": days,
            "total_return": round(float(value.iloc[-1] - 1), 4),
            "annualised_return": round(float(value.iloc[-1] ** (TRADING_DAYS / days) - 1), 4),
            "annualised_volatility": round(volatility, 4),
            "sharpe_ratio": round(float(port.mean() * TRADING_DAYS) / volatility, 3),
            "max_drawdown": round(float((value / value.cummax().clip(lower=1.0) - 1).min()), 4),
            "beta": round(float(port.cov(bench) / bench.var()), 3),
            "benchmark_annualised_return": round(self._annualised_return(prices[benchmark]), 4),
            "per_holding": [
                {"ticker": t, "weight": round(weights[t], 4),
                 "annualised_return": round(self._annualised_return(prices[t]), 4),
                 "risk_contribution": round(contribution[t], 4)}
                for t in tickers],
            "note": "Returns and drawdown are fractions: 0.25 means 25%.",
        }
        self.status = result
        return Data(data=result)
