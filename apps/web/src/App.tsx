import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  ArrowUpRight,
  ChevronDown,
  GripVertical,
  LayoutDashboard,
  Settings2,
  HelpCircle,
  LogOut,
  Link2,
  RefreshCw,
  Plus,
  ArrowUp,
  ArrowDown,
  Sparkles,
  Check,
  PanelRightOpen,
  RotateCcw,
  FileText,
  CheckCheck,
  ArrowRight,
  Wallet,
  Search,
  Bell,
} from "lucide-react";
import { api, ApiError, json, runEvents, setCsrfToken } from "./api";
import type {
  Activity,
  Allocation,
  AnalysisYears,
  Artifact,
  ContextItem,
  Dashboard,
  Profile,
  Questionnaire,
  RunEvent,
  Message,
  Upload,
  User,
} from "./types";
import {
  Button,
  IconButton,
  Logo,
  Modal,
  ErrorNotice,
  Empty,
  Spinner,
  Status,
  dateLabel,
  number,
  visibleDataSource,
} from "./components/ui";
import {
  FlapNumber,
  Spotlight,
} from "./components/effects";
import { Entry } from "./components/Entry";
import { ArtifactChart, BacktestChart } from "./components/Charts";
import { ProfileEditor } from "./components/ProfileEditor";
import { Connections, Help, HoldingsEditor } from "./components/AccountDialogs";
import { Advisor } from "./components/Advisor";
import { useTactileDrag } from "./useTactileDrag";

type Dialog = "profile" | "holdings" | "connections" | "help" | "reset" | null;
type Menu = {
  x: number;
  y: number;
  items: ContextItem[];
  widget?: string;
  artifact?: Artifact;
};
// Keep the exchange UI out of the course presentation until live sync is needed.
const SHOW_OKX_CONNECTION = false;
const DEFAULT_ANALYSIS_WINDOW = { years: 3, version: 0 } as const;
const analysisWindow = (data: Dashboard | null) =>
  data?.analysis_window ?? DEFAULT_ANALYSIS_WINDOW;
const matchesAnalysisWindow = (artifact: Artifact, data: Dashboard) => {
  const expected = analysisWindow(data);
  const actual = artifact.analysis_window ?? DEFAULT_ANALYSIS_WINDOW;
  return actual.years === expected.years && actual.version === expected.version;
};

