import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getQuality } from "../api";
import StatusPill from "../components/StatusPill";

export default function Release() {
  const [quality, setQuality] = useState<{
    passed: number;
    total: number;
    all_green: boolean;
  } | null>(null);
  const [stage, setStage] = useState<"replay" | "trial" | "everyone" | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void getQuality(false)
      .then((q) =>
        setQuality({ passed: q.passed, total: q.total, all_green: q.all_green }),
      )
      .catch(() => setQuality(null));
  }, []);

  async function runReplay() {
    setBusy(true);
    try {
      const q = await getQuality(true);
      setQuality({ passed: q.passed, total: q.total, all_green: q.all_green });
      if (q.all_green) setStage("replay");
    } finally {
      setBusy(false);
    }
  }

  const green = Boolean(quality?.all_green);

  return (
    <div>
      <h1>Go-live checklist</h1>
      <p className="lede">
        A local walkthrough of how releases are gated — not a real deploy. Replay
        known cases, open a small trial, then mark everyone. Full golden, safety,
        and promptfoo detail lives under{" "}
        <Link to="/checks" style={{ color: "var(--accent)" }}>
          Evaluation checks
        </Link>
        .
      </p>

      <div className="release-steps">
        <div className="release-step">
          <div className="num">1</div>
          <div>
            <strong>Replay known cases</strong>
            <div className="caption">
              Last score:{" "}
              {quality ? `${quality.passed}/${quality.total}` : "not scored yet"}
            </div>
          </div>
          <button
            className="btn primary"
            type="button"
            disabled={busy}
            onClick={() => void runReplay()}
          >
            {busy ? "Running…" : "Run replay"}
          </button>
        </div>

        <div className="release-step" style={{ opacity: green ? 1 : 0.45 }}>
          <div className="num">2</div>
          <div>
            <strong>Small trial</strong>
            <div className="caption">Only a few new cases</div>
          </div>
          <button
            className="btn"
            type="button"
            disabled={!green}
            onClick={() => setStage("trial")}
          >
            Open trial
          </button>
        </div>

        <div className="release-step" style={{ opacity: green ? 1 : 0.45 }}>
          <div className="num">3</div>
          <div>
            <strong>Everyone</strong>
            <div className="caption">This becomes the normal path</div>
          </div>
          <button
            className="btn"
            type="button"
            disabled={!green || stage === null}
            onClick={() => setStage("everyone")}
          >
            Promote
          </button>
        </div>
      </div>

      <div className="panel" style={{ marginTop: "1.25rem" }}>
        {!green && (
          <p style={{ margin: 0 }}>
            Replay stays locked until known situations are all good.{" "}
            {quality && (
              <StatusPill tone="danger">
                {quality.passed}/{quality.total}
              </StatusPill>
            )}
          </p>
        )}
        {stage === "replay" && green && (
          <p style={{ margin: 0 }}>
            Replay passed{" "}
            <StatusPill tone="ok">
              {quality!.passed}/{quality!.total}
            </StatusPill>
            . Small trial is unlocked.
          </p>
        )}
        {stage === "trial" && (
          <p style={{ margin: 0 }}>
            Small trial marked open — only a few new cases. Promote when ready.
          </p>
        )}
        {stage === "everyone" && (
          <p style={{ margin: 0 }}>
            Marked as the normal path (local simulation only — nothing was deployed).
          </p>
        )}
      </div>
    </div>
  );
}
