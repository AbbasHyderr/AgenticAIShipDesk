import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getCases } from "../api";
import type { CaseListItem } from "../types";
import { exceptionWords } from "../lib/words";

const LANES = [
  { key: "waiting", name: "Your turn" },
  { key: "working", name: "Working" },
  { key: "stalled", name: "Stopped" },
  { key: "done", name: "Done" },
] as const;

function carrierLabel(c?: string) {
  return (
    { dhl: "DHL", maersk: "Maersk", regional_ground: "Regional ground" } as Record<string, string>
  )[c || ""] || c || "Carrier";
}

function titleFor(c: CaseListItem) {
  if (c.stalled) return "Stopped before finishing";
  const refused = c.beats?.some((b) => b.kind === "refused");
  if (refused) return "Suspicious note blocked";
  if (c.triage_result) return exceptionWords(c.triage_result.exception_type);
  return "In progress";
}

export default function CaseQueue({ currentId, refreshKey }: { currentId?: string; refreshKey?: string }) {
  const [cases, setCases] = useState<CaseListItem[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let off = false;
    const load = () =>
      getCases(40)
        .then((r) => {
          if (!off) {
            setCases(r.cases);
            setFailed(false);
          }
        })
        .catch(() => {
          if (!off) setFailed(true);
        });
    void load();
    const id = window.setInterval(() => {
      if (!document.hidden) void load();
    }, 6000);
    return () => {
      off = true;
      window.clearInterval(id);
    };
  }, [currentId, refreshKey]);

  return (
    <aside className="queue" aria-label="Case queue">
      {failed && <div className="queue-empty">Can&apos;t reach the desk. Start the API and refresh.</div>}
      {!failed && cases === null && <div className="queue-empty">Loading…</div>}
      {cases &&
        LANES.map((lane) => {
          const items = cases.filter((c) => (c.bucket || "working") === lane.key);
          if (lane.key === "stalled" && items.length === 0) return null;
          return (
            <section key={lane.key} className="lane-group">
              <div className="lane-head">
                <span>{lane.name}</span>
                <span className={`lane-count ${lane.key}`}>{items.length}</span>
              </div>
              {items.length === 0 && lane.key !== "stalled" && (
                <div className="queue-empty small">Nothing here</div>
              )}
              {items.slice(0, lane.key === "done" ? 6 : 10).map((c) => (
                <Link
                  key={c.thread_id}
                  to={`/case/${c.thread_id}`}
                  className={`q-card ${lane.key} ${c.thread_id === currentId ? "current" : ""}`}
                >
                  <div className="q-top">
                    <span className="mono">{c.event?.shipment_id || "Shipment"}</span>
                  </div>
                  <div className="q-title">{titleFor(c)}</div>
                  <div className="q-sub">{carrierLabel(c.event?.carrier)}</div>
                </Link>
              ))}
            </section>
          );
        })}
    </aside>
  );
}
