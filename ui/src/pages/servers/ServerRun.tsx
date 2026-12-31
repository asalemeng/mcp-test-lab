import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api";
import { fmtDate, Notice } from "../../components";
import { useInterval, useLoad } from "../../hooks";
import type { ServerCheck, ServerRun } from "../../types";
import { bySeverity, CheckRow, LAYER_KEYS, LAYER_NAMES, SeverityCounts } from "./common";

export function ServerRunPage() {
  const { id = "" } = useParams();
  const res = useLoad(() => api.serverRun(id), [id]);
  const st = res.data?.status;
  useInterval(res.reload, 1000, st?.state === "running" || st?.state === "queued");
  if (res.error) return <Notice kind="err">{res.error}</Notice>;
  if (!st) return <p className="muted">Loading…</p>;
  if (st.state !== "done" || !res.data?.run) {
    return (
      <div style={{ marginTop: 40 }}>
        <div className="kicker">Server run {id}</div>
        <h1>{st.state === "error" ? "The run stopped" : `Testing ${st.target ?? ""}…`}</h1>
        {st.state === "error" ? <Notice kind="err">{st.error}</Notice>
          : <p className="muted mono">{st.layer ?? "queued"}</p>}
      </div>
    );
  }
  return <Report id={id} run={res.data.run} />;
}

export function Report({ id, run }: { id: string; run: ServerRun }) {
  const [layer, setLayer] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const layers = useMemo(() => {
    const m = new Map<string, ServerCheck[]>();
    for (const c of run.checks) m.set(c.layer, [...(m.get(c.layer) ?? []), c]);
    const order = (k: string) => { const i = (LAYER_KEYS as readonly string[]).indexOf(k); return i < 0 ? 99 : i; };
    return new Map([...m.entries()].sort(([a], [b]) => order(a) - order(b)));  // by layer number, not run order
  }, [run]);
  const shown = run.checks
    .filter((c) => (layer ? c.layer === layer : true) && (all || c.status === "fail"))
    .sort((a, b) => (a.status === "fail" ? 0 : 1) - (b.status === "fail" ? 0 : 1) || bySeverity(a, b));
  const failed = run.gate.exit_code !== 0;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">Server run {id} · {fmtDate(run.created_at)} · MCP {run.protocol_version ?? "?"}</div>
          <h1>{run.target}</h1>
          <p className="lede">
            <span className="mono">{run.url}</span> · server {run.server_info.name ?? "?"} {run.server_info.version ?? ""}.{" "}
            {run.error ? "The run could not complete." : failed
              ? `Findings at ${run.gate.fail_on} or worse: CI would block this release (exit code ${run.gate.exit_code}).`
              : "No findings at the gate: CI would let it through."}
          </p>
        </div>
      </div>
      {run.error && <Notice kind="err">{run.error}</Notice>}
      <div className={`big ${failed ? "fail" : "pass"}`}>{run.summary.findings} finding{run.summary.findings === 1 ? "" : "s"}</div>
      <div className="stats">
        <div className="stat"><b>{run.summary.checks}</b><span>checks</span></div>
        <div className="stat"><b>{run.summary.passed}</b><span>passed</span></div>
        <div className="stat"><b>{run.summary.skipped}</b><span>skipped</span></div>
        <div className="stat"><b><SeverityCounts summary={run.summary} /></b><span>by severity</span></div>
      </div>

      <h2 style={{ marginTop: 26 }}>Layers</h2>
      <div className="table-wrap"><table className="list">
        <thead><tr><th>Layer</th><th>Checks</th><th>Passed</th><th>Findings</th><th>Skipped</th><th aria-label="Bar" /></tr></thead>
        <tbody>
          {[...layers.entries()].map(([k, cs]) => {
            const p = cs.filter((c) => c.status === "pass").length;
            const f = cs.filter((c) => c.status === "fail").length;
            const s = cs.length - p - f;
            return (
              <tr key={k} className={`click ${layer === k ? "on" : ""}`} onClick={() => setLayer(layer === k ? null : k)}>
                <td>{LAYER_NAMES[k] ?? k}</td><td>{cs.length}</td><td>{p}</td>
                <td className={f ? "bad-text" : ""}><b>{f}</b></td><td>{s}</td>
                <td><div className="layer-bar" title={`${p} passed, ${f} findings, ${s} skipped`}>
                  <span className="p" style={{ width: `${(p / cs.length) * 100}%` }} />
                  <span className="f" style={{ width: `${(f / cs.length) * 100}%` }} />
                  <span className="s" style={{ width: `${(s / cs.length) * 100}%` }} />
                </div></td>
              </tr>
            );
          })}
        </tbody>
      </table></div>

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 26 }}>
        <h2>{all ? "All checks" : "Findings"}{layer ? ` in ${LAYER_NAMES[layer] ?? layer}` : ""} ({shown.length})</h2>
        <span>
          {layer && <button className="btn ghost sm" onClick={() => setLayer(null)}>All layers</button>}{" "}
          <button className="btn ghost sm" onClick={() => setAll(!all)}>{all ? "Findings only" : "Show passed and skipped"}</button>
        </span>
      </div>
      {shown.length === 0 ? <div className="empty">Nothing to show here.</div> : (
        <div className="findings">{shown.map((c, i) => <CheckRow key={`${c.id}-${c.tool}-${i}`} c={c} />)}</div>
      )}
      <p className="muted" style={{ marginTop: 18 }}>
        The same results are in <span className="mono">server-run.json</span>, <span className="mono">junit.xml</span> and{" "}
        <span className="mono">summary.md</span> in the run's folder. <Link to="/servers">Back to server runs</Link>
      </p>
    </>
  );
}
