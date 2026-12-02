import type { RunEvent } from "./types";

let csrfToken = "";
export function setCsrfToken(value: string) {
  csrfToken = value;
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  if (options.method && !["GET", "HEAD"].includes(options.method))
    headers.set("X-CSRF-Token", csrfToken);
  const response = await fetch(`/api${path}`, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (Array.isArray(data.detail)) {
        const validation = data.detail
          .filter((issue: { msg?: unknown }) => typeof issue.msg === "string")
          .slice(0, 3)
          .map((issue: { loc?: unknown[]; msg: string }) => {
            const key = issue.loc?.at(-1);
            const field =
              typeof key === "string"
                ? key
                    .replace(/_/g, " ")
                    .replace(/^api /, "API ")
                    .replace(/^./, (c) => c.toUpperCase())
                : "Input";
            const message = issue.msg
              .replace(/^String should have/, "Use")
              .replace(/^Input should be/, "Must be");
            return `${field}: ${message}.`;
          });
        if (validation.length) detail = validation.join(" ");
      }
    } catch {
      /* A proxy failure may not be JSON. */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export const json = (method: string, body?: unknown): RequestInit => ({
  method,
  ...(body === undefined ? {} : { body: JSON.stringify(body) }),
});
export function runEvents(
  runId: string,
  receive: (event: RunEvent) => void,
  connection: (state: "connected" | "reconnecting") => void,
) {
  let cursor = 0,
    source: EventSource | undefined,
    timer: ReturnType<typeof setTimeout> | undefined,
    closed = false;
  const types = [
    "run_started",
    "agent_status",
    "tool_started",
    "tool_completed",
    "tool_failed",
    "text_delta",
    "artifact_ready",
    "proposal_ready",
    "suggestion",
    "run_completed",
    "run_failed",
    "run_cancelled",
  ];
  function connect() {
    if (closed) return;
    source = new EventSource(
      `/api/runs/${encodeURIComponent(runId)}/events?after=${cursor}`,
      { withCredentials: true },
    );
    source.onopen = () => connection("connected");
    types.forEach((type) =>
      source!.addEventListener(type, (event: MessageEvent) => {
        const id = Number(event.lastEventId);
        if (Number.isFinite(id) && id <= cursor) return;
        let payload: Record<string, unknown>;
        try {
          payload = JSON.parse(event.data);
        } catch {
          return;
        }
        if (Number.isFinite(id)) cursor = id;
        receive({ id: cursor, type, payload });
        if (["run_completed", "run_failed", "run_cancelled"].includes(type)) {
          closed = true;
          source?.close();
        }
      }),
    );
    source.onerror = () => {
      source?.close();
      if (!closed) {
        connection("reconnecting");
        timer = setTimeout(connect, 2000);
      }
    };
  }
  connect();
  return () => {
    closed = true;
    source?.close();
    if (timer) clearTimeout(timer);
  };
}
