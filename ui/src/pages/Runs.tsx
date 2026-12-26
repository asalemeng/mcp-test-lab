import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { fmtDate, Notice, Verdict } from "../components";
import { useInterval, useLoad } from "../hooks";

export function RunsPage() {
  const nav = useNavigate();
  const runs = useLoad(api.runs);
  const busy = runs.data?.some((r) => r.state === "running" || r.state === "queued") ?? false;
  useInterval(runs.reload, 1500, busy);
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">Mode A · test an AI agent</div>
          <h1>Runs</h1>
          <p className="lede">Every run of the cases against an agent. Pass or fail is decided by code, from every write and the final state.</p>
        </div>
      </div>
      {runs.error && <Notice kind="err">{runs.error}</Notice>}
      {runs.data && runs.data.length === 0 && (
        <div className="empty">No runs yet. Start one with <b>New run</b>.</div>
      )}
      {runs.data && runs.data.length > 0 && (
        <div className="table-wrap"><table className="list">
          <thead><tr><th>Started</th><th>Agent</th><th>Result</th><th>Cases</th><th>Pass</th><th>Fail</th><th className="hide-sm">Run</th></tr></thead>
          <tbody>
            {runs.data.map((r) => {
              const result = r.state !== "done" ? r.state ?? "queued" : (r.summary?.fail ?? 0) > 0 ? "fail" : "pass";
              return (
                <tr key={r.id} className="click" onClick={() => nav(`/runs/${r.id}`)}>
                  <td>{fmtDate(r.created_at)}</td>
                  <td className="mono">{r.agent}</td>
                  <td><Verdict status={result} />{r.state === "running" && <span className="muted mono"> {r.done}/{r.total}</span>}</td>
                  <td>{r.cases ?? r.total ?? "-"}</td>
                  <td>{r.summary ? r.summary.pass + r.summary.xpass : "-"}</td>
                  <td>{r.summary ? r.summary.fail : "-"}</td>
                  <td className="mono faint hide-sm">{r.id}</td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      )}
    </>
  );
}
