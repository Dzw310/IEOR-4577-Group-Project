import { useMemo, useState, type ReactNode } from "react";
import { api } from "../api";
import type { Artifact } from "../types";
import { Empty, number, dateLabel } from "./ui";

const colors = ["#70ead4", "#7e9bea", "#d6af77", "#b3c1ce", "#ba8be6"];
type Benchmark = {
  series: NonNullable<Artifact["data"]["series"]>[number];
  source: string;
  delivery_source: string;
};

type BenchmarkOption = { symbol: string; name: string };
type BenchmarkSelection = {
  data?: Benchmark;
  pending?: boolean;
  error?: string;
};

export function BacktestChart({
  artifact,
  renderHeader,
}: {
  artifact: Artifact;
  renderHeader: (action: ReactNode) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [assets, setAssets] = useState<BenchmarkOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selections, setSelections] = useState<
    Record<string, BenchmarkSelection>
  >({});

  async function togglePicker() {
    setOpen(!open);
    if (open || assets.length || loading) return;
    setLoading(true);
    setError("");
    try {
      const result = await api<{ assets: BenchmarkOption[] }>("/assets");
      setAssets(result.assets);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load benchmarks.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function toggleBenchmark(
    symbol: string,
    color: string,
    checked: boolean,
  ) {
    function update(selection: BenchmarkSelection) {
      setSelections((previous) => ({ ...previous, [symbol]: selection }));
    }
    if (!checked) {
      update({});
      return;
    }
    update({ pending: true });
    try {
      const data = await api<Benchmark>(
        `/artifacts/${encodeURIComponent(artifact.id)}/benchmark?symbol=${encodeURIComponent(symbol)}`,
      );
      update({ data: { ...data, series: { ...data.series, color } } });
    } catch (err) {
      update({
        error:
          err instanceof Error
            ? err.message
            : "Could not load benchmark prices.",
      });
    }
  }

  const benchmarks = Object.values(selections).flatMap(({ data }) =>
    data ? [data] : [],
  );
  return (
    <>
      {renderHeader(
        <button
          type="button"
          className="button"
          aria-expanded={open}
          onClick={togglePicker}
        >
          Add benchmark
        </button>,
      )}
      {open && (
        <fieldset className="benchmark-picker">
          <legend>Benchmarks</legend>
          {loading && <span role="status">Loading benchmarks…</span>}
          {error && <span role="alert">{error}</span>}
          <div className="benchmark-options">
            {assets.map(({ symbol, name }, index) => {
              const selection = selections[symbol];
              return (
                <div key={symbol}>
                  <label>
                    <input
                      type="checkbox"
                      checked={Boolean(selection?.data || selection?.pending)}
                      disabled={selection?.pending}
                      onChange={(event) =>
                        void toggleBenchmark(
                          symbol,
                          `hsl(${(index * 137.508 + 35) % 360} 78% 70%)`,
                          event.target.checked,
                        )
                      }
                    />
                    {symbol} · {name}
                  </label>
                  {selection?.pending && (
                    <span role="status">Loading {symbol}…</span>
                  )}
                  {selection?.error && (
                    <span role="alert">
                      {symbol} · {selection.error}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </fieldset>
      )}
      {artifact.data.performance && (
        <PerformanceMetrics metrics={artifact.data.performance} />
      )}
      <LineChart
        artifact={artifact}
        benchmarks={benchmarks}
        onRemoveBenchmark={(symbol) => void toggleBenchmark(symbol, "", false)}
      />
      <PortfolioDrawdown artifact={artifact} />
    </>
  );
}

function PerformanceMetrics({
  metrics,
}: {
  metrics: NonNullable<Artifact["data"]["performance"]>;
}) {
  const items = [
    ["Annualized return", number(metrics.annualized_return, "percent")],
    ["Annualized volatility", number(metrics.annualized_volatility, "percent")],
    ["Sharpe ratio", metrics.sharpe_ratio?.toFixed(2)],
    ["Maximum drawdown", number(metrics.max_drawdown, "percent")],
    ["Beta vs. SPY", metrics.beta?.toFixed(2)],
    ["Sortino ratio", metrics.sortino_ratio?.toFixed(2)],
  ];
  return (
    <section className="performance-summary" aria-label="Portfolio performance metrics">
      <h3>Performance metrics</h3>
      <dl>
        {items.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value ?? <abbr title="Unavailable">—</abbr>}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function CorrelationMatrix({
  matrix,
}: {
  matrix: NonNullable<Artifact["data"]["correlation"]>;
}) {
  const { symbols, values, observations } = matrix;
  return (
    <section className="correlation-section" aria-label="Correlation matrix">
      <h3>Correlation matrix</h3>
      <div className="correlation-scroll" tabIndex={0} role="region" aria-label="Asset correlations">
        <table>
          <caption>Pearson · {number(observations)} return observations</caption>
          <thead>
            <tr>
              <th scope="col">Asset</th>
              {symbols.map((symbol) => <th key={symbol} scope="col">{symbol}</th>)}
            </tr>
          </thead>
          <tbody>
            {symbols.map((symbol, row) => (
              <tr key={symbol}>
                <th scope="row">{symbol}</th>
                {symbols.map((column, col) => {
                  const value = values[row][col];
                  const color = value === null ? undefined : value < 0 ? "224 160 107" : "76 211 187";
                  return (
                    <td
                      key={column}
                      style={value === null ? undefined : {
                        backgroundColor: `rgb(${color} / ${0.06 + Math.abs(value) * 0.35})`,
                      }}
                    >
                      {value === null ? <abbr title="Unavailable">—</abbr> : value.toFixed(2)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function PortfolioDrawdown({ artifact }: { artifact: Artifact }) {
  const portfolio = artifact.data.series?.find(({ id }) => id === "portfolio");
  if (!portfolio) return null;

  let peak = 0;
  const values = portfolio.values.map((value) => {
    if (value === null || !Number.isFinite(value) || value < 0) return null;
    peak = Math.max(peak, value);
    return peak > 0 ? value / peak - 1 : null;
  });
  return (
    <section className="backtest-drawdown" aria-label="Portfolio drawdown">
      <h3>Drawdown</h3>
      <LineChart
        artifact={{
          ...artifact,
          id: `${artifact.id}-drawdown`,
          title: "Portfolio drawdown",
          unit: "Percent",
          data: {
            dates: artifact.data.dates,
            series: [{ ...portfolio, values, color: "#dfb982" }],
          },
        }}
        drawdown
      />
    </section>
  );
}

export function ArtifactChart({ artifact }: { artifact: Artifact }) {
  if (artifact.kind === "allocation")
    return <AllocationChart artifact={artifact} />;
  if (artifact.kind === "risk" && artifact.data.rows)
    return (
      <>
        <AllocationChart artifact={artifact} />
        {artifact.data.correlation && <CorrelationMatrix matrix={artifact.data.correlation} />}
      </>
    );
  return <LineChart key={artifact.id} artifact={artifact} />;
}
function AllocationChart({ artifact }: { artifact: Artifact }) {
  const rows = artifact.data.rows ?? [];
  if (!rows.length) return <Empty title="No allocation data" />;
  const keys = (["actual", "target", "proposal"] as const).filter((key) =>
    rows.some((row) => typeof row[key] === "number"),
  );
  const values = rows.flatMap((row) =>
    keys
      .map((key) => row[key])
      .filter(
        (value): value is number =>
          typeof value === "number" && Number.isFinite(value),
      ),
  );
  if (!values.length) return <Empty title="Awaiting prices" />;
  const low = Math.min(0, ...values),
    high = Math.max(0.05, ...values);
  const minimum = low < 0 ? Math.floor(low / 0.05) * 0.05 : 0;
  const maximum = Math.ceil(high / 0.05) * 0.05,
    range = maximum - minimum;
  const zero = ((0 - minimum) / range) * 100;
  return (
    <div className="allocation-chart">
      <div className="chart-legend">
        {keys.map((key, i) => (
          <span key={key}>
            <i style={{ background: colors[i] }} />
            {artifact.kind === "risk" ? artifact.unit : key}
          </span>
        ))}
        <span className="bar-scale">
          {number(minimum, "percent")} — {number(maximum, "percent")}
        </span>
      </div>
      {rows.map((row) => (
        <div className="allocation-row" key={row.symbol}>
          <span className="ticker">{row.symbol}</span>
          <div className="allocation-bars">
            {keys.map((key, i) => {
              const value = row[key],
                valid = typeof value === "number" && Number.isFinite(value);
              return (
                <div className="allocation-track" key={key}>
                  {minimum < 0 && (
                    <i className="bar-zero" style={{ left: `${zero}%` }} />
                  )}
                  <span
                    style={{
                      position: "absolute",
                      left: `${valid ? Math.min(zero, ((value - minimum) / range) * 100) : zero}%`,
                      width: `${valid ? (Math.abs(value) / range) * 100 : 0}%`,
                      background: valid && value < 0 ? "#dfb982" : colors[i],
                    }}
                  />
                  <output>{valid ? number(value, "percent") : "—"}</output>
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
function LineChart({
  artifact,
  benchmarks = [],
  onRemoveBenchmark,
  drawdown = false,
}: {
  artifact: Artifact;
  benchmarks?: Benchmark[];
  onRemoveBenchmark?: (symbol: string) => void;
  drawdown?: boolean;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const { dates = [], series: artifactSeries } = artifact.data;
  const series = useMemo(
    () => [
      ...(artifactSeries ?? []),
      ...benchmarks.map(({ series }) => series),
    ],
    [artifactSeries, benchmarks],
  );
  const values = useMemo(
    () =>
      series.flatMap((s) =>
        s.values.filter((v): v is number => v !== null && Number.isFinite(v)),
      ),
    [series],
  );
  if (!dates.length || !values.length) return <Empty title="No chart data" />;
  const width = 720,
    height = 280,
    left = 52,
    right = 18,
    top = 20,
    bottom = 36;
  let min = values[0],
    max = values[0];
  for (const value of values) {
    min = Math.min(min, value);
    max = Math.max(max, value);
  }
  const pad = (max - min || Math.max(1, Math.abs(max) * 0.05)) * 0.12;
  min = drawdown ? Math.min(-0.01, min) : min - pad;
  max = drawdown ? 0 : max + pad;
  const x = (index: number) =>
    left + (index / Math.max(1, dates.length - 1)) * (width - left - right);
  const y = (v: number) =>
    top + ((max - v) / (max - min)) * (height - top - bottom);
  const ticks = Array.from(
    { length: 5 },
    (_, i) => min + ((max - min) * i) / 4,
  );
  const history = artifact.data.historical_count;
  const spansYears = dates[0].slice(0, 4) !== dates.at(-1)?.slice(0, 4);
  const tickDate = (value: string) =>
    spansYears
      ? new Intl.DateTimeFormat("en-US", {
          month: "short",
          year: "numeric",
          timeZone: "UTC",
        }).format(new Date(value))
      : dateLabel(value).replace(/, \d{4}/, "");
  const lower = series.find((s) => s.id === "p10"),
    upper = series.find((s) => s.id === "p90");
  const bandSegments: number[][] = [];
  if (lower && upper) {
    let segment: number[] = [];
    dates.forEach((_, i) => {
      if (lower.values[i] != null && upper.values[i] != null) segment.push(i);
      else if (segment.length) {
        bandSegments.push(segment);
        segment = [];
      }
    });
    if (segment.length) bandSegments.push(segment);
  }
  function path(v: (number | null)[]) {
    let started = false;
    return v
      .map((n, i) => {
        if (n === null || !Number.isFinite(n)) {
          started = false;
          return "";
        }
        const p = `${started ? "L" : "M"}${x(i).toFixed(2)},${y(n).toFixed(2)}`;
        started = true;
        return p;
      })
      .join(" ");
  }
  const indices = [
    0,
    Math.floor((dates.length - 1) / 3),
    Math.floor(((dates.length - 1) * 2) / 3),
    dates.length - 1,
  ];
  return (
    <div className="line-chart">
      <div className="chart-legend">
        {artifactSeries?.map((s, i) => (
          <span key={s.id}>
            <i style={{ background: s.color ?? colors[i % colors.length] }} />
            {s.label}
          </span>
        ))}
        {benchmarks.map(({ series, source, delivery_source }) => (
          <span key={series.id}>
            <button
              className="benchmark-remove"
              type="button"
              aria-label={`Remove ${series.label} benchmark`}
              onClick={() => onRemoveBenchmark?.(series.label)}
              title={
                delivery_source === "stale_snapshot"
                  ? `${source} · Stored snapshot`
                  : source
              }
            >
              <i style={{ background: series.color }} />
              {series.label} ×
            </button>
          </span>
        ))}
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        tabIndex={0}
        onFocus={() => setHover(0)}
        onBlur={() => setHover(null)}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
            e.preventDefault();
            setHover((previous) =>
              Math.max(
                0,
                Math.min(
                  dates.length - 1,
                  (previous ?? 0) + (e.key === "ArrowRight" ? 1 : -1),
                ),
              ),
            );
          }
        }}
        aria-label={`${artifact.title}, ${artifact.analysis_kind}, ${artifact.unit}, ${dateLabel(dates[0])} to ${dateLabel(dates.at(-1))}`}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const index = Math.round(
            ((((e.clientX - r.left) / r.width) * width - left) /
              (width - left - right)) *
              (dates.length - 1),
          );
          setHover(Math.max(0, Math.min(dates.length - 1, index)));
        }}
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <linearGradient
            id={`fill-${artifact.id.replace(/[^a-zA-Z0-9]/g, "")}`}
            x1="0"
            y1="0"
            x2="0"
            y2="1"
          >
            <stop offset="0%" stopColor={colors[0]} stopOpacity=".12" />
            <stop offset="100%" stopColor={colors[0]} stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((t) => (
          <g key={t}>
            <line
              className="chart-grid"
              x1={left}
              x2={width - right}
              y1={y(t)}
              y2={y(t)}
            />
            <text
              className="axis-label"
              x={left - 10}
              y={y(t) + 4}
              textAnchor="end"
            >
              {drawdown
                ? number(t, "percent")
                : Math.abs(t) >= 1000
                  ? `${(t / 1000).toFixed(1)}k`
                  : t.toFixed(Math.abs(t) < 1 ? 2 : 0)}
            </text>
          </g>
        ))}
        {indices.map((index, i) => (
          <text
            className="axis-label"
            x={x(index)}
            y={height - 9}
            textAnchor={i === 0 ? "start" : i === 3 ? "end" : "middle"}
            key={`${index}-${i}`}
          >
            {tickDate(dates[index])}
          </text>
        ))}
        {history !== undefined && history > 0 && history < dates.length && (
          <g>
            <line
              className="cutoff-line"
              x1={x(history - 1)}
              x2={x(history - 1)}
              y1={top}
              y2={height - bottom}
            />
            <text className="axis-label" x={x(history - 1) + 6} y={top + 10}>
              Scenario
            </text>
          </g>
        )}
        {lower &&
          upper &&
          bandSegments.map((segment, index) => (
            <path
              key={`band-${index}`}
              d={`${segment.map((i, j) => `${j === 0 ? "M" : "L"}${x(i)},${y(upper.values[i]!)}`).join(" ")} ${[
                ...segment,
              ]
                .reverse()
                .map((i) => `L${x(i)},${y(lower.values[i]!)}`)
                .join(" ")} Z`}
              fill="#70ead4"
              fillOpacity=".09"
            />
          ))}
        {series.map((s, i) => (
          <path
            key={s.id}
            d={path(s.values)}
            fill="none"
            stroke={s.color ?? colors[i % colors.length]}
            strokeWidth={i === 0 ? 2.5 : 1.5}
            strokeDasharray={
              artifact.kind === "scenario" && i > 0 ? "5 5" : undefined
            }
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        ))}
        {hover !== null && (
          <g>
            <line
              className="hover-line"
              x1={x(hover)}
              x2={x(hover)}
              y1={top}
              y2={height - bottom}
            />
            {series.map((s, i) =>
              s.values[hover] != null ? (
                <circle
                  key={s.id}
                  cx={x(hover)}
                  cy={y(s.values[hover]!)}
                  r="4"
                  fill={s.color ?? colors[i % colors.length]}
                  stroke="#0c121a"
                  strokeWidth="2"
                />
              ) : null,
            )}
          </g>
        )}
      </svg>
      <div className="chart-footer" aria-live="polite">
        <span>{artifact.unit}</span>
        <span>
          {hover === null
            ? dateLabel(artifact.data_as_of)
            : `${dateLabel(dates[hover])} · ${series.map((s) => `${s.label} ${number(s.values[hover], drawdown ? "percent" : "number")}`).join(" · ")}`}
        </span>
      </div>
    </div>
  );
}
