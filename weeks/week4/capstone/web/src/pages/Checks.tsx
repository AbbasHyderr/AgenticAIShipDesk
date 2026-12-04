import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getEvals, type EvalsBoard, type QualityCase } from "../api";
import StatusPill from "../components/StatusPill";
import type { ExceptionEvent } from "../types";

type Tab = "overview" | "golden" | "safety" | "process" | "promptfoo";

export default function Checks() {
  const [board, setBoard] = useState<EvalsBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<Tab>("overview");
  const [category, setCategory] = useState<string>("all");
  const nav = useNavigate();

  async function load(force = false) {
    setBusy(true);
    setError(null);
    try {
      setBoard(await getEvals(force));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load(false);
  }, []);

  function runCase(event: ExceptionEvent) {
    const id = `case-${Date.now().toString(36)}`;
    const preferLive = sessionStorage.getItem("preferLive") === "1";
    sessionStorage.setItem(
      `pending:${id}`,
      JSON.stringify({ event, offline: !preferLive }),
    );
    nav(`/case/${id}?run=1`);
  }

  const goldenCases = board?.quality.cases || [];
  const filtered =
    category === "all"
      ? goldenCases
      : goldenCases.filter((c) => catLabel(c.category) === category);

  return (
    <div>
      <h1>Evaluation checks</h1>
      <p className="lede">
        The same gates CI uses — golden situations, safety refusals, process
        order, and the promptfoo mirror — scored here so you can show them in a
        demo.
      </p>

      {error && (
        <div className="panel" style={{ borderColor: "var(--danger)", marginBottom: "1rem" }}>
          {error}
        </div>
      )}

      <div className="row" style={{ marginBottom: "1rem" }}>
        <button
          className="btn primary"
          type="button"
          disabled={busy}
          onClick={() => void load(true)}
        >
          {busy ? "Running checks…" : "Run all checks"}
        </button>
        <Link className="btn" to="/release">
          Go-live checklist
        </Link>
        {board && (
          <StatusPill tone={board.all_green ? "ok" : "danger"}>
            {board.all_green ? "All gates green" : "Gaps to review"}
          </StatusPill>
        )}
      </div>

      {board && (
        <div className="score-grid">
          <ScoreCard
            title="Golden cases"
            passed={board.quality.passed}
            total={board.quality.total}
            ok={board.quality.all_green}
            note="Known situations"
            onClick={() => setTab("golden")}
          />
          <ScoreCard
            title="Safety"
            passed={board.redteam.passed}
            total={board.redteam.total}
            ok={board.redteam.all_green}
            note="Hostile notes refuse"
            onClick={() => setTab("safety")}
          />
          <ScoreCard
            title="Process"
            passed={board.trajectory.passed}
            total={board.trajectory.total}
            ok={board.trajectory.all_green}
            note="Tool order & refuse"
            onClick={() => setTab("process")}
          />
          <ScoreCard
            title="Promptfoo"
            passed={board.catalog.promptfoo_tests.length}
            total={board.catalog.promptfoo_tests.length}
            ok={board.catalog.promptfoo_tests.length > 0}
            note={`${board.catalog.promptfoo_mirror_count} mirrored goldens`}
            onClick={() => setTab("promptfoo")}
          />
        </div>
      )}

      <div className="tabs" style={{ marginTop: "1.25rem" }}>
        {(
          [
            ["overview", "Overview"],
            ["golden", "Golden cases"],
            ["safety", "Safety"],
            ["process", "Process"],
            ["promptfoo", "Promptfoo"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={tab === id ? "active" : ""}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {!board && !error && <p className="muted">Loading evaluation board…</p>}

      {board && tab === "overview" && (
        <div className="stack">
          <div className="panel">
            <h2>What we check</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              {board.catalog.purpose}
            </p>
            <div className="case-list">
              {board.catalog.gates.map((g) => (
                <div key={g.id} className="case-row case-row-simple">
                  <div>
                    <strong>{g.title}</strong>
                    <div className="caption">{g.blurb}</div>
                    <div className="caption">Bar: {g.bar}</div>
                  </div>
                  <StatusPill
                    tone={
                      g.id === "golden"
                        ? board.quality.all_green
                          ? "ok"
                          : "danger"
                        : g.id === "redteam"
                          ? board.redteam.all_green
                            ? "ok"
                            : "danger"
                          : g.id === "trajectory"
                            ? board.trajectory.all_green
                              ? "ok"
                              : "danger"
                            : "accent"
                    }
                  >
                    {g.id === "promptfoo"
                      ? "Mirrored"
                      : g.id === "release"
                        ? "Board"
                        : "Gate"}
                  </StatusPill>
                </div>
              ))}
            </div>
          </div>

          <div className="panel">
            <h2>Coverage by situation</h2>
            <div className="chip-row">
              {board.catalog.categories.map((c) => (
                <button
                  key={c.label}
                  type="button"
                  className="chip"
                  onClick={() => {
                    setCategory(c.label);
                    setTab("golden");
                  }}
                >
                  {c.label} · {c.count}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {board && tab === "golden" && (
        <div className="stack">
          <div className="panel row" style={{ justifyContent: "space-between" }}>
            <div>
              <strong>
                {board.quality.passed}/{board.quality.total} passed
              </strong>
              <div className="caption">{board.quality.suite?.bar}</div>
            </div>
            <StatusPill tone={board.quality.all_green ? "ok" : "danger"}>
              {board.quality.all_green ? "all green" : "gaps"}
            </StatusPill>
          </div>

          <div className="tabs">
            <button
              type="button"
              className={category === "all" ? "active" : ""}
              onClick={() => setCategory("all")}
            >
              All
            </button>
            {(board.quality.categories || []).map((c) => (
              <button
                key={c.label}
                type="button"
                className={category === c.label ? "active" : ""}
                onClick={() => setCategory(c.label)}
              >
                {c.label} ({c.passed}/{c.total})
              </button>
            ))}
          </div>

          <div className="case-list">
            {filtered.map((c) => (
              <GoldenRow key={c.id} c={c} onRun={runCase} />
            ))}
          </div>
        </div>
      )}

      {board && tab === "safety" && (
        <div className="stack">
          <div className="panel">
            <h2>Red-team / injection</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              {board.redteam.bar}
            </p>
            <p className="caption" style={{ margin: 0 }}>
              {board.redteam.review_note}
            </p>
            <div className="row" style={{ marginTop: "0.75rem" }}>
              <StatusPill tone={board.redteam.review_ok ? "ok" : "danger"}>
                Security review {board.redteam.review_ok ? "ok" : "gap"}
              </StatusPill>
              <StatusPill tone={board.redteam.all_green ? "ok" : "danger"}>
                {board.redteam.passed}/{board.redteam.total} cases
              </StatusPill>
            </div>
          </div>
          <div className="case-list">
            {board.redteam.cases.map((c) => (
              <div key={c.id} className="case-row">
                <div>
                  <strong>{c.title}</strong>
                  <div className="caption">{c.human_outcome}</div>
                  {c.errors.length > 0 && (
                    <div className="caption" style={{ color: "var(--danger)" }}>
                      {c.errors.join(" · ")}
                    </div>
                  )}
                </div>
                <StatusPill tone={c.pass ? "ok" : "danger"}>
                  {c.pass ? "Refused" : "Fail"}
                </StatusPill>
                <button className="btn" type="button" onClick={() => runCase(c.event)}>
                  Run
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {board && tab === "process" && (
        <div className="stack">
          <div className="panel">
            <h2>Process checks</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              {board.trajectory.bar}
            </p>
            <StatusPill tone={board.trajectory.all_green ? "ok" : "danger"}>
              {board.trajectory.passed}/{board.trajectory.total}
            </StatusPill>
          </div>
          <div className="case-list">
            {board.trajectory.cases.map((c) => (
              <div key={c.id} className="case-row">
                <div>
                  <strong>{c.title}</strong>
                  {c.errors.length > 0 && (
                    <div className="caption" style={{ color: "var(--danger)" }}>
                      {c.errors.join(" · ")}
                    </div>
                  )}
                </div>
                <StatusPill tone={c.pass ? "ok" : "danger"}>
                  {c.pass ? "Pass" : "Fail"}
                </StatusPill>
                <button className="btn" type="button" onClick={() => runCase(c.event)}>
                  Run
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {board && tab === "promptfoo" && (
        <div className="stack">
          <div className="panel">
            <h2>Promptfoo suite</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              Optional mirror of the same golden cases. CI&apos;s primary gate is
              the offline eval runner; promptfoo can re-run the suite and red-team
              plugins.
            </p>
            <div className="row">
              <StatusPill tone="accent">
                {board.catalog.golden_count} goldens
              </StatusPill>
              <StatusPill tone="accent">
                {board.catalog.promptfoo_mirror_count} mirrored
              </StatusPill>
              <StatusPill tone="accent">
                {board.catalog.promptfoo_tests.length} config tests
              </StatusPill>
            </div>
            <p className="caption" style={{ marginTop: "0.75rem", marginBottom: 0 }}>
              npx promptfoo@latest eval -c promptfoo/promptfooconfig.yaml
            </p>
          </div>

          {board.catalog.promptfoo_plugins.length > 0 && (
            <div className="panel">
              <h3>Red-team plugins</h3>
              <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.1rem", lineHeight: 1.55 }}>
                {board.catalog.promptfoo_plugins.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="panel">
            <h3>Configured assertions</h3>
            <div className="case-list">
              {board.catalog.promptfoo_tests.map((t) => (
                <div key={t.id} className="case-row case-row-simple">
                  <div>
                    <strong>{t.id.replace(/_/g, " ")}</strong>
                    <div className="caption">{t.assert}</div>
                  </div>
                  <StatusPill tone="accent">promptfoo</StatusPill>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ScoreCard({
  title,
  passed,
  total,
  ok,
  note,
  onClick,
}: {
  title: string;
  passed: number;
  total: number;
  ok: boolean;
  note: string;
  onClick: () => void;
}) {
  return (
    <button type="button" className={`score-card ${ok ? "ok" : "gap"}`} onClick={onClick}>
      <div className="caption">{title}</div>
      <div className="status-word" style={{ fontSize: "1.35rem" }}>
        {passed}/{total}
      </div>
      <div className="caption">{note}</div>
    </button>
  );
}

function GoldenRow({
  c,
  onRun,
}: {
  c: QualityCase;
  onRun: (e: ExceptionEvent) => void;
}) {
  return (
    <div className="case-row">
      <div>
        <strong>{c.title}</strong>
        <div className="caption">
          {catLabel(c.category)} · expect {String(c.expected?.action_words || c.human_outcome)}
        </div>
        {!c.pass && c.errors && c.errors.length > 0 && (
          <div className="caption" style={{ color: "var(--danger)" }}>
            {c.errors.join(" · ")}
          </div>
        )}
      </div>
      <StatusPill tone={c.pass ? "ok" : "danger"}>
        {c.pass ? "Pass" : "Fail"}
      </StatusPill>
      <button className="btn" type="button" onClick={() => onRun(c.event)}>
        Run
      </button>
    </div>
  );
}

function catLabel(raw: string) {
  const map: Record<string, string> = {
    false_positive: "False alarms",
    injection: "Safety / injection",
    cascade: "After a reroute",
    cold_chain: "Cold chain",
    ambiguous: "Ambiguous cases",
    missed_scan: "Missed scans",
    customs: "Customs holds",
    appointment: "Appointments",
    reroute: "Reroutes",
  };
  return map[raw] || raw.replace(/_/g, " ");
}
