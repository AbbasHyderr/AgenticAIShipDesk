import type { Beat, TriageResult } from "../types";
import { actionWords, deskWhyWords, lookupSentence } from "./words";

export type LookupState = "idle" | "waiting" | "done" | "not_needed";

export type StageView = {
  activeCarrier: string | null;
  deskWhy: string;
  history: LookupState;
  calendar: LookupState;
  historySummary: string;
  calendarSummary: string;
  recommendation: TriageResult | null;
  draft: boolean;
  awaiting: boolean;
  refused: boolean;
  done: boolean;
  decision: string | null;
  approver: string | null;
  decidedAt: string | null;
  halted: string | null;
  denied: string[];
  story: string[];
  fallback: boolean;
};

export function emptyStage(): StageView {
  return {
    activeCarrier: null,
    deskWhy: "",
    history: "idle",
    calendar: "idle",
    historySummary: "",
    calendarSummary: "",
    recommendation: null,
    draft: true,
    awaiting: false,
    refused: false,
    done: false,
    decision: null,
    approver: null,
    decidedAt: null,
    halted: null,
    denied: [],
    story: [],
    fallback: false,
  };
}

function lineFor(beat: Beat): string {
  const p = beat.payload || {};
  switch (beat.kind) {
    case "case_accepted":
      return `Case accepted — ${p.shipment_id || "shipment"}`;
    case "desk_selected":
      {
      const why = deskWhyWords(p);
      return `${p.desk || p.carrier} desk takes it${why ? ` — ${why}` : ""}`;
    }
    case "lookup_started":
      return "Lookups started";
    case "lookup_finished":
      return `${p.label || p.tool}: ${lookupSentence(String(p.tool), String(p.summary || "done"), p.result as Record<string, unknown>)}`;
    case "lookup_skipped":
      return `${p.label || p.tool}: not needed`;
    case "recommendation":
      return `Draft recommendation — ${actionWords((p.triage_result as TriageResult)?.recommended_action)}`;
    case "awaiting_approval":
      return "Waiting for you — approve or reject";
    case "decision_recorded":
      return `Decision recorded — ${p.decision === "approved" ? "approved" : p.decision === "rejected" ? "rejected" : p.decision}${p.approver ? ` by ${p.approver}` : ""}`;
    case "halted":
      return `Stopped by the kill switch — ${p.reason || "no reason given"}`;
    case "tool_denied":
      return `Blocked: ${p.desk || "this desk"} may not use ${p.tool}`;
    case "refused":
      return String(p.reason || "Needs a person — suspicious wording");
    case "case_done":
      return "Case done";
    default:
      return beat.kind;
  }
}

export function applyBeat(view: StageView, beat: Beat): StageView {
  const next = { ...view, story: [...view.story, lineFor(beat)] };
  const p = beat.payload || {};
  switch (beat.kind) {
    case "desk_selected":
      next.activeCarrier = String(p.carrier || "");
      next.deskWhy = deskWhyWords(p);
      break;
    case "lookup_started": {
      const tools = (p.tools as string[]) || [];
      if (tools.includes("get_shipment_history")) next.history = "waiting";
      if (tools.includes("check_customs_calendar")) next.calendar = "waiting";
      break;
    }
    case "lookup_finished":
      if (p.tool === "get_shipment_history") {
        next.history = "done";
        next.historySummary = lookupSentence("get_shipment_history", String(p.summary || "found"), p.result as Record<string, unknown>);
      }
      if (p.tool === "check_customs_calendar") {
        next.calendar = "done";
        next.calendarSummary = lookupSentence("check_customs_calendar", String(p.summary || "done"), p.result as Record<string, unknown>);
      }
      break;
    case "lookup_skipped":
      if (p.tool === "get_shipment_history") next.history = "not_needed";
      if (p.tool === "check_customs_calendar") next.calendar = "not_needed";
      break;
    case "recommendation":
      next.recommendation = (p.triage_result as TriageResult) || null;
      next.draft = p.draft !== false;
      if ((p.flags as Record<string, unknown> | undefined)?.live_fallback) next.fallback = true;
      break;
    case "awaiting_approval":
      next.awaiting = true;
      next.recommendation = (p.triage_result as TriageResult) || next.recommendation;
      next.draft = true;
      break;
    case "tool_denied":
      next.denied = [...next.denied, String(p.tool || "")];
      if (p.tool === "get_shipment_history") next.history = "not_needed";
      if (p.tool === "check_customs_calendar") next.calendar = "not_needed";
      break;
    case "halted":
      next.halted = String(p.reason || "Stopped by the kill switch");
      next.awaiting = false;
      break;
    case "decision_recorded":
      next.decision = String(p.decision || "");
      next.approver = p.approver ? String(p.approver) : null;
      next.decidedAt = p.decided_at ? String(p.decided_at) : null;
      next.awaiting = false;
      next.draft = false;
      break;
    case "refused":
      next.refused = true;
      next.recommendation = (p.triage_result as TriageResult) || next.recommendation;
      next.draft = false;
      break;
    case "case_done":
      next.done = true;
      next.awaiting = false;
      next.draft = false;
      if (p.decision) next.decision = String(p.decision);
      if (p.triage_result) next.recommendation = p.triage_result as TriageResult;
      if (p.final) next.draft = false;
      break;
  }
  return next;
}

export function stageFromBeats(beats: Beat[], upTo?: number): StageView {
  const slice = typeof upTo === "number" ? beats.slice(0, upTo + 1) : beats;
  return slice.reduce((v, b) => applyBeat(v, b), emptyStage());
}

export const SPEED_MS = { instant: 0, normal: 700, slow: 1400 } as const;
