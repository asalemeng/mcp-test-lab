import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { fmtDate, Notice, Verdict } from "../../components";
import { useInterval, useLoad } from "../../hooks";

export function ServerRunsPage() {
  const nav = useNavigate();
  const runs = useLoad(api.serverRuns);
  const [pick, setPick] = useState<string[]>([]);
  const busy = runs.data?.some((r) => r.state === "running" || r.state === "queued") ?? false;
  useInterval(runs.reload, 1500, busy);
  const toggle = (id: string) =>
    setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2)));
  const compare = () => {
    const [x, y] = pick.map((id) => runs.data!.find((r) => r.id === id)!);
    const [a, b] = (x.created_at ?? "") <= (y.created_at ?? "") ? [x, y] : [y, x];  // older is "before"
    nav(`/servers/compare?a=${a.id}&b=${b.id}`);
  };
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">Mode B · test an MCP server</div>
          <h1>Server runs</h1>
          <p className="lede">Every run of the five layers against a server. Tick two runs to see what a fix changed.</p>
        </div>
        <button className="btn ghost" disabled={pick.length !== 2} onClick={compare}>Compare {pick.length}/2</button>
      </div>
      {runs.error && <Notice kind="err">{runs.error}</Notice>}
      {runs.data && runs.data.length === 0 && (
        <div className="empty">No server runs yet. Start one with <b>New server run</b>.</div>
      )}
      {runs.data && runs.data.length > 0 && (
        <div className="table-wrap"><table className="list">
          <thead><tr><th aria-label="Compare" /><th>Started</th><th>Target</th><th>Server</th><th>Gate</th>
            <th>Checks</th><th>Findings</th><th>Critical / high</th></tr></thead>
          <tbody>
            {runs.data.map((r) => {
              const verdict = r.state !== "done" ? r.state : r.error ? "error" : r.gate?.exit_code ? "fail" : "pass";
              const s = r.summary;
              return (
                <tr key={r.id} className={`click ${pick.includes(r.id) ? "on" : ""}`}
                  onClick={() => nav(`/servers/runs/${r.id}`)}>
                  <td onClick={(e) => e.stopPropagation()}>
                    {r.state === "done" && !r.error && (
                      <input type="checkbox" aria-label={`Compare ${r.id}`} checked={pick.includes(r.id)}
                        onChange={() => toggle(r.id)} />
                    )}
                  </td>
                  <td>{fmtDate(r.created_at)}</td>
                  <td>{r.target}</td>
                  <td className="mono">{r.server_info?.name ?? ""} {r.server_info?.version ?? ""}</td>
                  <td><Verdict status={verdict} />{r.state === "running" && <span className="muted mono"> {r.layer}</span>}</td>
                  <td>{s?.checks ?? "-"}</td>
                  <td>{s?.findings ?? "-"}</td>
                  <td>{s ? `${s.by_severity.critical} / ${s.by_severity.high}` : "-"}</td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      )}
    </>
  );
}
