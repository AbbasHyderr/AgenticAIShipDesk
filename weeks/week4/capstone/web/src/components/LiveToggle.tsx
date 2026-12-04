import { useEffect, useState } from "react";
import { getHealth } from "../api";
import { setLiveMode, syncLiveMode, wantsLive } from "../lib/mode";

export default function LiveToggle() {
  const [ready, setReady] = useState(false);
  const [want, setWant] = useState(wantsLive());

  useEffect(() => {
    getHealth()
      .then((h) => {
        const r = Boolean(h.live_ready);
        setReady(r);
        syncLiveMode(r);
      })
      .catch(() => setReady(false));
    const onMode = () => setWant(wantsLive());
    window.addEventListener("desk-mode", onMode);
    return () => window.removeEventListener("desk-mode", onMode);
  }, []);

  const on = ready && want;
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      disabled={!ready}
      className={`mode-switch ${on ? "on" : ""}`}
      title={
        ready
          ? on
            ? "Runs use the live model. Click to use the built-in rules only."
            : "Runs use the built-in rules only. Click to use the live model."
          : "No OPENROUTER_API_KEY, so only the built-in rules are available."
      }
      onClick={() => setLiveMode(!want, ready)}
    >
      <span className="mode-track" aria-hidden="true">
        <span className="mode-dot" />
      </span>
      <span>
        <strong>{on ? "Live model" : "Built-in rules"}</strong>
        <small>{ready ? (on ? "On" : "Live model off") : "Live unavailable"}</small>
      </span>
    </button>
  );
}
