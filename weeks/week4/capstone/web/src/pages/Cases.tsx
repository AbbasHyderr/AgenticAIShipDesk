import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { dismissCase, getCases } from "../api";
import StatusPill from "../components/StatusPill";
import { actionWords, eventWords } from "../lib/words";
import type { CaseListItem } from "../types";

const BUCKETS = [
  { id: "all", label: "All" },
  { id: "working", label: "Working" },
  { id: "waiting", label: "Needs you" },
  { id: "stalled", label: "Stopped" },
  { id: "done", label: "Done" },
] as const;

export default function Cases() {
  const [cases, setCases] = useState<CaseListItem[]>([]);
  const [bucket, setBucket] = useState<(typeof BUCKETS)[number]["id"]>("all");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void getCases(80)
      .then((r) => setCases(r.cases))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  const sorted = [...cases].sort((a, b) => caseTime(b).localeCompare(caseTime(a)));
  const filtered =
    bucket === "all" ? sorted : sorted.filter((c) => (c.bucket || "working") === bucket);

  return (
    <div>
      <h1>Cases</h1>
      <p className="lede">
        Open cases and ones waiting for your approval. Approvals stay here after a
        refresh. Stopped means a run was cut off before it finished; open it to run it again.
      </p>

      <div className="tabs">
        {BUCKETS.map((b) => (
          <button
            key={b.id}
            type="button"
            className={bucket === b.id ? "active" : ""}
            onClick={() => setBucket(b.id)}
          >
            {b.label}
          </button>
        ))}
      </div>

      {bucket === "stalled" && filtered.length > 0 && (
        <div className="row" style={{ marginBottom: "0.75rem" }}>
          <button
            type="button"
            className="btn"
            onClick={() =>
              void Promise.all(filtered.map((c) => dismissCase(c.thread_id))).then(() =>
                getCases(80).then((r) => setCases(r.cases)),
              )
            }
          >
            Dismiss all stopped
          </button>
          <span className="caption">Removes these cut-off cases. Finished cases are kept.</span>
        </div>
      )}

      {error && <div className="panel">{error}</div>}

      {filtered.length === 0 ? (
        <div className="empty">
          No cases yet.{" "}
          <Link to="/new" style={{ color: "var(--accent)" }}>
            Try a sample
          </Link>
          .
        </div>
      ) : (
        <div className="case-list">
          {filtered.map((c) => (
            <Link key={c.thread_id} className="case-row case-row-simple" to={`/case/${c.thread_id}`}>
              <div>
                <strong>{c.event?.shipment_id || "Shipment"}</strong>
                <div className="caption">
                  {carrierLabel(c.event?.carrier)}
                  {c.event?.event_code ? ` · ${eventWords(c.event.event_code)}` : ""}
                  {caseTime(c) ? ` · ${formatTime(caseTime(c))}` : ""}
                  {` · #${c.thread_id.slice(-4)}`}
                </div>
                {c.triage_result && (
                  <div className="case-outcome">
                    {actionWords(c.triage_result.recommended_action)}
                    {c.triage_result.is_false_positive ? " · false alarm" : ""}
                  </div>
                )}
              </div>
              <StatusPill
                tone={
                  c.bucket === "waiting" || c.bucket === "stalled"
                    ? "warn"
                    : c.bucket === "done"
                      ? "ok"
                      : "accent"
                }
              >
                {c.bucket === "waiting"
                  ? "Needs you"
                  : c.bucket === "stalled"
                    ? "Stopped"
                    : c.bucket === "done"
                      ? "Done"
                      : "Working"}
              </StatusPill>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function carrierLabel(c?: string) {
  return (
    {
      dhl: "DHL",
      maersk: "Maersk",
      regional_ground: "Regional ground",
    } as Record<string, string>
  )[c || ""] || c || "—";
}

function caseTime(c: CaseListItem): string {
  return c.ingested_at || c.beats?.[0]?.at || "";
}

function formatTime(iso: string) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}
