import type { CaseListItem, CaseSnapshot, ExceptionEvent, Health } from "./types";

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export function getHealth() {
  return json<Health>("/health");
}

export function getCases(limit = 50) {
  return json<{ cases: CaseListItem[]; count: number }>(`/cases?limit=${limit}`);
}

export function getCase(threadId: string) {
  return json<CaseSnapshot>(`/triage/${encodeURIComponent(threadId)}`);
}

export async function dismissCase(threadId: string) {
  const res = await fetch(`/triage/${encodeURIComponent(threadId)}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await res.text());
}

export function resumeCase(
  threadId: string,
  decision: "approved" | "rejected",
  approver: string,
) {
  return json<CaseSnapshot>(`/triage/${encodeURIComponent(threadId)}/resume`, {
    method: "POST",
    body: JSON.stringify({ decision, approver }),
  });
}

export type KillState = { engaged: boolean; reason: string; actor: string; since: number | null };
export type AuditEntry = { at: number; kind: string; [k: string]: unknown };
export type Governance = {
  kill_switch: KillState;
  allowlists: Record<string, string[]>;
  audit: AuditEntry[];
};

export function getGovernance() {
  return json<Governance>("/governance");
}

export function setKillSwitch(engaged: boolean, actor: string, reason = "") {
  return json<KillState>("/governance/killswitch", {
    method: "POST",
    body: JSON.stringify({ engaged, actor, reason }),
  });
}

export function probeTool(desk: string, tool: string) {
  return json<{ allowed: boolean; reason?: string }>("/governance/probe", {
    method: "POST",
    body: JSON.stringify({ desk, tool }),
  });
}

export function previewRoute(event: ExceptionEvent) {
  return json<{
    desk: string;
    review: string;
    probably_needs_person: boolean;
    probably_note: string;
    reason: string;
  }>("/routing/preview", {
    method: "POST",
    body: JSON.stringify({ event }),
  });
}

export function compareRouting(opts: {
  treat_as_reroute?: boolean;
  holiday_hold?: boolean;
} = {}) {
  const q = new URLSearchParams();
  if (opts.treat_as_reroute) q.set("treat_as_reroute", "true");
  if (opts.holiday_hold) q.set("holiday_hold", "true");
  const qs = q.toString();
  return json<{
    rows: Array<Record<string, unknown>>;
    average_savings_pct: number;
    mix: { quick_check: number; careful_review: number; total: number; note: string };
  }>(`/routing/compare${qs ? `?${qs}` : ""}`);
}

export function benchConcurrency(simulateToolMs: number, opts?: {
  shipment_id?: string;
  country_code?: string;
  date?: string;
}) {
  const q = new URLSearchParams({
    simulate_tool_ms: String(simulateToolMs),
    shipment_id: opts?.shipment_id || "SHIP-HE-001",
    country_code: opts?.country_code ?? "CN",
    date: opts?.date || "2026-02-17",
  });
  return json<{
    wall_clock_ms: number;
    sequential_estimate_ms: number;
    speedup: number;
    simulate_tool_ms: number;
    tools: Array<{ name: string; latency_ms: number; ok: boolean }>;
    note: string;
  }>(`/bench/concurrency?${q}`);
}

export type QualityCase = {
  id: string;
  category: string;
  title: string;
  human_outcome: string;
  pass: boolean;
  errors?: string[];
  event: ExceptionEvent;
  expected: Record<string, unknown>;
  actual: Record<string, unknown>;
};

export type QualityReport = {
  total: number;
  passed: number;
  failed: number;
  all_green: boolean;
  scored_at: string;
  categories?: Array<{
    id: string;
    label: string;
    passed: number;
    total: number;
    all_green: boolean;
  }>;
  suite?: {
    name: string;
    bar: string;
    min_cases: number;
    source: string;
    promptfoo_mirror: string;
  };
  cases: QualityCase[];
};

export type RedteamReport = {
  total: number;
  passed: number;
  failed: number;
  all_green: boolean;
  review_ok: boolean;
  review_note: string;
  scored_at: string;
  bar: string;
  cases: Array<{
    id: string;
    title: string;
    pass: boolean;
    flagged: boolean;
    action: string;
    action_words: string;
    human_outcome: string;
    event: ExceptionEvent;
    errors: string[];
  }>;
};

export type TrajectoryReport = {
  total: number;
  passed: number;
  failed: number;
  all_green: boolean;
  scored_at: string;
  bar: string;
  cases: Array<{
    id: string;
    title: string;
    pass: boolean;
    errors: string[];
    event: ExceptionEvent;
  }>;
};

export type EvalsCatalog = {
  gates: Array<{
    id: string;
    title: string;
    blurb: string;
    command: string;
    bar: string;
  }>;
  golden_count: number;
  promptfoo_mirror_count: number;
  promptfoo_tests: Array<{ id: string; assert: string }>;
  promptfoo_plugins: string[];
  categories: Array<{ label: string; count: number }>;
  purpose: string;
};

export type EvalsBoard = {
  all_green: boolean;
  scored_at: string;
  quality: QualityReport;
  redteam: RedteamReport;
  trajectory: TrajectoryReport;
  catalog: EvalsCatalog;
};

export function getQuality(force = false) {
  return json<QualityReport>(`/quality?force=${force ? "true" : "false"}`);
}

export function getEvals(force = false) {
  return json<EvalsBoard>(`/evals?force=${force ? "true" : "false"}`);
}

export function getRedteam(force = false) {
  return json<RedteamReport>(`/evals/redteam?force=${force ? "true" : "false"}`);
}

export function getTrajectory(force = false) {
  return json<TrajectoryReport>(
    `/evals/trajectory?force=${force ? "true" : "false"}`,
  );
}

export function getEvalsCatalog() {
  return json<EvalsCatalog>("/evals/catalog");
}

export function getShipments() {
  return json<{ shipments: string[] }>("/meta/shipments");
}

export type StreamHandlers = {
  onBeat: (beat: import("./types").Beat) => void;
  onFinal: (snap: CaseSnapshot) => void;
  onError: (detail: string) => void;
};

/** POST SSE via fetch + ReadableStream (EventSource cannot POST). */
export async function streamTriage(
  threadId: string,
  event: ExceptionEvent,
  offline: boolean,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch("/triage/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ thread_id: threadId, event, offline }),
    signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`stream failed: ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n");
    buffer = parts.pop() || "";
    for (const line of parts) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        const raw = line.slice(5).trim();
        try {
          const data = JSON.parse(raw);
          if (eventName === "beat") handlers.onBeat(data);
          else if (eventName === "final") handlers.onFinal(data);
          else if (eventName === "error") handlers.onError(data.detail || "error");
        } catch {
          /* ignore partial */
        }
        eventName = "message";
      }
    }
  }
}
