import { useEffect, useMemo, useRef, useState } from "react";
import { resumeCase } from "../api";
import { SPEED_MS, stageFromBeats, type StageView } from "../lib/stage";
import type { Beat, CaseSnapshot, Speed, TriageResult } from "../types";
import { actionWords, exceptionWords, reasonWords } from "../lib/words";
import StatusPill from "./StatusPill";
import { getWho, setWho } from "../lib/who";

const DESKS = [
  { key: "dhl", label: "DHL desk", blurb: "Customs holds and holiday windows" },
  { key: "maersk", label: "Maersk desk", blurb: "Cold-chain and ocean reefer" },
  { key: "regional_ground", label: "Regional ground desk", blurb: "Missed scans and delivery windows" },
] as const;

const ROUTE = "M60 100 C 200 20, 460 20, 700 60";
const LEG = "M60 100 C 140 80, 200 66, 300 52";
const REROUTE_PATH = "M60 100 C 160 138, 330 138, 440 108 S 620 64, 700 60";
const WAIT = { x: 252, y: 60 };
const ORIGIN = { x: 60, y: 100 };
const DEST = { x: 700, y: 60 };

function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!mq) return;
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduced;
}

/** Ship for Maersk, plane for DHL, truck for regional ground. Drawn facing right, centred on 0,0. */
function Vehicle({ carrier, color }: { carrier?: string; color: string }) {
  if (carrier === "dhl") {
    return (
      <g fill={color} transform="translate(0,-14)">
        <path d="M-15 0 L9 -2.5 L17 0 L9 2.5 Z" />
        <path d="M-3 0 L-9 -10 L-5 -10 L5 0 L-5 10 L-9 10 Z" />
        <path d="M-15 0 L-18 -5 L-15 -5 L-11 0 Z" />
      </g>
    );
  }
  if (carrier === "regional_ground") {
    return (
      <g fill={color} transform="translate(0,-17)">
        <rect x="-16" y="-8" width="19" height="14" rx="2" />
        <path d="M5 -4 H12 L17 2 V6 H5 Z" />
        <circle cx="-9" cy="8" r="3.2" fill="#1B2430" />
        <circle cx="11" cy="8" r="3.2" fill="#1B2430" />
      </g>
    );
  }
  return (
    <g fill={color} transform="translate(0,-16)">
      <path d="M-17 1 H17 L11 10 H-11 Z" />
      <rect x="-6" y="-6" width="11" height="7" rx="1" />
      <rect x="-1" y="-11" width="4" height="5" />
      <rect x="-14" y="-3" width="6" height="4" fill="#1B2430" />
      <rect x="-13" y="-8" width="5" height="5" fill="#1B2430" opacity=".55" />
    </g>
  );
}

