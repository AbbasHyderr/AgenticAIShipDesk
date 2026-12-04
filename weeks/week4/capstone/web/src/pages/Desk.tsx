import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getCases } from "../api";
import { STORIES } from "./NewCase";
import CaseWorkspace from "./CaseWorkspace";
import type { ExceptionEvent } from "../types";

function carrierName(c: string) {
  return (
    { dhl: "DHL", maersk: "Maersk", regional_ground: "Regional ground" } as Record<string, string>
  )[c] || c;
}

export default function Desk() {
  const nav = useNavigate();
  const [featured, setFeatured] = useState<string | null>(null);
  const [picked, setPicked] = useState<string>(STORIES[0].id);

  useEffect(() => {
    getCases(30)
      .then((r) => {
        const pick =
          r.cases.find((c) => c.bucket === "waiting") || r.cases[0];
        setFeatured(pick?.thread_id ?? "");
      })
      .catch(() => setFeatured(""));
  }, []);

  function run(event: ExceptionEvent) {
    const threadId = `case-${Date.now().toString(36)}`;
    let live = false;
    try {
      live = sessionStorage.getItem("preferLive") === "1";
    } catch {
      /* ignore */
    }
    sessionStorage.setItem(`pending:${threadId}`, JSON.stringify({ event, offline: !live }));
    nav(`/case/${threadId}?run=1`);
  }

  if (featured === null) return <div className="queue-empty">Loading…</div>;

  return (
    <CaseWorkspace
      key={featured}
      threadIdProp={featured}
      lead={
        <section className="launch" aria-label="Choose a case to run">
          <div className="launch-head">
            <div>
              <div className="eyebrow">Choose a case</div>
              <div className="caption">
                Pick one, then run it and watch the desk work. Anything costly waits for you.
              </div>
            </div>
            <button
              type="button"
              className="btn primary big"
              onClick={() => {
                const s = STORIES.find((x) => x.id === picked);
                if (s) run(s.event);
              }}
            >
              Run this case
            </button>
          </div>
          <div className="pick-grid" role="radiogroup" aria-label="Sample cases">
            {STORIES.map((s) => (
              <button
                key={s.id}
                type="button"
                role="radio"
                aria-checked={picked === s.id}
                className={`pick ${picked === s.id ? "on" : ""}`}
                onClick={() => setPicked(s.id)}
              >
                <span className="pick-top">
                  <strong>{s.title}</strong>
                  {s.badge ? <span className="chip-badge">{s.badge}</span> : null}
                </span>
                <span className="pick-sub">{s.blurb}</span>
                <span className="pick-meta mono">
                  {s.event.shipment_id} · {carrierName(s.event.carrier)}
                </span>
              </button>
            ))}
          </div>
        </section>
      }
    />
  );
}
