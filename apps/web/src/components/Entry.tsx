import type { ReactNode } from "react";
import { ArrowUpRight, Plus } from "lucide-react";
import { ErrorNotice, Logo } from "./ui";

export function EntryShell({
  children,
  variant = "landing",
  action,
}: {
  children: ReactNode;
  variant?: "landing" | "onboard";
  action?: ReactNode;
}) {
  return (
    <main className={`entry-page entry-page--${variant}`}>
      <canvas
        className="entry-finance-field"
        data-finance-field
        aria-hidden="true"
      />
      <header className="entry-top">
        <div className="entry-brand">
          <Logo />
        </div>
        {action ?? (
          <span className="entry-coordinate">PORTFOLIO INTELLIGENCE</span>
        )}
      </header>
      <div className="entry-grid">
        <section className="entry-content">{children}</section>
        <aside
          className="entry-preview"
          data-portfolio-preview
          aria-label="Illustrative portfolio preview"
        />
      </div>
      <footer className="entry-footer">
        <span>RESEARCH. ALLOCATE. REFINE.</span>
        <span>01 / RISK DESK</span>
      </footer>
    </main>
  );
}

export function Entry({
  error,
  onRetry,
}: {
  error: string;
  onRetry: () => void;
}) {
  return (
    <EntryShell>
      <div className="entry-eyebrow">
        <span />
        RISK DESK / WORKSPACE
      </div>
      <h1
        className="entry-headline"
        data-scramble-group
        aria-label="Clarity in every position."
      >
        <span data-scramble-text="Clarity in" aria-hidden="true">
          Clarity in
        </span>
        <span
          className="entry-accent"
          data-scramble-text="every position."
          aria-hidden="true"
        >
          every position.
        </span>
      </h1>
      <div className="entry-rule" />
      <div className="entry-actions">
        <a className="button primary" href="/api/auth/login">
          Sign in
          <ArrowUpRight size={18} />
        </a>
        <a className="button" href="/api/auth/register">
          Create account
          <Plus size={17} />
        </a>
      </div>
      {error && <ErrorNotice error={error} onRetry={onRetry} />}
    </EntryShell>
  );
}