function Journey({
  country,
  carrier,
  stage,
  idle = false,
  approved = false,
  stopLabel = "Stopped by the safety check",
}: {
  idle?: boolean;
  country?: string;
  carrier?: string;
  approved?: boolean;
  stopLabel?: string;
  stage: "working" | "held" | "reroute" | "done" | "blocked";
}) {
  const reroute = stage === "reroute";
  const reduced = usePrefersReducedMotion();
  const color = stage === "blocked" ? "#B42318" : "#0F5C7A";

  // What the vehicle does: sail, wait (bobbing) at the hold point, or arrive.
  const mode: "parked" | "sail" | "wait" | "stopped" | "arrive" =
    stage === "blocked"
      ? "stopped"
      : stage === "done"
        ? "arrive"
        : stage === "working"
          ? idle
            ? "parked"
            : "sail"
          : "wait";
  const arrivePath = approved ? REROUTE_PATH : ROUTE;
  const at = (pt: { x: number; y: number }) => `translate(${pt.x},${pt.y})`;

  let vehicle: React.ReactNode;
  if (mode === "parked") {
    vehicle = <g transform={at(ORIGIN)}><Vehicle carrier={carrier} color={color} /></g>;
  } else if (mode === "wait" || mode === "stopped") {
    vehicle = (
      <g transform={at(WAIT)}>
        <g className={mode === "wait" && !reduced ? "vehicle-bob" : undefined}>
          <Vehicle carrier={carrier} color={color} />
        </g>
      </g>
    );
  } else if (reduced) {
    vehicle = (
      <g transform={at(mode === "arrive" ? DEST : { x: 180, y: 76 })}>
        <Vehicle carrier={carrier} color={color} />
      </g>
    );
  } else if (mode === "sail") {
    vehicle = (
      <g key="sail">
        <animateMotion path={LEG} dur="4s" repeatCount="indefinite" calcMode="spline" keyTimes="0;1" keySplines="0.4 0 0.6 1" />
        <Vehicle carrier={carrier} color={color} />
      </g>
    );
  } else {
    vehicle = (
      <g key={`arrive-${approved}`}>
        <animateMotion path={arrivePath} dur="3.5s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines="0.4 0 0.6 1" />
        <Vehicle carrier={carrier} color={color} />
      </g>
    );
  }

  return (
    <svg
      viewBox="0 0 760 150"
      className="journey"
      role="img"
      aria-label={`Journey line for ${carrier || "the carrier"}: held in ${country || "transit"}${reroute ? ", with a suggested reroute" : ""}`}
    >
      <rect width="760" height="150" rx="10" fill="#F1EEE6" />
      <path d={ROUTE} fill="none" stroke={stage === "done" && !approved ? "#1F7A4D" : "#B9B3A6"} strokeWidth="3" strokeDasharray="2 8" strokeLinecap="round" />
      <path d={LEG} fill="none" stroke="#0F5C7A" strokeWidth="4" strokeLinecap="round" />
      {(reroute || (stage === "done" && approved)) && (
        <path d={REROUTE_PATH} fill="none" stroke="#1F7A4D" strokeWidth="3" strokeDasharray="7 7" strokeLinecap="round" />
      )}
      <circle cx="60" cy="100" r="8" fill="#0F5C7A" />
      <circle cx="700" cy="60" r="8" fill="#1B2430" />
      {stage !== "done" && (
        <>
          <circle cx="300" cy="52" r="15" fill={stage === "blocked" ? "#B42318" : "#B45309"} opacity=".18" />
          <circle cx="300" cy="52" r="8" fill={stage === "blocked" ? "#B42318" : "#B45309"} />
        </>
      )}
      {vehicle}
      <g fontFamily="Inter, sans-serif" fontSize="13" fontWeight="600" fill="#1B2430">
        <text x="40" y="128">Origin</text>
        <text x="650" y="90">Destination</text>
        {stage !== "done" && (
          <text x="232" y="30" fill={stage === "blocked" ? "#B42318" : "#7A4306"}>
            {stage === "blocked"
              ? stopLabel
              : stage === "working"
                ? idle
                  ? "Waiting for a case"
                  : "Looking at it"
                : `Held${country ? ` in ${country}` : ""}`}
          </text>
        )}
        {reroute && (
          <text x="400" y="140" fill="#14603B">Suggested reroute</text>
        )}
        {stage === "done" && approved && (
          <text x="400" y="140" fill="#14603B">Rerouted — approved</text>
        )}
      </g>
    </svg>
  );
}

