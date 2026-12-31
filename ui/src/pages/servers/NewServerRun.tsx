import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../../api";
import { Notice } from "../../components";
import { useLoad } from "../../hooks";
import { LAYER_KEYS, LAYER_NAMES } from "./common";

export function NewServerRunPage() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const targets = useLoad(api.targets);
  const [file, setFile] = useState(params.get("target") ?? "");
  const detail = useLoad(() => (file ? api.target(file) : Promise.resolve(null)), [file]);
  const [skip, setSkip] = useState<Set<string>>(new Set());
  const [failOn, setFailOn] = useState("high");
  const [fuzz, setFuzz] = useState("");
  const [seed, setSeed] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const first = targets.data?.find((t) => t.valid);
    if (!file && first) setFile(first.file);
  }, [targets.data, file]);
  const t = detail.data;
  const toggle = (k: string) => setSkip((s) => { const n = new Set(s); n.has(k) ? n.delete(k) : n.add(k); return n; });
  const start = async () => {
    setErr(null);
    try {
      const r = await api.startServerRun({ target: file, skip: [...skip], fail_on: failOn,
        fuzz_cases: fuzz ? Number(fuzz) : undefined, seed: seed ? Number(seed) : undefined });
      nav(`/servers/runs/${r.id}`);
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <>
      <div className="page-head"><div><div className="kicker">Mode B</div><h1>New server run</h1>
        <p className="lede">Test an MCP server before release. Targets are the <span className="mono">target.yaml</span> files
          in the targets folder; tokens stay on this machine and are never shown here.</p></div></div>
      {err && <Notice kind="err">{err}</Notice>}
      {targets.error && <Notice kind="err">{targets.error}</Notice>}
      {targets.data && targets.data.length === 0 && (
        <div className="empty">No targets found. Start the workbench with <span className="mono">--targets FOLDER</span>.</div>
      )}
      {targets.data && targets.data.length > 0 && (
        <div className="split">
          <nav className="side" aria-label="Targets">
            {targets.data.map((x) => (
              <button key={x.file} className={x.file === file ? "on" : ""} disabled={!x.valid} onClick={() => setFile(x.file)}>
                <span><span className="t">{x.name ?? x.file}</span><br /><span className="mono faint">{x.file}</span>
                  {!x.valid && <><br /><span className="bad-text" style={{ fontSize: 13 }}>{x.error}</span></>}</span>
                <span className="tag">{x.start?.kind ?? "url"}</span>
              </button>
            ))}
          </nav>
          {t && (
            <div className="form" style={{ maxWidth: "none" }}>
              <div className="card">
                <h2 style={{ marginTop: 0 }}>{t.name}</h2>
                <p className="mono">{t.url}</p>
                <p>{t.start?.kind === "container" ? <>Started by the lab in a locked-down container: <span className="mono">{t.start.image}</span></>
                  : t.start?.kind === "command" ? <>Started by the lab as a local command: <span className="mono">{t.start.command}</span></>
                  : "Already running: the lab only connects."}</p>
                <p className="muted">
                  {t.identities?.length ?? 0} identities ({t.identities?.map((i) => `${i.name} → ${i.tenant}`).join(", ")}) ·
                  writes {t.allow_writes ? "allowed" : "off"} · destructive probes {t.allow_destructive ? "allowed" : "off"}
                </p>
                {!t.runnable && <Notice kind="err">This target starts a local command, which runs with your rights. Restart the
                  workbench with <span className="mono">--unsafe-local</span> to allow it, or use <span className="mono">start.container</span>.</Notice>}
                <details><summary>target.yaml (tokens hidden)</summary><pre className="json">{t.yaml}</pre></details>
              </div>
              <div>
                <div style={{ fontWeight: 600 }}>Layers to run</div>
                <div className="checks">
                  {LAYER_KEYS.map((k) => (
                    <label key={k}><input type="checkbox" checked={!skip.has(k)} onChange={() => toggle(k)} />
                      <span>{LAYER_NAMES[k]}</span></label>
                  ))}
                </div>
              </div>
              <label>Gate: fail the run on
                <select value={failOn} onChange={(e) => setFailOn(e.target.value)}>
                  {["critical", "high", "medium", "low"].map((s) => <option key={s} value={s}>{s} or worse</option>)}
                </select>
              </label>
              <label>Fuzz inputs per tool
                <input type="number" min={1} max={1000} placeholder={`as in the target (${t.fuzz_cases ?? 30})`} value={fuzz} onChange={(e) => setFuzz(e.target.value)} />
              </label>
              <label>Fuzz seed
                <input type="number" placeholder="as in the target" value={seed} onChange={(e) => setSeed(e.target.value)} />
                <span className="muted" style={{ fontWeight: 400 }}>The same seed sends the same inputs, so any finding can be repeated.</span>
              </label>
              <div className="actions">
                <button className="btn" disabled={!t.runnable || skip.size === LAYER_KEYS.length} onClick={start}>Start server run</button>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}
