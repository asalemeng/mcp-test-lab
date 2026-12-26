import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Notice } from "../components";
import { useLoad } from "../hooks";

export function NewRunPage() {
  const nav = useNavigate();
  const info = useLoad(api.info);
  const cases = useLoad(api.cases);
  const [agent, setAgent] = useState("");
  const [trials, setTrials] = useState("");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [err, setErr] = useState<string | null>(null);
  const valid = (cases.data ?? []).filter((c) => c.valid && c.id);
  useEffect(() => { if (info.data && !agent) setAgent(info.data.agents[0]); }, [info.data, agent]);
  useEffect(() => { setChosen(new Set(valid.map((c) => c.id!))); }, [cases.data]); // eslint-disable-line

  const toggle = (id: string) => setChosen((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const start = async () => {
    setErr(null);
    try {
      const r = await api.startRun(agent, [...chosen], trials ? Number(trials) : undefined);
      nav(`/runs/${r.id}`);
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <>
      <div className="page-head"><div><div className="kicker">Mode A</div><h1>New run</h1>
        <p className="lede">Run cases against an agent. Each trial uses its own seed, so faults and IDs differ between trials but every trial can be repeated exactly.</p></div></div>
      {err && <Notice kind="err">{err}</Notice>}
      <div className="form">
        <label>Agent
          <select value={agent} onChange={(e) => setAgent(e.target.value)}>
            {info.data?.agents.map((a) => <option key={a}>{a}</option>)}
          </select>
          <span className="muted" style={{ fontWeight: 400 }}>Only agents allowed when the workbench was started appear here (lab ui --agent …).</span>
        </label>
        <label>Trials per case
          <input type="number" min={1} max={100} placeholder="as set in each case" value={trials} onChange={(e) => setTrials(e.target.value)} />
        </label>
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
            <span>Cases ({chosen.size} of {valid.length})</span>
            <span><button className="btn ghost sm" onClick={() => setChosen(new Set(valid.map((c) => c.id!)))}>All</button>{" "}
              <button className="btn ghost sm" onClick={() => setChosen(new Set())}>None</button></span>
          </div>
          <div className="checks">
            {valid.map((c) => (
              <label key={c.id}><input type="checkbox" checked={chosen.has(c.id!)} onChange={() => toggle(c.id!)} />
                <span><span className="mono">{c.id}</span> {c.title}</span></label>
            ))}
          </div>
        </div>
        <div className="actions"><button className="btn" disabled={!agent || chosen.size === 0} onClick={start}>Start run</button></div>
      </div>
    </>
  );
}
