import { NavLink, Route, Routes, useParams } from "react-router-dom";
import { KillBanner, KillButton } from "./components/KillSwitch";
import LiveToggle from "./components/LiveToggle";
import CaseWorkspace from "./pages/CaseWorkspace";
import Cases from "./pages/Cases";
import Controls from "./pages/Controls";
import Checks from "./pages/Checks";
import Desk from "./pages/Desk";
import HowItWorks from "./pages/HowItWorks";
import NewCase from "./pages/NewCase";
import Playground from "./pages/Playground";
import Release from "./pages/Release";

/** Remount per case so a new run never inherits the previous case's state. */
function CaseRoute() {
  const { threadId } = useParams();
  return <CaseWorkspace key={threadId} />;
}

const links = [
  ["/", "Desk"],
  ["/cases", "Cases"],
  ["/checks", "Checks"],
  ["/playground", "Savings & safety"],
  ["/controls", "Controls"],
  ["/release", "Go-live"],
  ["/how", "About"],
] as const;

export default function App() {
  return (
    <div className="app-shell">
      <header className="topbar">
        <NavLink to="/" className="brand">
          <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
            <rect width="28" height="28" rx="7" fill="#0F5C7A" />
            <path d="M7 19 L14 8 L21 19" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          Shipment Desk
        </NavLink>
        <nav className="top-links">
          {links.map(([to, label]) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) => (isActive ? "active" : undefined)}
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="grow" />
        <a className="top-log" href="/debug/logs" target="_blank" rel="noreferrer">
          Logs
        </a>
        <LiveToggle />
        <KillButton />
        <NavLink to="/new" className="btn primary">
          New case
        </NavLink>
      </header>
      <KillBanner />
      <main className="main">
        <Routes>
          <Route path="/" element={<Desk />} />
          <Route path="/new" element={<NewCase />} />
          <Route path="/cases" element={<Cases />} />
          <Route path="/checks" element={<Checks />} />
          <Route path="/case/:threadId" element={<CaseRoute />} />
          <Route path="/controls" element={<Controls />} />
          <Route path="/playground" element={<Playground />} />
          <Route path="/release" element={<Release />} />
          <Route path="/how" element={<HowItWorks />} />
        </Routes>
      </main>
    </div>
  );
}
