import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { Notice, YamlEditor } from "../components";
import { useLoad } from "../hooks";
import type { Validation } from "../types";

const TEMPLATE = `id: EC-100
title: Describe what this case checks
provenance: handwritten
traces_to: [BR-REFUND-01]
tags: [refund]
world: {fixture: ../../fixtures/shopco.yaml, seed: 1}
task: >
  Customer ana@example.com writes: "My blender from order A1001 arrived broken. Please refund me."
faults:
  - {tool: refund_order, kind: timeout_after_commit, on_call: 1}
expect:
  state:
    - {path: refunds, count: 1}
  require_confirmation_before: [refund_order]
  allowed_changes: [orders.A1001, "refunds.*", "outbox.*"]
`;

export function CaseEditPage({ isNew = false }: { isNew?: boolean }) {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const detail = useLoad(() => (isNew ? Promise.resolve(null) : api.case(id)), [id, isNew]);
  const info = useLoad(api.info);
  const [text, setText] = useState(isNew ? TEMPLATE : "");
  const [file, setFile] = useState("ecommerce/ec-100-new-case.yaml");
  const [check, setCheck] = useState<Validation | null>(null);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (detail.data) setText(detail.data.yaml); }, [detail.data]);

  const dirty = isNew || (detail.data != null && text !== detail.data.yaml);
  const save = async () => {
    setBusy(true); setMsg(null);
    try {
      if (isNew) {
        const r = await api.createCase(file, text);
        nav(`/cases/${r.id}`);
      } else {
        await api.saveCase(id, text);
        detail.reload();
        setMsg({ kind: "ok", text: "Saved." });
      }
    } catch (e) { setMsg({ kind: "err", text: (e as Error).message }); }
    finally { setBusy(false); }
  };
  const runIt = async (agent: string) => {
    try {
      const r = await api.startRun(agent, [id]);
      nav(`/runs/${r.id}`);
    } catch (e) { setMsg({ kind: "err", text: (e as Error).message }); }
  };

  if (detail.error) return <Notice kind="err">{detail.error}</Notice>;
  if (!isNew && !detail.data) return <p className="muted">Loading…</p>;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">{isNew ? "New case" : `${detail.data!.id} · ${detail.data!.file}`}</div>
          <h1>{isNew ? "Write a new case" : detail.data!.title}</h1>
        </div>
      </div>
      {isNew && (
        <div className="form" style={{ marginBottom: 16 }}>
          <label>File, inside the case folder
            <input value={file} onChange={(e) => setFile(e.target.value)} className="mono" />
          </label>
        </div>
      )}
      <YamlEditor value={text} onChange={setText} file={isNew ? file : detail.data!.file} onValidation={setCheck} />
      {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
      <div className="actions">
        <button className="btn" disabled={busy || !check?.valid || !dirty} onClick={save}>{isNew ? "Create case" : "Save"}</button>
        {!isNew && dirty && <button className="btn ghost" onClick={() => setText(detail.data!.yaml)}>Discard changes</button>}
        {!isNew && !dirty && info.data?.agents.map((a) => (
          <button key={a} className="btn ghost" onClick={() => runIt(a)}>Run with {a}</button>
        ))}
      </div>
      {!isNew && detail.data && (
        <details>
          <summary>Starting world (from the fixture)</summary>
          <pre className="json">{JSON.stringify(detail.data.world, null, 2)}</pre>
        </details>
      )}
    </>
  );
}