export default function App() {
  const [user, setUser] = useState<User | null>(null),
    [loading, setLoading] = useState(true),
    [initialError, setInitialError] = useState("");
  const boot = useCallback(async () => {
    setLoading(true);
    setInitialError("");
    try {
      const me = await api<User>("/me");
      setCsrfToken(me.csrf_token);
      setUser(me);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401))
        setInitialError((e as Error).message);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void boot();
  }, [boot]);
  if (loading)
    return (
      <main className="boot-screen">
        <Logo />
        <Spinner />
      </main>
    );
  if (!user) return <Entry error={initialError} onRetry={() => void boot()} />;
  return (
    <Workspace
      user={user}
      onLogout={() => {
        setCsrfToken("");
        setUser(null);
      }}
    />
  );
}
function Workspace({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null),
    [profile, setProfile] = useState<Profile | null>(null),
    [questionnaire, setQuestionnaire] = useState<Questionnaire | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [refreshing, setRefreshing] = useState(false),
    [dialog, setDialog] = useState<Dialog>(null),
    [view, setView] = useState<"actual" | "target" | "proposal">("actual"),
    [order, setOrder] = useState<string[]>([]),
    [contexts, setContexts] = useState<ContextItem[]>([]),
    [menu, setMenu] = useState<Menu | null>(null),
    [method, setMethod] = useState<Artifact | null>(null),
    [advisorOpen, setAdvisorOpen] = useState(false),
    [selection, setSelection] = useState<Menu | null>(null),
    [runId, setRunId] = useState<string | null>(null),
    [runStatus, setRunStatus] = useState("idle"),
    [stream, setStream] = useState(""),
    [activities, setActivities] = useState<Activity[]>([]),
    [suggestion, setSuggestion] = useState(""),
    [runError, setRunError] = useState(""),
    [connection, setConnection] = useState("connected"),
    [accepting, setAccepting] = useState(false),
    [filter, setFilter] = useState("");
  const [noticesOpen, setNoticesOpen] = useState(false);
  const [valuationBusy, setValuationBusy] = useState(false);
  const [valuationError, setValuationError] = useState("");
  const [analysisPending, setAnalysisPending] = useState<AnalysisYears | null>(null);
  const [analysisFailure, setAnalysisFailure] = useState<{
    years: AnalysisYears;
    message: string;
  } | null>(null);
  const analysisRequest = useRef<{
    years: AnalysisYears;
    windowVersion: number;
    holdingsVersion: number;
    profileVersion: number;
    portfolioVersion: number;
    controller: AbortController;
  } | null>(null);
  const valuationAttempts = useRef(new Set<number>());
  const valuationRequest = useRef<{
    version: number;
    controller: AbortController;
  } | null>(null);
  const loadSequence = useRef(0);
  const noticeRef = useRef<HTMLDivElement>(null);
  const activeRun = useRef<string | null>(null),
    stateRef = useRef<Dashboard | null>(null),
    menuRef = useRef<HTMLDivElement>(null),
    layoutQueue = useRef<Promise<unknown>>(Promise.resolve()),
    layoutRevision = useRef(0);
  stateRef.current = dashboard;
  useEffect(() => {
    if (!noticesOpen) return;
    const outside = (event: globalThis.PointerEvent) => {
      if (!noticeRef.current?.contains(event.target as Node))
        setNoticesOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setNoticesOpen(false);
        noticeRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
      }
    };
    window.addEventListener("pointerdown", outside);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("pointerdown", outside);
      window.removeEventListener("keydown", escape);
    };
  }, [noticesOpen]);
  const load = useCallback(
    async (initial = false) => {
      const sequence = ++loadSequence.current;
      if (initial) setLoading(true);
      else setRefreshing(true);
      setError("");
      try {
        const [data, p, q] = await Promise.all([
          api<Dashboard>("/dashboard"),
          api<Profile>("/profile"),
          api<Questionnaire>("/questionnaire"),
        ]);
        if (sequence !== loadSequence.current) return;
        if (stateRef.current && data.holdings_version < stateRef.current.holdings_version) return;
        stateRef.current = data;
        setDashboard(data);
        setProfile(p);
        setQuestionnaire(q);
        setOrder(data.layout.widget_order);
        if (initial) {
          if (!p.complete) setDialog("profile");
          if (data.active_run_id) {
            activeRun.current = data.active_run_id;
            setRunId(data.active_run_id);
            setRunStatus("running");
          }
        }
      } catch (e) {
        if (sequence !== loadSequence.current) return;
        if (e instanceof ApiError && e.status === 401) {
          onLogout();
          return;
        }
        setError((e as Error).message);
      } finally {
        if (sequence === loadSequence.current) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    },
    [onLogout],
  );
  const refreshValuation = useCallback(async (refresh = true) => {
    const current = stateRef.current;
    if (!current?.holdings.length) {
      if (refresh) await load();
      return;
    }
    const version = current.holdings_version;
    if (valuationRequest.current?.version === version) return;
    valuationRequest.current?.controller.abort();
    const request = { version, controller: new AbortController() };
    valuationRequest.current = request;
    valuationAttempts.current.add(version);
    const sequence = loadSequence.current;
    setValuationBusy(true);
    setValuationError("");
    try {
      const result = await api<Dashboard>("/holdings/refresh", {
        ...json("POST", { expected_holdings_version: version, refresh }),
        signal: request.controller.signal,
      });
      if (valuationRequest.current !== request) return;
      if (sequence !== loadSequence.current) {
        await load();
        return;
      }
      setDashboard((latest) => {
        if (!latest || latest.holdings_version !== version || result.holdings_version !== version) return latest;
        const samePlan = latest.profile_version === result.profile_version
          && latest.portfolio_version === result.portfolio_version;
        // Merge valuation only: SSE messages, charts, layout and new plan state may
        // have changed while the price request was in flight.
        return {
          ...latest,
          holdings: result.holdings,
          metrics: result.metrics,
          valuation_as_of: result.valuation_as_of,
          coverage: result.coverage,
          ...(samePlan ? {
            notices: result.notices,
            artifacts: [
              ...latest.artifacts.filter((a) => a.widget_id !== "allocation"),
              ...result.artifacts.filter((a) => a.widget_id === "allocation"),
            ],
          } : {}),
        };
      });
    } catch (e) {
      if (request.controller.signal.aborted || valuationRequest.current !== request) return;
      if (e instanceof ApiError && e.status === 401) {
        onLogout();
      } else if (e instanceof ApiError && e.status === 409) {
        await load();
        if (stateRef.current?.holdings_version === version
          && stateRef.current.holdings.some((holding) => holding.price == null || holding.value == null)) {
          setValuationError("Prices could not be updated. Try again.");
        }
      } else if (sequence === loadSequence.current && stateRef.current?.holdings_version === version) {
        setValuationError("Prices could not be updated. Try again.");
      }
    } finally {
      if (valuationRequest.current === request) {
        valuationRequest.current = null;
        setValuationBusy(false);
      }
    }
  }, [load, onLogout]);
  const changeAnalysisWindow = useCallback(async (years: AnalysisYears) => {
    const current = stateRef.current;
    if (!current || analysisRequest.current || years === analysisWindow(current).years) return;
    const request = {
      years,
      windowVersion: analysisWindow(current).version,
      holdingsVersion: current.holdings_version,
      profileVersion: current.profile_version,
      portfolioVersion: current.portfolio_version,
      controller: new AbortController(),
    };
    const sameInputs = (data: Dashboard | null) => data
      && data.holdings_version === request.holdingsVersion
      && data.profile_version === request.profileVersion
      && data.portfolio_version === request.portfolioVersion;
    analysisRequest.current = request;
    const sequence = loadSequence.current;
    setAnalysisPending(years);
    setAnalysisFailure(null);
    try {
      const result = await api<Dashboard>("/analysis/window", {
        ...json("POST", {
          years,
          expected_version: request.windowVersion,
          expected_holdings_version: request.holdingsVersion,
          expected_profile_version: request.profileVersion,
          expected_portfolio_version: request.portfolioVersion,
        }),
        signal: request.controller.signal,
      });
      if (analysisRequest.current !== request) return;
      if (sequence !== loadSequence.current || !sameInputs(stateRef.current)) {
        await load();
        return;
      }
      if (!sameInputs(result)
        || result.analysis_window?.years !== years
        || result.analysis_window.version !== request.windowVersion + 1
        || result.artifacts.some((artifact) => artifact.analysis_kind !== "valuation"
          && !matchesAnalysisWindow(artifact, result))) {
        throw new Error("Analysis response does not match the requested window.");
      }
      setDashboard((latest) => {
        if (!latest || !sameInputs(latest)
          || analysisWindow(latest).version !== request.windowVersion) return latest;
        // Replace the analysis set together. Quotes, conversation and layout may
        // have changed independently while the numerical analysis was running.
        return {
          ...latest,
          analysis_window: result.analysis_window,
          artifacts: [
            ...latest.artifacts.filter((artifact) => artifact.analysis_kind === "valuation"),
            ...result.artifacts.filter((artifact) => artifact.analysis_kind !== "valuation"),
          ],
        };
      });
      setMenu(null);
      setMethod(null);
    } catch (e) {
      if (request.controller.signal.aborted || analysisRequest.current !== request) return;
      if (e instanceof ApiError && e.status === 401) {
        onLogout();
      } else if (e instanceof ApiError && e.status === 409) {
        await load();
        if (analysisWindow(stateRef.current).years !== years) {
          setAnalysisFailure({ years, message: "Portfolio changed. Try again." });
        }
      } else if (sequence === loadSequence.current && sameInputs(stateRef.current)) {
        setAnalysisFailure({ years, message: "Analysis could not be updated. Try again." });
      }
    } finally {
      if (analysisRequest.current === request) {
        analysisRequest.current = null;
        setAnalysisPending(null);
      }
    }
  }, [load, onLogout]);
  useEffect(() => {
    if (!dashboard || !analysisRequest.current) return;
    const request = analysisRequest.current;
    if (dashboard.holdings_version !== request.holdingsVersion
      || dashboard.profile_version !== request.profileVersion
      || dashboard.portfolio_version !== request.portfolioVersion
      || analysisWindow(dashboard).version !== request.windowVersion) {
      request.controller.abort();
      analysisRequest.current = null;
      setAnalysisPending(null);
      setAnalysisFailure(null);
    }
  }, [dashboard]);
  useEffect(() => {
    if (!dashboard) return;
    if (valuationRequest.current && valuationRequest.current.version !== dashboard.holdings_version) {
      valuationRequest.current.controller.abort();
      valuationRequest.current = null;
      setValuationBusy(false);
      setValuationError("");
    }
    if (!dashboard.holdings.length) {
      setValuationError("");
      return;
    }
    if (!valuationAttempts.current.has(dashboard.holdings_version)
      && dashboard.holdings.some((holding) => holding.price == null || holding.value == null)) {
      void refreshValuation(false);
    }
  }, [dashboard, refreshValuation]);
  useEffect(() => () => {
    ++loadSequence.current;
    valuationRequest.current?.controller.abort();
    analysisRequest.current?.controller.abort();
  }, []);
  useEffect(() => {
    void load(
      true,
    ); /* The initial session is fixed for this mounted workspace. */
  }, []);
  const handleEvent = useCallback(
    (event: RunEvent) => {
      const p = event.payload;
      if (event.type === "run_started" && Number(p.attempt ?? 1) > 1) {
        setStream("");
        setActivities([]);
      }
      if (event.type === "text_delta")
        setStream((s) => s + String(p.delta ?? ""));
      if (event.type === "suggestion") setSuggestion(String(p.text ?? ""));
      if (event.type === "agent_status")
        setActivities((list) => [
          ...list,
          {
            id: `agent-${event.id}`,
            agent: String(p.agent ?? "Agent"),
            status: String(p.status ?? "working"),
            activity: String(p.activity ?? ""),
          },
        ]);
      if (event.type.startsWith("tool_"))
        setActivities((list) => {
          const row: Activity = {
            id: `tool-${event.id}`,
            agent: String(p.agent ?? "Agent"),
            tool: String(p.tool ?? "Data query"),
            status:
              event.type === "tool_started"
                ? "working"
                : event.type === "tool_completed"
                  ? "completed"
                  : "failed",
            activity: String(p.tool ?? ""),
            arguments: p.arguments,
            source: p.source as string | undefined,
            cache_hit: p.cache_hit as boolean | undefined,
            data_as_of: p.data_as_of as string | undefined,
            elapsed_ms: p.elapsed_ms as number | undefined,
            error: p.error as string | undefined,
            delivery_source: p.delivery_source as string | undefined,
            upstream_attempted: p.upstream_attempted as boolean | undefined,
            upstream_succeeded: p.upstream_succeeded as boolean | undefined,
          };
          const pending = list.findLastIndex(
            (a) =>
              a.tool === row.tool &&
              a.agent === row.agent &&
              a.status === "working",
          );
          return event.type !== "tool_started" && pending >= 0
            ? list.map((a, i) =>
                i === pending ? { ...a, ...row, id: a.id } : a,
              )
            : [...list, row];
        });
      if (event.type === "artifact_ready" && p.artifact) {
        const artifact = p.artifact as Artifact;
        if (!stateRef.current || !matchesAnalysisWindow(artifact, stateRef.current)) return;
        const derivedWidget =
          artifact.analysis_kind === "backtest"
            ? "drawdown"
            : artifact.analysis_kind === "risk"
              ? "correlation"
              : null;
        setDashboard((data) =>
          data && matchesAnalysisWindow(artifact, data)
            ? {
                ...data,
                artifacts: [
                  ...data.artifacts.filter(
                    (a) =>
                      a.portfolio_state !== artifact.portfolio_state ||
                      (a.widget_id !== artifact.widget_id &&
                        a.widget_id !== derivedWidget),
                  ),
                  artifact,
                ],
              }
            : data,
        );
        setView(artifact.portfolio_state);
      }
      if (event.type === "proposal_ready" && p.proposal) {
        setDashboard((data) =>
          data ? { ...data, proposal: p.proposal as Allocation } : data,
        );
        setView("proposal");
      }
      if (
        ["run_completed", "run_failed", "run_cancelled"].includes(event.type)
      ) {
        setRunStatus(
          event.type === "run_completed"
            ? "completed"
            : event.type === "run_failed"
              ? "failed"
              : "cancelled",
        );
        setRunId(null);
        activeRun.current = null;
        if (event.type === "run_failed")
          setRunError(String(p.error ?? "Analysis failed."));
        if (event.type === "run_completed") {
          void load().then(() => setStream(""));
        } else void load();
      }
    },
    [load],
  );
  useEffect(() => {
    if (!runId) return;
    return runEvents(runId, handleEvent, setConnection);
  }, [runId, handleEvent]);
  useEffect(() => {
    if (!menu) return;
    menuRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
    const close = (e: PointerEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenu(null);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenu(null);
    };
    window.addEventListener("pointerdown", close);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("pointerdown", close);
      window.removeEventListener("keydown", escape);
    };
  }, [menu]);
  const addContexts = (items: ContextItem[]) => {
    setContexts((current) => [
      ...current,
      ...items.filter(
        (item) =>
          !current.some(
            (c) => JSON.stringify(c.ref) === JSON.stringify(item.ref),
          ),
      ),
    ]);
    setSuggestion("");
    setAdvisorOpen(true);
    setMenu(null);
    setSelection(null);
    window.getSelection()?.removeAllRanges();
  };
  const artifactContext = (a: Artifact): ContextItem => ({
    ref: {
      kind: "artifact",
      id: a.id,
      snapshot_id: a.snapshot_id,
      revision: a.revision,
    },
    label: a.analysis_kind === "valuation"
      ? a.title
      : `${a.title} · ${a.analysis_window?.years ?? 3}Y`,
  });
  const widgetContexts = (id: string): ContextItem[] => {
    if (id === "holdings")
      return (
        dashboard?.holdings.map((h) => ({
          ref: { kind: "holding" as const, id: h.symbol },
          label: h.symbol,
        })) ?? []
      );
    const artifact = dashboard?.artifacts.find(
      (a) => a.widget_id === id && a.portfolio_state === view,
    );
    return artifact ? [artifactContext(artifact)] : [];
  };
  const messageContext = (message: Message): ContextItem[] => {
    if (message.id.startsWith("pending-")) return [];
    return [
      {
        ref: {
          kind: "selection",
          id: message.id,
          text: message.content.slice(0, 3000),
        },
        label:
          message.role === "assistant" ? "Advisor response" : "Your message",
      },
    ];
  };
  const imageContext = (
    target: EventTarget | null,
    message: Message,
  ): ContextItem[] | null => {
    const image = (target as HTMLElement | null)?.closest("img");
    if (!image) return null;
    if (message.id.startsWith("pending-")) return [];
    try {
      const source = image.getAttribute("src") || image.currentSrc;
      const url = new URL(source, window.location.origin);
      const match = url.pathname.match(/^\/api\/uploads\/([^/]+)$/);
      if (url.origin === window.location.origin && match)
        return [
          {
            ref: { kind: "image", id: decodeURIComponent(match[1]) },
            label: "Attached image",
          },
        ];
      if (url.protocol === "https:" && !url.username && !url.password)
        return [
          {
            ref: { kind: "image", id: message.id, text: source },
            label: "Image",
          },
        ];
    } catch {
      // Unsupported image URLs remain ordinary message text, never image bytes.
    }
    return messageContext(message).map((item) => ({
      ...item,
      label: "Image link",
    }));
  };
  const widgetIds = [
    ...(dashboard?.artifacts
      .filter((a) => a.portfolio_state === view)
      .map((a) => a.widget_id) ?? []),
    "holdings",
  ];
  const sortedIds = [
    ...order.filter((id) => widgetIds.includes(id)),
    ...widgetIds.filter((id) => !order.includes(id)),
  ];
  async function persistOrder(next: string[]) {
    const previous = order;
    const merged = [
        ...next,
        ...order.filter((id) => !next.includes(id) && !widgetIds.includes(id)),
      ],
      revision = ++layoutRevision.current;
    setOrder(merged);
    const pending = layoutQueue.current
      .catch(() => undefined)
      .then(() =>
        api("/layout", {
          ...json("PUT", { widget_order: merged }),
          keepalive: true,
        }),
      );
    layoutQueue.current = pending;
    try {
      await pending;
    } catch (e) {
      if (revision === layoutRevision.current) setOrder(previous);
      setError((e as Error).message);
    }
  }
  const moveCard = (source: string, target: string) => {
    const all = [...order, ...widgetIds.filter((id) => !order.includes(id))];
    const next = all.filter((id) => id !== source),
      index = all.indexOf(target);
    if (index < 0) return;
    next.splice(index, 0, source);
    void persistOrder(next);
  };
  const drag = useTactileDrag((source, target) => {
    if (source.startsWith("image-ref:")) {
      if (target === "chat") {
        const ref = JSON.parse(
          decodeURIComponent(source.slice(10)),
        ) as ContextItem["ref"];
        addContexts([{ ref, label: ref.text ? "Image" : "Attached image" }]);
      }
    } else if (source.startsWith("image-link:")) {
      const message = dashboard?.messages.find(
        (m) => m.id === source.slice(11),
      );
      if (target === "chat" && message)
        addContexts(
          messageContext(message).map((item) => ({
            ...item,
            label: "Image link",
          })),
        );
    } else if (target === "chat") addContexts(widgetContexts(source));
    else if (source !== target) moveCard(source, target);
  });
  function openMenu(
    event: MouseEvent,
    items: ContextItem[],
    widget?: string,
    artifact?: Artifact,
  ) {
    event.preventDefault();
    event.stopPropagation();
    setMenu({
      x: Math.min(event.clientX, window.innerWidth - 220),
      y: Math.min(event.clientY, window.innerHeight - 240),
      items,
      widget,
      artifact,
    });
    setSelection(null);
  }
  async function send(
    question: string,
    uploads: Upload[] = [],
    intent?: "review" | "generate" | "explain",
  ) {
    if (!dashboard || activeRun.current) return;
    setRunError("");
    setError("");
    const result = await api<{ run_id: string; status: string }>(
      "/runs",
      json("POST", {
        question,
        context_refs: contexts.map((c) => c.ref),
        attachment_ids: uploads.map((u) => u.id),
        ...(intent ? { intent } : {}),
      }),
    );
    activeRun.current = result.run_id;
    setRunId(result.run_id);
    setRunStatus("running");
    setActivities([]);
    setStream("");
    setSuggestion("");
    setContexts([]);
    setAdvisorOpen(true);
    setDashboard((current) =>
      current
        ? {
            ...current,
            messages: [
              ...current.messages,
              {
                id: `pending-${result.run_id}`,
                role: "user",
                content: question,
                created_at: new Date().toISOString(),
                context_refs: contexts.map((c) => c.ref),
                attachment_ids: uploads.map((u) => u.id),
              },
            ],
          }
        : current,
    );
  }
  async function review(intent: "review" | "generate" = "review") {
    if (!profile?.complete) {
      setDialog("profile");
      return;
    }
    try {
      await send(
        intent === "review"
          ? "Review my portfolio using current market data."
          : "Build a diversified portfolio from my confirmed investment preferences.",
        [],
        intent,
      );
    } catch (e) {
      setRunError((e as Error).message);
    }
  }
  async function cancel() {
    if (!runId) return;
    try {
      await api(`/runs/${encodeURIComponent(runId)}/cancel`, json("POST"));
    } catch (e) {
      setRunError((e as Error).message);
    }
  }
  async function accept() {
    const p = dashboard?.proposal;
    if (!p || !dashboard) return;
    setAccepting(true);
    setError("");
    try {
      await api(
        `/proposals/${encodeURIComponent(p.id)}/accept`,
        json("POST", {
          expected_profile_version: dashboard.profile_version,
          expected_holdings_version: dashboard.holdings_version,
        }),
      );
      await load();
      setView("target");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAccepting(false);
    }
  }
  async function reset() {
    setError("");
    try {
      await api("/demo/reset", json("POST"));
      setDialog(null);
      setRunId(null);
      activeRun.current = null;
      setStream("");
      setActivities([]);
      setContexts([]);
      setSuggestion("");
      setRunError("");
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function logout() {
    try {
      await api("/auth/logout", json("POST"));
      onLogout();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  function selectText() {
    const selected = window.getSelection();
    const text = selected?.toString().trim();
    if (!text || text.length < 2 || text.length > 3000) {
      setSelection(null);
      return;
    }
    const anchor =
      selected?.anchorNode?.parentElement?.closest<HTMLElement>(
        "[data-content-id]",
      );
    if (
      !anchor ||
      anchor.dataset.contentId?.startsWith("run:") ||
      anchor.dataset.contentId?.startsWith("pending-")
    ) {
      setSelection(null);
      return;
    }
    const rect = selected!.getRangeAt(0).getBoundingClientRect();
    setSelection({
      x: Math.max(8, Math.min(rect.left, window.innerWidth - 140)),
      y: Math.max(8, rect.top - 44),
      items: [
        {
          ref: {
            kind:
              anchor.dataset.contentKind === "holding"
                ? "holding"
                : anchor.dataset.contentKind === "metric"
                  ? "metric"
                  : "selection",
            id: anchor.dataset.contentId!,
            text,
          },
          label: text.length > 50 ? `${text.slice(0, 50)}…` : text,
        },
      ],
    });
  }
  const allocation =
    view === "proposal"
      ? dashboard?.proposal
      : view === "target"
        ? dashboard?.target
        : null;
  const visibleHoldings = (dashboard?.holdings ?? []).filter((h) =>
    `${h.symbol} ${h.name}`.toLowerCase().includes(filter.toLowerCase()),
  );
  const needsPortfolio = !!(
    dashboard &&
    profile?.complete &&
    dashboard.holdings.length === 0 &&
    !dashboard.target &&
    !dashboard.proposal
  );
  if (dialog === "profile" && profile && !profile.complete && questionnaire)
    return (
      <ProfileEditor
        profile={profile}
        questionnaire={questionnaire}
        onboard
        onClose={() => setDialog(null)}
        onSaved={(next) => {
          setProfile(next);
          setSuggestion("");
          void load();
        }}
      />
    );
  return (
    <div className="app-shell" onMouseUp={selectText}>
      <header className="app-header">
        <Logo />
        <div className="header-divider" />
        <span className="workspace-name">Portfolio workspace</span>
        <div className="header-right">
          {user.is_demo && <Status tone="warn">Demo holdings</Status>}
          <span className="user-name">{user.name}</span>
          <button
            className="avatar"
            aria-label="Open investment preferences"
            onClick={() => setDialog("profile")}
          >
            {user.name
              .split(" ")
              .map((p) => p[0])
              .slice(0, 2)
              .join("")}
          </button>
        </div>
      </header>
      <nav className="sidebar" aria-label="Workspace navigation">
        <div className="nav-main">
          <button
            className="nav-item active"
            aria-label="Portfolio workspace"
            onClick={() => {
              setView("actual");
              setAdvisorOpen(false);
            }}
          >
            <LayoutDashboard size={20} />
            <span>Portfolio</span>
          </button>
          {SHOW_OKX_CONNECTION && (
            <button className="nav-item" onClick={() => setDialog("connections")}>
              <Link2 size={20} />
              <span>Connections</span>
            </button>
          )}
          <button className="nav-item" onClick={() => setDialog("profile")}>
            <Settings2 size={20} />
            <span>Settings</span>
          </button>
        </div>
        <div className="nav-bottom">
          <button className="nav-item" onClick={() => setDialog("help")}>
            <HelpCircle size={20} />
            <span>Help</span>
          </button>
          {user.is_demo && (
            <button className="nav-item" onClick={() => setDialog("reset")}>
              <RotateCcw size={18} />
              <span>Reset demo</span>
            </button>
          )}
          <button className="nav-item" onClick={() => void logout()}>
            <LogOut size={18} />
            <span>Sign out</span>
          </button>
        </div>
      </nav>
      <main className="workspace-main">
        <div className="workspace-toolbar">
          <div>
            <div className="eyebrow">
              YOUR WORKSPACE{" "}
              <span>
                / {String(dashboard?.portfolio_version ?? 0).padStart(2, "0")}
              </span>
            </div>
            <h1>Portfolio</h1>
          </div>
          <div className="toolbar-actions">
            <div className="notice-control" ref={noticeRef}>
              <IconButton
                label={`Review reminders${dashboard?.notices?.length ? `, ${dashboard.notices.length}` : ""}`}
                aria-expanded={noticesOpen}
                aria-controls="review-reminders"
                onClick={() => setNoticesOpen(!noticesOpen)}
              >
                <Bell size={17} />
                {!!dashboard?.notices?.length && (
                  <span className="notice-count">
                    {dashboard.notices.length}
                  </span>
                )}
              </IconButton>
              {noticesOpen && (
                <section
                  className="notice-popover"
                  id="review-reminders"
                  aria-label="Review reminders"
                >
                  <h2>Reminders</h2>
                  {dashboard?.notices?.length ? (
                    <>
                      <ul>
                        {dashboard.notices.map((notice) => (
                          <li key={notice.id}>
                            <strong>{notice.title}</strong>
                            {(notice.due_at || notice.data_as_of) && (
                              <time>
                                {dateLabel(notice.due_at || notice.data_as_of)}
                              </time>
                            )}
                          </li>
                        ))}
                      </ul>
                      <Button
                        className="primary"
                        disabled={!!runId}
                        onClick={() => {
                          setNoticesOpen(false);
                          void review();
                        }}
                      >
                        Run review
                        <ArrowUpRight size={14} />
                      </Button>
                    </>
                  ) : (
                    <span className="notice-empty">No reminders</span>
                  )}
                </section>
              )}
            </div>
            <IconButton
              label="Refresh prices"
              onClick={() => void refreshValuation()}
              disabled={loading || refreshing || valuationBusy}
            >
              {refreshing || valuationBusy ? <Spinner /> : <RefreshCw size={17} />}
            </IconButton>
            <Button
              className={`primary ${needsPortfolio ? "build-portfolio-action" : ""}`}
              disabled={!!runId}
              onClick={() =>
                void review(needsPortfolio ? "generate" : "review")
              }
            >
              <Sparkles size={15} />
              {needsPortfolio ? "Build portfolio" : "Review"}
              {!needsPortfolio && <ArrowUpRight size={15} />}
            </Button>
          </div>
        </div>
        <div className="portfolio-control">
          <div className="segmented" role="group" aria-label="Portfolio view">
            {(["actual", "target", "proposal"] as const).map((tab) => (
              <button
                key={tab}
                aria-pressed={view === tab}
                className={view === tab ? "selected" : ""}
                onClick={() => setView(tab)}
              >
                {tab === "actual"
                  ? "Actual holdings"
                  : tab === "target"
                    ? "Target"
                    : "Proposal"}
                {tab === "proposal" && dashboard?.proposal && (
                  <span className="tab-indicator" />
                )}
              </button>
            ))}
          </div>
          <div className="analysis-window-control">
            <span className="analysis-window-label" id="analysis-window-label">Analysis window</span>
            <div
              className="segmented analysis-window-options time-tabs"
              role="group"
              aria-labelledby="analysis-window-label"
              aria-busy={analysisPending !== null}
            >
              {([1, 3, 5] as const).map((years) => (
                <Button
                  key={years}
                  aria-label={`${years} ${years === 1 ? "year" : "years"}`}
                  aria-pressed={analysisWindow(dashboard).years === years}
                  className={[
                    analysisWindow(dashboard).years === years ? "selected" : "",
                    analysisPending === years ? "pending" : "",
                  ].join(" ")}
                  disabled={loading || refreshing || analysisPending !== null}
                  onClick={() => void changeAnalysisWindow(years)}
                >
                  <span>{years}Y</span>
                  {analysisPending === years && <span className="analysis-window-spinner"><Spinner /></span>}
                </Button>
              ))}
            </div>
            <span className="sr-only" role="status" aria-live="polite">
              {analysisPending !== null ? `Recalculating ${analysisPending}Y analysis` : ""}
            </span>
          </div>
          <span className="as-of">
            {valuationBusy ? "Updating prices…" : dashboard?.valuation_as_of
              ? dateLabel(dashboard.valuation_as_of)
              : "No valuation"}
            {!valuationBusy && dashboard?.coverage.status === "partial" && (
              <Status tone="warn">Partial</Status>
            )}
          </span>
        </div>
        {error && <ErrorNotice error={error} onRetry={() => void load()} />}
        {valuationError && <ErrorNotice error={valuationError} onRetry={() => void refreshValuation()} />}
        {analysisFailure && <ErrorNotice error={analysisFailure.message} onRetry={() => void changeAnalysisWindow(analysisFailure.years)} />}
        {loading ? (
          <div className="dashboard-loading" aria-label="Loading workspace">
            <div className="skeleton kpi-skeleton" />
            <div className="skeleton chart-skeleton" />
            <div className="skeleton table-skeleton" />
          </div>
        ) : (
          dashboard && (
            <>
              <section className="metrics" aria-label="Portfolio metrics">
                {dashboard.metrics.map((m, index) => (
                  <div
                    key={m.id}
                    className="metric"
                    data-content-kind="metric"
                    data-content-id={m.id}
                    onContextMenu={(e) =>
                      openMenu(e, [
                        { ref: { kind: "metric", id: m.id }, label: m.label },
                      ])
                    }
                  >
                    <span className="metric-label">
                      {view === "actual"
                        ? m.label
                        : ({
                            value: "Actual value",
                            cash: "Actual cash",
                            assets: "Actual assets",
                            crypto: "Actual crypto exposure",
                          }[m.id] ?? m.label)}
                      <span className="metric-index">0{index + 1}</span>
                    </span>
                    <FlapNumber value={number(m.value, m.format)} />
                    {m.status !== "ready" && (
                      <span className="metric-status">{m.status}</span>
                    )}
                  </div>
                ))}
              </section>
              {view !== "actual" && !allocation && (
                <div className="allocation-empty">
                  <span>
                    {view === "target" ? "No target saved" : "No proposal yet"}
                  </span>
                  <Button
                    disabled={!!runId}
                    onClick={() => void review("generate")}
                  >
                    Build portfolio
                    <ArrowRight size={15} />
                  </Button>
                </div>
              )}
              {allocation && (
                <section
                  className="allocation-summary"
                  onContextMenu={(e) => {
                    openMenu(e, [
                      {
                        ref: {
                          kind: "allocation",
                          id: allocation.id,
                          revision: allocation.version,
                        },
                        label:
                          view === "proposal"
                            ? "Proposed allocation"
                            : "Target allocation",
                      },
                    ]);
                  }}
                >
                  <div>
                    <Status tone={view === "proposal" ? "warn" : "good"}>
                      {view === "proposal" ? "Pending" : "Accepted"} · v
                      {allocation.version}
                    </Status>
                    <span className="allocation-version">
                      Profile v{allocation.profile_version}
                    </span>
                  </div>
                  {view === "proposal" && (
                    <Button
                      className="primary"
                      disabled={
                        accepting ||
                        allocation.profile_version !==
                          dashboard.profile_version ||
                        allocation.holdings_version !==
                          dashboard.holdings_version
                      }
                      onClick={() => void accept()}
                    >
                      {accepting ? <Spinner /> : <Check size={15} />}Save as
                      target
                    </Button>
                  )}
                  <div className="target-weights">
                    {Object.entries(allocation.weights).map(
                      ([symbol, weight]) => (
                        <span key={symbol}>
                          <strong>{symbol}</strong>
                          {number(weight, "percent")}
                        </span>
                      ),
                    )}
                  </div>
                </section>
              )}
              {!dashboard.artifacts.some((a) => a.portfolio_state === view) && (
                <section className="chart-placeholder">
                  {runId ? (
                    <div
                      className="skeleton chart-skeleton"
                      aria-label="Analysis running"
                    />
                  ) : (
                    <Empty
                      title="Analysis pending"
                      action={
                        profile?.complete ? "Run analysis" : "Complete profile"
                      }
                      onAction={() => void review()}
                    />
                  )}
                </section>
              )}
              <div className="widget-grid">
                {sortedIds.map((id, index) => {
                  const artifact = dashboard.artifacts.find(
                    (a) => a.widget_id === id && a.portfolio_state === view,
                  );
                  if (id !== "holdings" && !artifact) return null;
                  const title =
                    id === "holdings" ? "Holdings" : artifact!.title;
                  const source = visibleDataSource(artifact?.source);
                  const renderHeader = (action?: React.ReactNode) => (
                    <div className="widget-header">
                      <div>
                        <h2>{title}</h2>
                      </div>
                      <div className="widget-actions">
                        {action}
                        {(source || artifact?.status === "partial") && (
                          <span className="source-label">
                            {source}
                            {artifact?.status === "partial"
                              ? `${source ? " · " : ""}Partial`
                              : ""}
                          </span>
                        )}
                        {id === "holdings" && (
                          <IconButton
                            label="Edit holdings"
                            onClick={() => setDialog("holdings")}
                          >
                            <Plus size={17} />
                          </IconButton>
                        )}
                        <button
                          className="drag-handle"
                          aria-label={`Move ${title} or open actions`}
                          aria-haspopup="menu"
                          onPointerDown={(e) => drag.start(e, id, title)}
                          onClick={(e) => {
                            if (e.detail > 0 && drag.moved.current) return;
                            const rect =
                              e.currentTarget.getBoundingClientRect();
                            setMenu({
                              x: Math.min(rect.left, window.innerWidth - 220),
                              y: rect.bottom + 4,
                              items: widgetContexts(id),
                              widget: id,
                              artifact,
                            });
                          }}
                        >
                          <GripVertical size={17} />
                        </button>
                      </div>
                    </div>
                  );
                  return (
                    <section
                      key={id}
                      data-widget-id={id}
                      className={`widget ${id === "holdings" ? "widget-holdings" : ""} ${drag.drag?.id === id ? "widget-dragging" : ""} ${drag.drag?.target === id && drag.drag.id !== id ? "widget-drop-target" : ""}`}
                      onContextMenu={(e) =>
                        openMenu(e, widgetContexts(id), id, artifact)
                      }
                    >
                      <Spotlight>
                        {artifact?.analysis_kind === "backtest" ? (
                          <BacktestChart
                            key={artifact.id}
                            artifact={artifact}
                            renderHeader={renderHeader}
                          />
                        ) : (
                          renderHeader()
                        )}
                        {artifact ? (
                          artifact.analysis_kind !== "backtest" && (
                            <ArtifactChart artifact={artifact} />
                          )
                        ) : (
                          <>
                            <div className="table-tools">
                              <Search size={14} />
                              <input
                                aria-label="Filter holdings"
                                placeholder="Filter assets"
                                value={filter}
                                onChange={(e) => setFilter(e.target.value)}
                              />
                              <span>{dashboard.holdings.length} assets</span>
                            </div>
                            <div className="holdings-scroll">
                              <table className="holdings-table">
                                <thead>
                                  <tr>
                                    <th>Asset</th>
                                    <th>Quantity</th>
                                    <th>Price</th>
                                    <th>Value</th>
                                    <th>Account weight</th>
                                    {allocation && (
                                      <th>
                                        {view === "target"
                                          ? "Invested target"
                                          : "Invested proposal"}
                                      </th>
                                    )}
                                  </tr>
                                </thead>
                                <tbody>
                                  {visibleHoldings.map((h, i) => (
                                    <tr
                                      key={h.symbol}
                                      data-content-kind="holding"
                                      data-content-id={h.symbol}
                                      onContextMenu={(e) =>
                                        openMenu(e, [
                                          {
                                            ref: {
                                              kind: "holding",
                                              id: h.symbol,
                                            },
                                            label: h.symbol,
                                          },
                                        ])
                                      }
                                    >
                                      <td>
                                        <span
                                          className={`asset-mark asset-${h.asset_class}`}
                                        >
                                          {h.symbol
                                            .replace("-USD", "")
                                            .slice(0, 2)}
                                        </span>
                                        <span className="asset-name">
                                          <strong>{h.symbol}</strong>
                                          <span>{h.name}</span>
                                        </span>
                                      </td>
                                      <td>{number(h.quantity)}</td>
                                      <td>{valuationBusy && h.price == null
                                        ? <span className="skeleton valuation-cell" aria-label={`Updating ${h.symbol} price`} />
                                        : number(h.price, "currency")}</td>
                                      <td>{valuationBusy && h.value == null
                                        ? <span className="skeleton valuation-cell" aria-label={`Updating ${h.symbol} value`} />
                                        : number(h.value, "currency")}</td>
                                      <td>
                                        <span className="weight-cell">
                                          <span>
                                            {number(h.weight, "percent")}
                                          </span>
                                          <i
                                            style={{
                                              width: `${Math.max(0, Math.min(1, h.weight ?? 0)) * 60}px`,
                                            }}
                                          />
                                        </span>
                                      </td>
                                      {allocation && (
                                        <td className="accent">
                                          {number(
                                            allocation.weights[h.symbol] ?? 0,
                                            "percent",
                                          )}
                                        </td>
                                      )}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                              {!visibleHoldings.length && (
                                <Empty
                                  title={
                                    filter
                                      ? "No matching assets"
                                      : "No holdings"
                                  }
                                  action={!filter ? "Add holdings" : undefined}
                                  onAction={() => setDialog("holdings")}
                                />
                              )}
                            </div>
                            <div className="holdings-footer">
                              <span>
                                <Wallet size={13} />
                                Cash
                              </span>
                              <strong>
                                {number(dashboard.cash, "currency")}
                              </strong>
                              <span className="table-coverage" role={valuationBusy ? "status" : undefined}>
                                {valuationBusy ? "Updating prices…" : dashboard.coverage.status}
                              </span>
                            </div>
                          </>
                        )}
                      </Spotlight>
                    </section>
                  );
                })}
              </div>
            </>
          )
        )}
      </main>
      <Advisor
        messages={dashboard?.messages ?? []}
        stream={stream}
        runId={runId}
        runStatus={runStatus}
        activities={activities}
        suggestion={suggestion}
        contexts={contexts}
        onRemoveContext={(i) => setContexts((c) => c.filter((_, n) => n !== i))}
        onSend={send}
        onCancel={() => void cancel()}
        error={runError}
        connection={connection}
        capabilities={
          dashboard?.capabilities ?? { dictation: false, uploads: false }
        }
        open={advisorOpen}
        onToggle={() => setAdvisorOpen(false)}
        dropActive={drag.drag?.target === "chat"}
        onMessageContext={(event, message) => {
          const items =
            imageContext(event.target, message) ?? messageContext(message);
          if (items.length) openMenu(event, items);
        }}
        onImageDrag={(event: ReactPointerEvent, message: Message) => {
          const item = imageContext(event.target, message)?.[0];
          if (item)
            drag.start(
              event,
              item.ref.kind === "image"
                ? `image-ref:${encodeURIComponent(JSON.stringify(item.ref))}`
                : `image-link:${message.id}`,
              item.label,
            );
        }}
        suppressImageClick={() => drag.moved.current}
      />
      <IconButton
        className="mobile-advisor-toggle"
        label="Open advisor"
        onClick={() => setAdvisorOpen(!advisorOpen)}
      >
        <Sparkles size={20} />
      </IconButton>
      {menu && (
        <div
          ref={menuRef}
          className="context-menu"
          role="menu"
          aria-label="Content actions"
          style={{ left: menu.x, top: menu.y }}
          onKeyDown={(e) => {
            const buttons = Array.from(
              e.currentTarget.querySelectorAll<HTMLButtonElement>(
                "button:not(:disabled)",
              ),
            );
            const i = buttons.indexOf(
              document.activeElement as HTMLButtonElement,
            );
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              buttons[
                (i + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) %
                  buttons.length
              ]?.focus();
            }
          }}
        >
          <button
            role="menuitem"
            disabled={!menu.items.length}
            onClick={() => addContexts(menu.items)}
          >
            <Sparkles size={15} />
            Ask AI
          </button>
          {menu.artifact && (
            <button
              role="menuitem"
              onClick={() => {
                setMethod(menu.artifact!);
                setMenu(null);
              }}
            >
              <FileText size={15} />
              Method
            </button>
          )}
          {menu.widget && (
            <>
              <div className="menu-divider" />
              <button
                role="menuitem"
                disabled={sortedIds.indexOf(menu.widget) === 0}
                onClick={() => {
                  const i = sortedIds.indexOf(menu.widget!);
                  if (i > 0) moveCard(menu.widget!, sortedIds[i - 1]);
                  setMenu(null);
                }}
              >
                <ArrowUp size={15} />
                Move up
              </button>
              <button
                role="menuitem"
                disabled={
                  sortedIds.indexOf(menu.widget) === sortedIds.length - 1
                }
                onClick={() => {
                  const all = [...sortedIds],
                    i = all.indexOf(menu.widget!);
                  if (i < all.length - 1) {
                    [all[i], all[i + 1]] = [all[i + 1], all[i]];
                    void persistOrder(all);
                  }
                  setMenu(null);
                }}
              >
                <ArrowDown size={15} />
                Move down
              </button>
              <button
                role="menuitem"
                onClick={() => {
                  void persistOrder(widgetIds);
                  setMenu(null);
                }}
              >
                <RotateCcw size={15} />
                Reset layout
              </button>
            </>
          )}
        </div>
      )}
      {selection && (
        <button
          className="selection-ask"
          style={{ left: selection.x, top: selection.y }}
          onMouseDown={(e) => e.preventDefault()}
          onMouseUp={(e) => e.stopPropagation()}
          onClick={() => addContexts(selection.items)}
        >
          <Sparkles size={13} />
          Ask AI
        </button>
      )}
      {drag.drag && (
        <div
          className="drag-ghost"
          style={{
            transform: `translate(${drag.drag.x}px,${drag.drag.y}px) rotate(${drag.drag.rotation}deg)`,
          }}
        >
          <span className="drag-ghost-grid" />
          <span>
            <GripVertical size={14} />
            {drag.drag.label}
          </span>
          <span className="drag-ghost-lines">
            <i />
            <i />
            <i />
          </span>
        </div>
      )}
      {dialog === "profile" && profile && questionnaire && (
        <ProfileEditor
          profile={profile}
          questionnaire={questionnaire}
          onboard={!profile.complete}
          onClose={() => setDialog(null)}
          onSaved={(p) => {
            setProfile(p);
            setSuggestion("");
            void load();
          }}
        />
      )}
      {dialog === "holdings" && dashboard && (
        <HoldingsEditor
          holdings={dashboard.holdings}
          cash={dashboard.cash}
          onClose={() => setDialog(null)}
          onSaved={() => void load()}
        />
      )}
      {SHOW_OKX_CONNECTION && dialog === "connections" && dashboard && (
        <Connections
          dashboard={dashboard}
          onClose={() => setDialog(null)}
          onSaved={() => void load()}
        />
      )}
      {dialog === "help" && <Help onClose={() => setDialog(null)} />}
      {dialog === "reset" && (
        <Modal title="Reset demo workspace?" onClose={() => setDialog(null)}>
          <p className="dialog-copy">
            Your demo holdings, preferences, layout and conversations will
            return to their starting state.
          </p>
          <div className="modal-footer">
            <Button onClick={() => setDialog(null)}>Cancel</Button>
            <span className="spacer" />
            <Button className="primary" onClick={() => void reset()}>
              Reset demo
            </Button>
          </div>
        </Modal>
      )}
      {method && (
        <Modal title={method.title} onClose={() => setMethod(null)}>
          <div className="method-content">
            <dl>
              <dt>Method</dt>
              <dd>{method.method.name}</dd>
              <dt>Version</dt>
              <dd>{method.method.version}</dd>
              {visibleDataSource(method.source) && (
                <>
                  <dt>Source</dt>
                  <dd>{visibleDataSource(method.source)}</dd>
                </>
              )}
              <dt>Data as of</dt>
              <dd>{dateLabel(method.data_as_of)}</dd>
              {method.analysis_window && (
                <>
                  <dt>Analysis window</dt>
                  <dd>{method.analysis_window.years}Y · {dateLabel(method.analysis_window.start)} — {dateLabel(method.analysis_window.end)}</dd>
                </>
              )}
              <dt>Snapshot</dt>
              <dd>{method.snapshot_id}</dd>
            </dl>
            <ul>
              {method.method.assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </div>
        </Modal>
      )}
    </div>
  );
}