function RecFields({
  rec,
  reveal,
  refused = false,
  hideWhy = false,
}: {
  rec: TriageResult | null;
  reveal: number;
  refused?: boolean;
  hideWhy?: boolean;
}) {
  if (!rec) {
    return (
      <p className="muted">The recommendation appears when the specialist finishes.</p>
    );
  }
  const facts: [string, string][] = [
    ["Shipment", rec.shipment_id],
    ["What happened", refused ? "Suspicious note" : exceptionWords(rec.exception_type)],
    [
      "False alarm?",
      refused
        ? "Not judged — held for a person"
        : rec.is_false_positive
          ? "Yes — false alarm"
          : "No — real issue",
    ],
    ["Confidence", refused ? "—" : `${Math.round(rec.confidence * 100)}%`],
    ["Suggested action", actionWords(rec.recommended_action)],
  ];
  const showWhy = reveal >= 6 && !hideWhy;
  return (
    <>
      <dl className="rec-grid">
        {facts.slice(0, Math.min(reveal, 5)).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {showWhy && (
        <div className="rec-why">
          <div className="rec-why-label">Why</div>
          <p>{reasonWords(rec)}</p>
        </div>
      )}
    </>
  );
}

export default function LiveStage({
  threadId,
  beats,
  snapshot,
  streaming,
  speed,
  onSpeed,
  onSnapshot,
  instantStart = false,
}: {
  threadId: string;
  beats: Beat[];
  snapshot: CaseSnapshot | null;
  streaming: boolean;
  speed: Speed;
  onSpeed: (s: Speed) => void;
  onSnapshot: (s: CaseSnapshot) => void;
  /** Opened an existing case (refresh/link): show the final state, not a replay. */
  instantStart?: boolean;
}) {
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [stepMode, setStepMode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reveal, setReveal] = useState(0);
  const [skipIntro, setSkipIntro] = useState(false);
  useEffect(() => {
    if (instantStart) setSkipIntro(true);
  }, [instantStart]);
  const queueRef = useRef<Beat[]>([]);
  const shownRef = useRef(0);

  useEffect(() => {
    queueRef.current = beats;
    if (stepMode) return;
    if (!playing) return;
    if (skipIntro) {
      shownRef.current = beats.length;
      setCursor(Math.max(0, beats.length - 1));
      return;
    }
    if (shownRef.current >= beats.length) {
      setCursor(Math.max(0, beats.length - 1));
      return;
    }
    const delay = SPEED_MS[speed];
    if (delay === 0) {
      shownRef.current = beats.length;
      setCursor(beats.length - 1);
      return;
    }
    const id = window.setInterval(() => {
      if (shownRef.current < queueRef.current.length) {
        shownRef.current += 1;
        setCursor(shownRef.current - 1);
      }
    }, delay);
    return () => window.clearInterval(id);
  }, [beats, speed, playing, stepMode, skipIntro]);

  const view: StageView = useMemo(
    () => stageFromBeats(beats, Math.max(0, cursor)),
    [beats, cursor],
  );

  useEffect(() => {
    if (!view.recommendation) {
      setReveal(0);
      return;
    }
    if (speed === "instant" || skipIntro) {
      setReveal(6);
      return;
    }
    setReveal(0);
    const id = window.setInterval(() => {
      setReveal((r) => {
        if (r >= 6) {
          window.clearInterval(id);
          return 6;
        }
        return r + 1;
      });
    }, speed === "slow" ? 420 : speed === "normal" ? 220 : 120);
    return () => window.clearInterval(id);
  }, [view.recommendation?.shipment_id, view.recommendation?.recommended_action, speed, skipIntro]);

  // Only show Your turn once paced beats reach awaiting_approval with a draft.
  // Do not use snapshot.interrupted alone — that fires while Slow pace is still
  // playing earlier steps and made Approve appear before the recommendation.
  const serverWaiting =
    Boolean(snapshot?.interrupted) || snapshot?.status === "interrupted";
  const caughtUp =
    beats.length === 0 || cursor >= Math.max(0, beats.length - 1);
  const awaiting =
    !view.done &&
    !view.refused &&
    !view.halted &&
    Boolean(view.recommendation) &&
    (view.awaiting || (serverWaiting && caughtUp && !streaming));

  const stillPlaying =
    streaming ||
    (beats.length > 0 && cursor < beats.length - 1 && (playing || stepMode));

  const [who, setWhoState] = useState(getWho());
  const [decideError, setDecideError] = useState("");

  async function decide(decision: "approved" | "rejected") {
    setBusy(true);
    try {
      const snap = await resumeCase(threadId, decision, who.trim());
      onSnapshot(snap);
    } catch (e) {
      setDecideError(e instanceof Error ? e.message : "Could not record the decision");
    } finally {
      setBusy(false);
    }
  }

  function watchAgain() {
    setSkipIntro(false);
    setStepMode(false);
    setPlaying(true);
    shownRef.current = 0;
    setCursor(0);
  }

  const stalled = Boolean(snapshot?.stalled) && !streaming && !view.done;
  const statusLabel = view.halted
    ? "Stopped by the kill switch"
    : stalled
    ? "Stopped before finishing"
    : view.refused
    ? "Needs a person"
    : awaiting
      ? "Waiting for your approval"
      : view.done
        ? view.recommendation?.is_false_positive
          ? "False alarm — closed"
          : "Done"
        : stillPlaying
          ? "Working…"
          : serverWaiting && !view.recommendation
            ? "Working…"
            : "Ready";

  const evt = snapshot?.event;
  const rec = view.recommendation;
  const journeyStage: "working" | "held" | "reroute" | "done" | "blocked" =
    view.refused || view.halted
      ? "blocked"
      : view.done && !view.refused
      ? "done"
      : rec?.recommended_action === "recommend_reroute"
        ? "reroute"
        : rec
          ? "held"
          : "working";
  const country =
    typeof evt?.raw_payload?.location_country === "string"
      ? (evt.raw_payload.location_country as string)
      : undefined;
  const lookupBits: { label: string; state: string; text: string }[] = [
    {
      label: "Shipment history",
      state: view.history,
      text: view.denied.includes("get_shipment_history")
        ? "Blocked — this desk isn't allowed to use it"
        : view.historySummary,
    },
    {
      label: "Customs calendar",
      state: view.calendar,
      text: view.denied.includes("check_customs_calendar")
        ? "Blocked — this desk isn't allowed to use it"
        : view.calendarSummary,
    },
  ];
  const dedupe = (xs: string[]) => xs.filter((x, i) => xs.indexOf(x) === i);
  const whyBits = dedupe([
    ...(view.deskWhy && !view.refused ? [view.deskWhy] : []),
    ...(view.history === "done" ? [view.historySummary] : []),
    ...(view.calendar === "done" ? [view.calendarSummary] : []),
    ...(rec && reveal >= 6 ? [reasonWords(rec)] : []),
    ...(view.fallback
      ? ["The live model was slow or unavailable, so the built-in rules answered."]
      : []),
  ]);

  return (
    <div className="stage">
      <div className="stage-main">
        <div className="stage-head">
          <span className="stage-status">{statusLabel}</span>
          <div className="row pace-row">
            <span className="caption">Pace</span>
            {(
              [
                ["slow", "Slow"],
                ["normal", "Normal"],
                ["instant", "Instant"],
              ] as [Speed, string][]
            ).map(([s, label]) => (
              <button
                key={s}
                className={`btn ghost ${speed === s ? "primary" : ""}`}
                type="button"
                onClick={() => onSpeed(s)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="panel journey-panel">
          <Journey
            country={country}
            carrier={evt?.carrier}
            stage={journeyStage}
            idle={beats.length === 0 && !streaming}
            approved={view.decision === "approved"}
            stopLabel={view.halted ? "Stopped by the kill switch" : "Stopped by the safety check"}
          />
          <div className="desks">
            {DESKS.map((d) => (
              <div
                key={d.key}
                className={`desk ${view.activeCarrier === d.key ? "on" : ""}`}
              >
                <h3>{d.label}</h3>
                <p>{view.activeCarrier === d.key ? (view.refused ? "Stopped before any lookups" : view.deskWhy || "Working on this case") : view.activeCarrier ? "Not needed" : d.blurb}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="lookup-row">
          {lookupBits.map((l) => (
            <div key={l.label} className={`lookup-card ${l.state}`}>
              <div className="lookup-kind">{l.label}</div>
              <p>
                {l.state === "waiting" && "Checking…"}
                {l.state === "done" && l.text}
                {l.state === "not_needed" && "Not needed for this case"}
                {l.state === "idle" && "Waiting…"}
              </p>
            </div>
          ))}
        </div>

        {beats.length > 0 && (
          <div className="panel">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <h3 style={{ margin: 0 }}>
                What happened{" "}
                <span className="caption">
                  · step {Math.min(cursor + 1, beats.length)} of {beats.length}
                </span>
              </h3>
              <div className="row">
                <button
                  className="btn ghost"
                  type="button"
                  disabled={cursor <= 0}
                  onClick={() => {
                    setStepMode(true);
                    setPlaying(false);
                    setCursor((c) => Math.max(0, c - 1));
                  }}
                >
                  Back
                </button>
                <button
                  className="btn ghost"
                  type="button"
                  disabled={cursor >= beats.length - 1}
                  onClick={() => {
                    setStepMode(true);
                    setPlaying(false);
                    setCursor((c) => Math.min(beats.length - 1, c + 1));
                  }}
                >
                  Next
                </button>
                <button className="btn" type="button" onClick={watchAgain}>
                  Watch again
                </button>
              </div>
            </div>
            <div className="story-strip" style={{ marginTop: "0.75rem" }}>
              {view.story.length === 0 && (
                <div className="line">Waiting for the first step…</div>
              )}
              {view.story.map((line, i) => (
                <div
                  key={`${i}-${line}`}
                  className={`line ${i === view.story.length - 1 ? "fresh" : ""}`}
                >
                  {line}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <aside className="stage-side">
        {awaiting ? (
          <div className="your-turn">
            <div className="eyebrow warn">Your turn</div>
            <div className="rec-title">{actionWords(rec?.recommended_action)}</div>
            <p>
              A person has to confirm any reroute. Nothing is booked until you
              approve, and your decision sticks even if you refresh.
            </p>
            <label className="who-field">
              <span>Your name (recorded with the decision)</span>
              <input
                value={who}
                placeholder="e.g. Dana Okafor"
                maxLength={80}
                onChange={(e) => {
                  setWhoState(e.target.value);
                  setWho(e.target.value);
                  setDecideError("");
                }}
              />
            </label>
            {decideError && <p className="who-error">{decideError.replace(/^\{"detail":"?|"?\}$/g, "")}</p>}
            <div className="row" style={{ flexWrap: "nowrap" }}>
              <button
                className="btn primary big"
                type="button"
                disabled={busy || !who.trim()}
                onClick={() => void decide("approved")}
              >
                Approve reroute
              </button>
              <button
                className="btn big"
                type="button"
                disabled={busy || !who.trim()}
                onClick={() => void decide("rejected")}
              >
                Reject
              </button>
            </div>
          </div>
        ) : (
          <div
            className={`rec-card ${view.draft && !view.done ? "draft" : ""} ${
              view.done || (!view.draft && rec) ? "final" : ""
            }`}
          >
            <div className="row" style={{ justifyContent: "space-between" }}>
              <div className="eyebrow">
                {view.draft && !view.done ? "Draft recommendation" : "Recommendation"}
              </div>
              {view.decision && (
                <StatusPill tone={view.decision === "approved" ? "ok" : "danger"}>
                  {view.decision === "approved" ? "Approved" : "Rejected"}
                  {view.approver ? ` by ${view.approver}` : ""}
                </StatusPill>
              )}
              {view.halted && <StatusPill tone="danger">Stopped by kill switch</StatusPill>}
              {view.refused && <StatusPill tone="danger">Suspicious note</StatusPill>}
            </div>
            <RecFields
              refused={view.refused}
              rec={rec}
              reveal={reveal || (rec ? 6 : 0)}
              hideWhy={whyBits.length > 0}
            />
          </div>
        )}

        {awaiting && rec && (
          <div className="rec-card">
            <div className="eyebrow">The details</div>
            <RecFields rec={rec} reveal={reveal || 6} hideWhy />
          </div>
        )}

        {whyBits.length > 0 && (
          <div className="panel">
            <div className="eyebrow">Why this answer</div>
            <ul className="why-list">
              {whyBits.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {snapshot?.review && !view.refused && (
          <div className={`saved ${snapshot.review === "quick_check" ? "" : "careful"}`}>
            <div>
              <div className="eyebrow ok">
                {snapshot.review === "quick_check" ? "Quick check" : "Careful review"}
              </div>
              <div className="caption">
                {snapshot.savings_pct != null && snapshot.savings_pct > 0
                  ? "less work than always careful"
                  : "no savings, high stakes"}
              </div>
            </div>
            <div className="saved-num">{snapshot.savings_pct ?? 0}%</div>
          </div>
        )}
      </aside>
    </div>
  );
}
