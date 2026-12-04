import { useState } from "react";

export default function HowItWorks() {
  const [open, setOpen] = useState(false);

  return (
    <div>
      <h1>About</h1>
      <p className="lede">
        What the desk does for operations — and what it deliberately does not do.
      </p>

      <div className="stack">
        <div className="panel">
          <h2>In plain terms</h2>
          <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.1rem", lineHeight: 1.55 }}>
            <li>
              An exception arrives → the right carrier specialist is chosen.
            </li>
            <li>
              History and the customs calendar are checked when they matter.
            </li>
            <li>
              A recommendation is drafted. Costly reroutes pause for a person.
            </li>
            <li>
              That pause survives a refresh or restart — nothing is lost mid-approval.
            </li>
          </ul>
        </div>

        <div className="panel">
          <h2>Safety</h2>
          <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.1rem", lineHeight: 1.55 }}>
            <li>
              <strong>Recommendations only</strong> — no customer email is sent from
              this desk.
            </li>
            <li>
              <strong>Untrusted notes</strong> — freeform carrier notes that look like
              instructions are stopped before any lookup.
            </li>
            <li>
              <strong>Human gate for reroutes</strong> — Approve or Reject before a
              costly change goes through.
            </li>
          </ul>
        </div>

        <button className="btn" type="button" onClick={() => setOpen((v) => !v)}>
          {open ? "Hide more detail" : "More detail"}
        </button>

        {open && (
          <div className="panel">
            <h3>Under the hood</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              Cases are accepted, a specialist desk is chosen from the carrier,
              lookups run together when needed, a draft recommendation appears, and a
              reroute freezes until Approve or Reject. The step history is saved with
              the case so you can watch again or refresh during Your turn without
              re-running.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
