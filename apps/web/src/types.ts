export type Answer = string | number | boolean | string[] | null;
export interface User {
  id: string;
  name: string;
  email: string;
  is_demo: boolean;
  csrf_token: string;
}
export interface Profile {
  version: number;
  answers: Record<string, Answer>;
  summary: Record<string, unknown>;
  complete: boolean;
  updated_at: string;
}
export interface Question {
  id: string;
  title: string;
  type: "single" | "multi" | "number" | "boolean";
  options?: { value: string; label: string }[];
  required?: boolean;
  show_if?: { field: string; value: Answer };
}
export interface Questionnaire {
  sections: { id: string; title: string; questions: Question[] }[];
}
export interface Holding {
  symbol: string;
  name: string;
  asset_class: "stock" | "etf" | "crypto";
  sector: string;
  quantity: number;
  price: number | null;
  value: number | null;
  weight: number | null;
  change_pct: number | null;
  source: string;
  valuation_source?: string;
  data_as_of: string | null;
}
export interface Metric {
  id: string;
  label: string;
  value: number | null;
  format: "currency" | "percent" | "number";
  status: string;
}
export interface Allocation {
  id: string;
  version: number;
  state: "target" | "proposal";
  weights: Record<string, number>;
  rationale: string;
  profile_version: number;
  holdings_version: number;
  source_run_id?: string;
}
export type AnalysisYears = 1 | 3 | 5;
export interface AnalysisWindow {
  years: AnalysisYears;
  version: number;
}
export interface Artifact {
  id: string;
  widget_id: string;
  title: string;
  kind: "line" | "allocation" | "scenario" | "risk" | "correlation";
  portfolio_state: "actual" | "target" | "proposal";
  analysis_kind:
    | "valuation"
    | "backtest"
    | "drawdown"
    | "scenario"
    | "risk"
    | "correlation";
  source_artifact_id?: string;
  analysis_window?: AnalysisWindow & { start: string; end: string };
  analysis_weights?: Record<string, number>;
  allocation_id?: string;
  allocation_version?: number;
  allocation_source_run_id?: string;
  holdings_version?: number;
  snapshot_id: string;
  run_id: string;
  revision: number;
  profile_version: number;
  portfolio_version: number;
  unit: string;
  currency: string;
  data_as_of: string;
  source: string;
  status: "ready" | "partial";
  method: { name: string; version: string; assumptions: string[] };
  data: {
    dates?: string[];
    series?: {
      id: string;
      label: string;
      values: (number | null)[];
      color?: string;
    }[];
    rows?: {
      symbol: string;
      actual: number | null;
      target?: number | null;
      proposal?: number | null;
    }[];
    historical_count?: number;
    performance?: {
      annualized_return: number;
      annualized_volatility: number;
      sharpe_ratio: number | null;
      max_drawdown: number;
      beta: number | null;
      sortino_ratio: number | null;
    };
    correlation?: {
      symbols: string[];
      values: (number | null)[][];
      observations: number;
    };
  };
}
export interface ContextRef {
  kind:
    "artifact" | "allocation" | "holding" | "metric" | "selection" | "image";
  id: string;
  snapshot_id?: string;
  revision?: number;
  text?: string;
}
export interface ContextItem {
  ref: ContextRef;
  label: string;
}
export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  context_refs?: ContextRef[];
  attachment_ids?: string[];
}
export interface Upload {
  id: string;
  name: string;
  url: string;
  mime_type: string;
}
export interface Dashboard {
  analysis_window?: AnalysisWindow;
  notices?: {
    id: string;
    kind: "allocation_drift" | "review_due";
    title: string;
    detail?: string;
    data_as_of?: string;
    max_drift?: number;
    symbols?: string[];
    due_at?: string;
  }[];
  user: { name: string; email: string; is_demo: boolean };
  profile_version: number;
  holdings_version: number;
  portfolio_version: number;
  currency: "USD";
  cash: number;
  valuation_as_of: string | null;
  holdings: Holding[];
  metrics: Metric[];
  target: Allocation | null;
  proposal: Allocation | null;
  artifacts: Artifact[];
  layout: { widget_order: string[] };
  messages: Message[];
  active_run_id: string | null;
  connections: {
    provider?: string;
    status?: string;
    last_synced_at?: string;
    [key: string]: unknown;
  }[];
  capabilities: { dictation: boolean; uploads: boolean; okx: boolean };
  coverage: { status: string; notes: string[] };
}
export interface Activity {
  id: string;
  agent: string;
  status: string;
  activity: string;
  tool?: string;
  arguments?: unknown;
  source?: string;
  cache_hit?: boolean;
  data_as_of?: string;
  elapsed_ms?: number;
  error?: string;
  delivery_source?: string;
  upstream_attempted?: boolean;
  upstream_succeeded?: boolean;
}
export interface RunEvent {
  id: number;
  type: string;
  payload: Record<string, unknown>;
}
