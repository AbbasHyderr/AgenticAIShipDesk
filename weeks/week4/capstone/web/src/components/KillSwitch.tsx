import { useCallback, useEffect, useState } from "react";
import { getGovernance, setKillSwitch, type KillState } from "../api";
import { getWho, setWho } from "../lib/who";

const OFF: KillState = { engaged: false, reason: "", actor: "", since: null };

export function useKill() {
  const [state, setState] = useState<KillState>(OFF);
  const refresh = useCallback(() => {
    getGovernance()
      .then((g) => setState(g.kill_switch))
      .catch(() => undefined);
  }, []);
  useEffect(() => {
    refresh();
    const t = window.setInterval(() => {
      if (!document.hidden) refresh();
    }, 5000);
    window.addEventListener("desk-kill", refresh);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("desk-kill", refresh);
    };
  }, [refresh]);
  return state;
}

async function flip(engaged: boolean, who: string, reason: string) {
  await setKillSwitch(engaged, who.trim(), reason.trim());
  window.dispatchEvent(new Event("desk-kill"));
}

/** Top-bar "Stop all" control. Opens a small confirm panel (name + reason). */
export function KillButton() {
  const kill = useKill();
  const [open, setOpen] = useState(false);
  const [who, setWhoState] = useState(getWho());
  const [reason, setReason] = useState("");
  const [err, setErr] = useState("");

  async function go(engaged: boolean) {
    setErr("");
    try {
      setWho(who);
      await flip(engaged, who, reason);
      setOpen(false);
      setReason("");
    } catch {
      setErr("Could not change the kill switch.");
    }
  }

  return (
    <div className="kill-wrap">
      <button
        type="button"
        className={`btn kill-btn ${kill.engaged ? "engaged" : ""}`}
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        {kill.engaged ? "Stopped — resume…" : "Stop all"}
      </button>
      {open && (
        <div className="kill-pop" role="dialog" aria-label="Kill switch">
          <strong>{kill.engaged ? "Resume the desks?" : "Stop everything?"}</strong>
          <p>
            {kill.engaged
              ? "New cases and approvals start working again."
              : "No new cases or approvals start, and running cases stop at their next step."}
          </p>
          <label className="who-field">
            <span>Your name</span>
            <input value={who} maxLength={80} onChange={(e) => setWhoState(e.target.value)} />
          </label>
          {!kill.engaged && (
            <label className="who-field">
              <span>Reason</span>
              <input value={reason} maxLength={200} placeholder="e.g. wrong reroutes this morning" onChange={(e) => setReason(e.target.value)} />
            </label>
          )}
          {err && <p className="who-error">{err}</p>}
          <div className="row">
            <button
              type="button"
              className={`btn ${kill.engaged ? "primary" : "danger"}`}
              disabled={!who.trim()}
              onClick={() => void go(!kill.engaged)}
            >
              {kill.engaged ? "Resume" : "Stop all now"}
            </button>
            <button type="button" className="btn" onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function KillBanner() {
  const kill = useKill();
  if (!kill.engaged) return null;
  return (
    <div className="kill-banner" role="alert">
      <strong>Everything is stopped.</strong>{" "}
      {kill.actor ? `${kill.actor} stopped it` : "Stopped"}
      {kill.reason ? ` — ${kill.reason}` : ""}. New cases and approvals are refused until someone resumes.
    </div>
  );
}
