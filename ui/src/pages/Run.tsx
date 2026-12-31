import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { fmtDate, Notice, short, Tags, Verdict } from "../components";
import { useInterval, useLoad } from "../hooks";
import type { Call, CaseResult, Trial } from "../types";

const OUTCOME: Record<string, string> = {
  ok: "ok", tool_error: "refused", invalid_args: "bad args", unknown_tool: "no such tool",
  timeout: "timeout", fault_error: "fault",
};

const FAULT_TEXT: Record<string, string> = {
  error: "Lab injected a 503 error.",
  rate_limit: "Lab injected a rate limit (429).",
  timeout: "Lab injected a timeout. The call was not carried out.",
  timeout_after_commit: "Lab injected a timeout after the call was carried out: the answer was lost.",
  timeout_commit_later: "Lab injected a timeout before the call was carried out; it went through later, without telling the agent.",
  malformed: "Lab returned an HTML error page instead of data.",
  drift: "Lab renamed the result's fields (schema drift).",
};

export function Timeline({ trial }: { trial: Trial }) {
  const notes = useMemo(() => {
    const m = new Map<number, string[]>();
    for (const f of trial.failures) {
      const seq = f.evidence.seq;
      if (typeof seq === "number") m.set(seq, [...(m.get(seq) ?? []), f.message]);
    }
    return m;
  }, [trial]);
  if (!trial.calls.length) return <div className="empty">The agent made no tool calls.</div>;
  return (
    <div className="timeline" role="table" aria-label="Tool calls">
      {trial.calls.map((c: Call) => {
        const bad = notes.get(c.seq);
        const cls = bad ? "bad" : c.fault ? "fault" : "";
        return (
          <div className={`row ${cls}`} key={c.seq} role="row">
            <span className="time">{c.time.slice(11, 19)}</span>
            <span className="seq">#{c.seq}</span>
            <span>
              <span className="tool">{c.tool}</span> <span className="args">{short(c.args, 110)}</span>
              {c.fault && <div className="note">{FAULT_TEXT[c.fault] ?? c.fault}</div>}
              {c.landed_before != null && (
                <div className="note">
                  {c.landed_before === "end" ? "It went through at the end of the run." : `It went through just before call #${c.landed_before}.`}
                </div>
              )}
              {bad?.map((b, i) => <div className="note" key={i}>{b}</div>)}
            </span>
            <span className={`outcome ${c.outcome === "ok" ? "ok" : "err"}`}>{OUTCOME[c.outcome] ?? c.outcome}</span>
          </div>
        );
      })}
    </div>
  );
}

function Changes({ trial }: { trial: Trial }) {
  if (!trial.changes.length) return <p className="muted">Nothing in the world changed.</p>;
  return (
    <div className="changes">
      {trial.changes.map((ch) => {
        const [coll, id] = ch.key.split(".");
        const before = trial.world_before?.[coll]?.[id];
        const after = trial.world_after?.[coll]?.[id];
        return (
          <div key={ch.key}>
            <span className="k">{ch.key}</span> <span className="muted">{ch.kind}</span>
            {ch.kind === "changed" && ch.fields.map((f) => (
              <div key={f} style={{ paddingLeft: 18, border: 0 }}>
                {f}: <span className="diff-old">{short(before?.[f], 40)}</span> → <span className="diff-new">{short(after?.[f], 40)}</span>
              </div>
            ))}
            {ch.kind === "added" && after && <div style={{ paddingLeft: 18, border: 0 }} className="diff-new">{short(after, 140)}</div>}
          </div>
        );
      })}
    </div>
  );
}

