import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api } from "./api";
import { useLoad } from "./hooks";
import { CasesPage } from "./pages/Cases";
import { CaseEditPage } from "./pages/CaseEdit";
import { DraftsPage } from "./pages/Drafts";
import { NewRunPage } from "./pages/NewRun";
import { RunPage } from "./pages/Run";
import { RunsPage } from "./pages/Runs";
import { ComparePage } from "./pages/servers/Compare";
import { NewServerRunPage } from "./pages/servers/NewServerRun";
import { ServerRunPage } from "./pages/servers/ServerRun";
import { ServerRunsPage } from "./pages/servers/ServerRuns";

export function Top() {
  const nav = useNavigate();
  const servers = useLocation().pathname.startsWith("/servers");
  const info = useLoad(api.info);
  const drafts = useLoad(api.drafts);
  return (
    <header className="top">
      <NavLink to="/" className="brand">MCP test lab<small>{info.data ? `v${info.data.version} · MCP ${info.data.protocol_version}` : ""}</small></NavLink>
      <div className="switch" role="group" aria-label="What to test">
        <Link to="/" className={servers ? "" : "on"} aria-current={servers ? undefined : "page"}>Agents</Link>
        <Link to="/servers" className={servers ? "on" : ""} aria-current={servers ? "page" : undefined}>Servers</Link>
      </div>
      {servers ? (
        <nav className="nav" aria-label="Main">
          <NavLink to="/servers" end>Server runs</NavLink>
        </nav>
      ) : (
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>Runs</NavLink>
          <NavLink to="/cases">Cases</NavLink>
          <NavLink to="/drafts">Drafts{drafts.data?.length ? ` (${drafts.data.length})` : ""}</NavLink>
        </nav>
      )}
      <button className="btn" onClick={() => nav(servers ? "/servers/new" : "/new-run")}>
        {servers ? "New server run" : "New run"}
      </button>
    </header>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <div className="shell">
        <Top />
        <main>
          <Routes>
            <Route path="/" element={<RunsPage />} />
            <Route path="/runs/:id" element={<RunPage />} />
            <Route path="/cases" element={<CasesPage />} />
            <Route path="/cases/new" element={<CaseEditPage isNew />} />
            <Route path="/cases/:id" element={<CaseEditPage />} />
            <Route path="/drafts" element={<DraftsPage />} />
            <Route path="/new-run" element={<NewRunPage />} />
            <Route path="/servers" element={<ServerRunsPage />} />
            <Route path="/servers/new" element={<NewServerRunPage />} />
            <Route path="/servers/runs/:id" element={<ServerRunPage />} />
            <Route path="/servers/compare" element={<ComparePage />} />
            <Route path="*" element={<p className="empty">Page not found.</p>} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
