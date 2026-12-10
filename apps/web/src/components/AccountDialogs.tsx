import { useState } from "react";
import { Plus, Trash2, RefreshCw, Link2 } from "lucide-react";
import { api, json } from "../api";
import type { Dashboard, Holding } from "../types";
import {
  Button,
  IconButton,
  Modal,
  ErrorNotice,
  Spinner,
  dateLabel,
  Status,
} from "./ui";

const DECIMAL_DRAFT = /^\d*\.?\d*$/;
const DECIMAL_VALUE = /^(?:\d+\.?\d*|\.\d+)$/;

function decimalInputValue(value: number): string {
  return value.toLocaleString("en-US", {
    useGrouping: false,
    maximumSignificantDigits: 21,
  });
}

function isValidAmount(value: string): boolean {
  const amount = Number(value);
  return DECIMAL_VALUE.test(value) && Number.isFinite(amount)
    && amount >= 0 && amount <= 1e12
    && !(amount === 0 && /[1-9]/.test(value));
}

export function HoldingsEditor({
  holdings,
  cash,
  onClose,
  onSaved,
}: {
  holdings: Holding[];
  cash: number;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [rows, setRows] = useState(
      holdings.map((h) => ({ symbol: h.symbol, quantity: decimalInputValue(h.quantity) })),
    ),
    [cashValue, setCash] = useState(decimalInputValue(cash)),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function save() {
    setError("");
    setBusy(true);
    try {
      if (
        rows.some(
          (r) =>
            !r.symbol.trim() ||
            !isValidAmount(r.quantity),
        )
      )
        throw Error("Enter each symbol and a quantity between 0 and 1 trillion.");
      if (!isValidAmount(cashValue))
        throw Error("Enter a cash balance between 0 and 1 trillion USD.");
      await api(
        "/holdings",
        json("PUT", {
          positions: rows.map((r) => ({
            symbol: r.symbol.trim().toUpperCase(),
            quantity: Number(r.quantity),
          })),
          cash: Number(cashValue),
        }),
      );
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="Edit holdings" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="holding-editor">
          {rows.map((r, i) => (
            <div className="holding-input-row" key={i}>
              <label>
                Symbol
                <input
                  aria-label={`Symbol ${i + 1}`}
                  value={r.symbol}
                  onChange={(e) =>
                    setRows(
                      rows.map((x, n) =>
                        n === i ? { ...x, symbol: e.target.value } : x,
                      ),
                    )
                  }
                  placeholder="AAPL"
                  required
                />
              </label>
              <label>
                Quantity
                <input
                  aria-label={`Quantity ${i + 1}`}
                  type="text"
                  inputMode="decimal"
                  pattern={DECIMAL_VALUE.source}
                  value={r.quantity}
                  onChange={(e) => {
                    const value = e.target.value;
                    if (!DECIMAL_DRAFT.test(value)) return;
                    setRows(
                      rows.map((x, n) =>
                        n === i ? { ...x, quantity: value } : x,
                      ),
                    );
                  }}
                  required
                />
              </label>
              <IconButton
                label={`Remove holding ${i + 1}`}
                onClick={() => setRows(rows.filter((_, n) => n !== i))}
              >
                <Trash2 size={16} />
              </IconButton>
            </div>
          ))}
          <Button
            onClick={() => setRows([...rows, { symbol: "", quantity: "" }])}
          >
            <Plus size={15} />
            Add holding
          </Button>
          <label className="form-label">
            Cash · USD
            <input
              type="text"
              inputMode="decimal"
              pattern={DECIMAL_VALUE.source}
              value={cashValue}
              onChange={(e) => {
                if (DECIMAL_DRAFT.test(e.target.value)) setCash(e.target.value);
              }}
              required
            />
          </label>
        </div>
        {error && <ErrorNotice error={error} />}
        <div className="modal-footer">
          <span className="spacer" />
          <Button type="submit" className="primary" disabled={busy}>
            {busy && <Spinner />}Save holdings
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function Connections({
  dashboard,
  onClose,
  onSaved,
}: {
  dashboard: Dashboard;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [apiKey, setKey] = useState(""),
    [secret, setSecret] = useState(""),
    [passphrase, setPassphrase] = useState(""),
    [region, setRegion] = useState("global"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(""),
    [connectionStatus, setConnectionStatus] = useState<string | null>(null);
  const existing = dashboard.connections.find(
    (c) => c.provider?.toLowerCase() === "okx",
  );
  const status = connectionStatus ?? existing?.status ?? "Not configured";
  async function connect() {
    setBusy("connect");
    setError("");
    try {
      const result = await api<{ status: string }>(
        "/connections/okx",
        json("POST", {
          api_key: apiKey,
          secret_key: secret,
          passphrase,
          region,
        }),
      );
      setKey("");
      setSecret("");
      setPassphrase("");
      setConnectionStatus(result.status);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function sync() {
    setBusy("sync");
    setError("");
    try {
      const result = await api<{ status: string }>(
        "/connections/okx/sync",
        json("POST"),
      );
      setConnectionStatus(result.status);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  return (
    <Modal title="Connections" onClose={onClose}>
      <div className="connection-header">
        <span className="exchange-mark">OKX</span>
        <Status
          tone={
            status === "connected"
              ? "good"
              : status === "configured"
                ? "warn"
                : "neutral"
          }
        >
          {status.charAt(0).toUpperCase() + status.slice(1)}
        </Status>
      </div>
      {existing?.last_synced_at && (
        <div className="metadata">{dateLabel(existing.last_synced_at)}</div>
      )}
      <form
        className="connection-form"
        onSubmit={(e) => {
          e.preventDefault();
          void connect();
        }}
      >
        <label>
          API key
          <input
            type="password"
            autoComplete="off"
            value={apiKey}
            onChange={(e) => setKey(e.target.value)}
            required
          />
        </label>
        <label>
          Secret key
          <input
            type="password"
            autoComplete="off"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            required
          />
        </label>
        <label>
          Passphrase
          <input
            type="password"
            autoComplete="off"
            value={passphrase}
            onChange={(e) => setPassphrase(e.target.value)}
            required
          />
        </label>
        <label>
          Region
          <select value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="global">Global</option>
            <option value="us">United States</option>
            <option value="eea">European Economic Area</option>
          </select>
        </label>
        {error && <ErrorNotice error={error} />}
        <div className="modal-footer">
          <Button
            onClick={() => void sync()}
            disabled={!!busy || (!existing && !connectionStatus)}
          >
            {busy === "sync" ? <Spinner /> : <RefreshCw size={15} />}Sync
          </Button>
          <span className="spacer" />
          <Button className="primary" type="submit" disabled={!!busy}>
            {busy === "connect" ? <Spinner /> : <Link2 size={15} />}Save
            credentials
          </Button>
        </div>
      </form>
    </Modal>
  );
}
export function Help({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="Workspace guide" onClose={onClose}>
      <div className="help-content">
        <section>
          <h3>Ask about anything</h3>
          <p>
            Right-click portfolio content and choose Ask AI, or drag a card
            handle into the advisor. Select text to quote it. References stay
            attached to the version you selected.
          </p>
        </section>
        <section>
          <h3>Your workspace</h3>
          <p>
            Drag a card handle onto another card to reorder. Open its menu for
            keyboard controls. Your layout is saved to your account.
          </p>
        </section>
        <section>
          <h3>Advisor</h3>
          <p>
            Enter sends, Shift + Enter adds a line. Tab accepts a grey suggested
            question; it never sends it. The microphone inserts an editable
            transcript. The plus button attaches images. Drag an uploaded image
            into the composer to ask about it again. Public HTTPS images in
            advisor messages can also be selected. Other image links are shared
            as text, without analyzing their pixels.
          </p>
        </section>
        <section>
          <h3>Holdings and proposals</h3>
          <p>
            Actual holdings, targets and proposed allocations are separate.
            Saving a proposal as a target does not place trades or change your
            holdings.
          </p>
        </section>
        <section>
          <h3>Charts and sources</h3>
          <p>
            Backtests are hypothetical calculations. Scenario percentiles
            describe simulated samples, not calibrated probabilities or promised
            returns. Open a chart's Method menu to inspect its assumptions.
            Cached data keeps its original data date.
          </p>
        </section>
        <section>
          <h3>Preferences and reviews</h3>
          <p>
            Edit investment preferences in Settings. Monthly and quarterly
            review dates follow your last completed portfolio review. The bell
            shows due reviews and allocation drift beyond your chosen threshold.
            Allocation charts and drift compare invested assets, excluding cash.
            Account value and holdings-table weights include cash. Drift is
            unavailable when quotes are incomplete. Turn drift alerts off in
            Settings. External notifications and trade execution are not
            enabled.
          </p>
        </section>
      </div>
    </Modal>
  );
}
