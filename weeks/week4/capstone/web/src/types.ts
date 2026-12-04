export type Carrier = "dhl" | "maersk" | "regional_ground";

export type Beat = {
  id: string;
  kind: string;
  at: string;
  payload: Record<string, unknown>;
};

export type TriageResult = {
  shipment_id: string;
  exception_type: string;
  is_false_positive: boolean;
  confidence: number;
  recommended_action: string;
  reasoning: string;
};

export type ExceptionEvent = {
  shipment_id: string;
  carrier: Carrier;
  event_code: string;
  raw_payload: Record<string, unknown>;
};

export type CaseSnapshot = {
  thread_id?: string;
  status?: string;
  interrupted?: boolean;
  stalled?: boolean;
  triage_result?: TriageResult | null;
  beats?: Beat[];
  trace_id?: string | null;
  review?: "quick_check" | "careful_review" | null;
  savings_pct?: number | null;
  event?: ExceptionEvent | null;
  routing?: Record<string, unknown> | null;
  tool_timing?: Record<string, unknown> | null;
  human_decision?: string | null;
  interrupts?: unknown[];
};

export type CaseListItem = {
  thread_id: string;
  ingest_id?: string | null;
  ingested_at?: string | null;
  event?: ExceptionEvent | null;
  status?: string;
  interrupted?: boolean;
  stalled?: boolean;
  triage_result?: TriageResult | null;
  beats?: Beat[];
  bucket?: string;
  trace_id?: string | null;
};

export type Health = {
  ok: boolean;
  storage?: string;
  checkpointer?: string;
  live_ready?: boolean;
  version?: string;
};

export type Speed = "instant" | "normal" | "slow";
