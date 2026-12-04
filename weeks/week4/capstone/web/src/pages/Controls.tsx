import { useCallback, useEffect, useState } from "react";
import { getGovernance, probeTool, type Governance } from "../api";

const DESK_NAMES: Record<string, string> = {
  dhl: "DHL desk",
  maersk: "Maersk desk",
  regional_ground: "Regional ground desk",
};
const TRY_TOOLS = ["get_shipment_history", "check_customs_calendar", "apply_reroute", "notify_customer"];

function when(t: number) {
  return new Date(t * 1000).toLocaleTimeString();
}

function describe(e: Governance["audit"][number]) {
  switch (e.kind) {
    case "tool_denied":
      return `Blocked: ${DESK_NAMES[String(e.desk)] || e.desk} tried ${e.tool}`;
    case "kill_switch":
      return e.engaged
        ? `${e.actor} stopped everything${e.reason ? ` — ${e.reason}` : ""}`
        : `${e.actor} resumed the desks`;
    case "decision":
      return `${e.approver} ${e.decision} case ${e.thread}`;
    case "case_halted":
      return `Case ${e.shipment} halted at ${DESK_NAMES[String(e.desk)] || e.desk}`;
    default:
      return e.kind;
  }
}

export default function Controls() {
  const [g, setG] = useState<Governance | null>(null);
  const [probe, setProbe] = useState<Record<string, boolean>>({});

  const load = useCallback(() => {
    getGovernance().then(setG).catch(() => undefined);
  }, []);
  useEffect(() => {
    load();
    window.addEventListener("desk-kill", load);
    return () => window.removeEventListener("desk-kill", load);
  }, [load]);

  async function tryIt(desk: string, tool: string) {
    const r = await probeTool(desk, tool);
    setProbe((p) => ({ ...p, [`${desk}:${tool}`]: r.allowed }));
    load();
  }

  if (!g) return <div className="page"><p>Loading…</p></div>;
  return (
    <div className="page controls">
      <h1>Safety controls</h1>
      <p className="lede">
        Three guardrails, all enforced on the server: a kill switch, a short list of tools each desk
        may use, and a name on every decision.
      </p>

      <section className="panel">
        <h2>What each desk may use</h2>
        <p>Anything not listed is refused and written to the trail below. Try it:</p>
        <table className="allow">
          <thead>
            <tr>
              <th>Desk</th>
              {TRY_TOOLS.map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(g.allowlists).map(([desk, tools]) => (
              <tr key={desk}>
                <td>{DESK_NAMES[desk] || desk}</td>
                {TRY_TOOLS.map((t) => {
                  const res = probe[`${desk}:${t}`];
                  return (
                    <td key={t}>
                      <span className={tools.includes(t) ? "yes" : "no"}>
                        {tools.includes(t) ? "Allowed" : "Not allowed"}
                      </span>{" "}
                      <button type="button" className="btn small" onClick={() => void tryIt(desk, t)}>
                        Try
                      </button>
                      {res !== undefined && (
                        <div className={res ? "yes" : "no"}>{res ? "✓ went through" : "✗ refused"}</div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h2>Audit trail</h2>
        {g.audit.length === 0 ? (
          <p>Nothing yet. Stop the desks, decide a case, or press Try above.</p>
        ) : (
          <ul className="audit">
            {g.audit.map((e, i) => (
              <li key={i}>
                <time>{when(e.at)}</time> {describe(e)}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
