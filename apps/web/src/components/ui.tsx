import {
  useEffect,
  useRef,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { X, Activity, LoaderCircle } from "lucide-react";

export function visibleDataSource(source?: string): string | undefined {
  return source && !/^yahoo(?:\s+finance)?$/i.test(source.trim())
    ? source
    : undefined;
}

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="brand" aria-label={compact ? "Risk Desk" : undefined}>
      <span className="rd-neon-logo" data-neon-logo aria-hidden="true" />
      {!compact && (
        <span>
          RISK<span className="brand-light">DESK</span>
          <span className="brand-dot">.</span>
        </span>
      )}
    </div>
  );
}
export function Button({
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={`button ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
export function IconButton({
  label,
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <Button
      aria-label={label}
      className={`icon-button ${className}`}
      {...props}
    >
      {children}
    </Button>
  );
}
export function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={`modal ${wide ? "modal-wide" : ""}`}
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          const r = event.currentTarget.getBoundingClientRect();
          if (
            event.clientX < r.left ||
            event.clientX > r.right ||
            event.clientY < r.top ||
            event.clientY > r.bottom
          )
            onClose();
        }
      }}
      aria-label={title}
    >
      <div className="modal-header">
        <h2>{title}</h2>
        <IconButton label="Close dialog" onClick={onClose}>
          <X size={19} />
        </IconButton>
      </div>
      {children}
    </dialog>
  );
}
export function Status({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "good" | "warn" | "bad";
}) {
  return (
    <span className={`status status-${tone}`}>
      <span className="status-dot" />
      {children}
    </span>
  );
}
export function Spinner() {
  return <LoaderCircle className="spinner" size={16} aria-label="Loading" />;
}
export function Empty({
  title,
  action,
  onAction,
}: {
  title: string;
  action?: string;
  onAction?: () => void;
}) {
  return (
    <div className="empty-state">
      <Activity size={25} />
      <span>{title}</span>
      {action && <Button onClick={onAction}>{action}</Button>}
    </div>
  );
}
export function ErrorNotice({
  error,
  onRetry,
}: {
  error: string;
  onRetry?: () => void;
}) {
  return (
    <div className="error-notice" role="alert">
      <span>{error}</span>
      {onRetry && <Button onClick={onRetry}>Retry</Button>}
    </div>
  );
}
export const number = (
  value: number | null | undefined,
  format: "currency" | "percent" | "number" = "number",
) =>
  value == null || !Number.isFinite(value)
    ? "—"
    : new Intl.NumberFormat(
        "en-US",
        format === "currency"
          ? { style: "currency", currency: "USD", maximumFractionDigits: 2 }
          : format === "percent"
            ? { style: "percent", maximumFractionDigits: 2 }
            : { maximumFractionDigits: 4 },
      ).format(value);
export const dateLabel = (value: string | null | undefined) => {
  if (!value) return "Not available";
  const d = new Date(value);
  return Number.isNaN(d.valueOf())
    ? value
    : new Intl.DateTimeFormat("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      }).format(d);
};
