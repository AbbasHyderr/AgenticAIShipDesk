import type { TriageResult } from "../types";

export function actionWords(a?: string) {
  return (
    {
      no_action: "Do nothing",
      notify_customer: "Notify the customer",
      escalate_carrier: "Escalate to the carrier",
      recommend_reroute: "Recommend a reroute",
      needs_human_review: "Needs a person",
    } as Record<string, string>
  )[a || ""] || a || "—";
}

export function exceptionWords(t?: string) {
  return (
    {
      customs_hold: "Customs hold",
      missed_scan: "Missed scan",
      cold_chain: "Cold-chain problem",
      carrier_delay: "Carrier delay",
      other: "Something unusual",
    } as Record<string, string>
  )[t || ""] || t || "—";
}

export function eventWords(code?: string) {
  return (
    {
      HE: "Customs hold",
      XL: "Late / exception",
      AD: "Appointment miss",
    } as Record<string, string>
  )[code || ""] || code || "";
}

const WHY_BY_LABEL: Record<string, string> = {
  clear_false_positive: "Customs hold in a holiday-prone country — a quick check should do.",
  clear_routine: "Routine exception — a quick check should do.",
  uncertain: "Not clear-cut — this one gets a careful review.",
  high_stakes_reroute: "A reroute is on the table — higher stakes, so a careful review.",
  prior_human_review: "A person reviewed this shipment before — careful review.",
};

/** Plain sentence for why this desk/path was chosen (from routing, not raw rule text). */
export function deskWhyWords(payload: Record<string, unknown>): string {
  const routing = payload.routing as Record<string, unknown> | undefined;
  const label = String(routing?.heuristic_label || "");
  return WHY_BY_LABEL[label] || String(payload.why || "");
}

/** One sentence per lookup result. */
export function lookupSentence(
  tool: string,
  summary: string,
  result?: Record<string, unknown>,
): string {
  if (tool === "get_shipment_history") {
    return summary === "not found"
      ? "No record of this shipment in the system."
      : "Found this shipment's scan history.";
  }
  if (tool === "check_customs_calendar") {
    if (summary === "holiday") {
      const note = typeof result?.note === "string" ? result.note : "";
      return note || "Customs holiday on that date — delays are expected.";
    }
    return "Ordinary day — no customs holiday.";
  }
  return summary;
}

/** Replace engineering phrasing in the recommendation reason with plain words. */
export function reasonWords(rec: TriageResult): string {
  const r = rec.reasoning || "";
  if (/Forced recommend_reroute/i.test(r))
    return "This shipment is flagged as needing a reroute, so a person has to confirm it.";
  if (/No strong offline rule/i.test(r))
    return "No clear rule fits this one, so it needs a person to look at it.";
  if (/not found in fixtures/i.test(r))
    return "We couldn't find this shipment in the system, so a person needs to check it.";
  return r;
}
