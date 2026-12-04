import type { ReactNode } from "react";

export default function StatusPill({
  tone = "default",
  children,
}: {
  tone?: "default" | "ok" | "warn" | "danger" | "accent";
  children: ReactNode;
}) {
  return <span className={`pill ${tone === "default" ? "" : tone}`}>{children}</span>;
}
