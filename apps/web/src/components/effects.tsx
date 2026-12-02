import { type ReactNode } from "react";

export function FlapNumber({ value }: { value: string }) {
  return (
    <span className="flap-number" aria-label={value}>
      {value.split("").map((char, index) => (
        <span
          key={`${index}-${char}`}
          className={/\d/.test(char) ? "flap-digit" : "flap-symbol"}
          aria-hidden="true"
        >
          {char}
        </span>
      ))}
    </span>
  );
}

export function Spotlight({ children, className = "" }: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`spotlight ${className}`} data-spotlight>{children}</div>;
}