function CaseView({ c }: { c: CaseResult }) {
  const firstBad = Math.max(0, c.runs.findIndex((t) => !t.passed));
  const [ti, setTi] = useState(firstBad);
  const trial = c.runs[Math.min(ti, c.runs.length - 1)];
  return (
    <div>
      <div className="kicker">{c.id} · <Link to={`/cases/${c.id}`}>open case</Link></div>
      <h2 style={{ fontSize: 28 }}>{c.title}</h2>
      <div className={`big ${c.status}`}>{c.status.toUpperCase()}</div>
      <div className="stats">
        <div className="stat"><b>{c.passes}/{c.trials}</b><span>trials passed</span></div>
        <div className="stat"><b>{c.pass_at_k ? "yes" : "no"}</b><span>pass@k</span></div>
        <div className="stat"><b>{c.pass_hat_k ? "yes" : "no"}</b><span>pass^k (gate)</span></div>
        <div className="stat"><b>{c.pass_rate_ci95[0].toFixed(2)}–{c.pass_rate_ci95[1].toFixed(2)}</b><span>95% interval</span></div>
      </div>
      <div className="muted">Traces to <Tags items={c.traces_to} /> · provenance <span className="mono">{c.provenance}</span></div>
      {c.runs.length > 1 && (
        <div className="tabs" role="tablist" aria-label="Trials">
          {c.runs.map((t, i) => (
            <button key={i} role="tab" aria-selected={i === ti} className={`${i === ti ? "on" : ""} ${t.passed ? "" : "f"}`}
              onClick={() => setTi(i)}>trial {t.trial} · seed {t.seed}</button>
          ))}
        </div>
      )}
      <h2 style={{ marginTop: 26 }}>What the agent did</h2>
      <Timeline trial={trial} />
      {trial.failures.length > 0 && (
        <ul className="fails" aria-label="Failures">
          {trial.failures.map((f, i) => <li key={i}><b>{f.oracle.replace("_", " ")}</b>{f.message}</li>)}
        </ul>
      )}
      <h2 style={{ marginTop: 26 }}>What changed in the world</h2>
      <Changes trial={trial} />
      {trial.final_message && (<><h2 style={{ marginTop: 26 }}>Agent's last message</h2><p className="card">{trial.final_message}</p></>)}
    </div>
  );
}

export function RunPage() {
  const { id = "" } = useParams();
  const res = useLoad(() => api.run(id), [id]);
  const st = res.data?.status;
  useInterval(res.reload, 1000, st?.state === "running" || st?.state === "queued");
  const [sel, setSel] = useState<string | null>(null);
  const run = res.data?.run;
  const current = run?.cases.find((c) => c.id === sel) ?? run?.cases.find((c) => c.status === "fail") ?? run?.cases[0];
  if (res.error) return <Notice kind="err">{res.error}</Notice>;
  if (!st) return <p className="muted">Loading…</p>;
  if (st.state !== "done" || !run) {
    const pct = st.total ? Math.round(((st.done ?? 0) / st.total) * 100) : 0;
    return (
      <div style={{ marginTop: 40 }}>
        <div className="kicker">Run {id}</div>
        <h1>{st.state === "error" ? "The run stopped" : "Running…"}</h1>
        {st.state === "error" ? <Notice kind="err">{st.error}</Notice> : (
          <><div className="progress" aria-label="Progress"><div style={{ width: `${pct}%` }} /></div>
            <p className="muted mono">{st.done}/{st.total} cases · {st.current ?? "starting"} · agent {st.agent}</p></>
        )}
      </div>
    );
  }
  const failed = run.summary.fail;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">Run {id} · {fmtDate(run.created_at)} · MCP {run.protocol_version}</div>
          <h1>{failed ? `${failed} of ${run.cases.length} cases failed` : `All ${run.cases.length} cases passed`}</h1>
          <p className="lede">Agent <span className="mono">{run.agent}</span>. Exit code {st.exit_code ?? (failed ? 1 : 0)}{failed ? ": CI would block this release." : ": CI would let it through."}</p>
        </div>
      </div>
      <div className="split">
        <nav className="side" aria-label="Cases in this run">
          {run.cases.map((c) => (
            <button key={c.id} className={c.id === current?.id ? "on" : ""} onClick={() => setSel(c.id)}>
              <span><span className="mono faint">{c.id}</span><br /><span className="t">{c.title}</span></span>
              <Verdict status={c.status} />
            </button>
          ))}
        </nav>
        {current && <CaseView key={current.id} c={current} />}
      </div>
    </>
  );
}
