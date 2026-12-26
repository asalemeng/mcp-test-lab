import { useEffect, useState } from "react";
import { api } from "../api";
import { Notice, Tags, YamlEditor } from "../components";
import { useLoad } from "../hooks";
import type { Validation } from "../types";

export function DraftsPage() {
  const drafts = useLoad(api.drafts);
  const [sel, setSel] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [orig, setOrig] = useState("");
  const [check, setCheck] = useState<Validation | null>(null);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    // Wait for the reload after approve/reject, or we would select the file that just moved.
    if (!sel && !drafts.loading && drafts.data?.length) setSel(drafts.data[0].file);
  }, [drafts.data, drafts.loading, sel]);
  useEffect(() => {
    if (!sel) return;
    api.draft(sel).then((d) => { setText(d.yaml); setOrig(d.yaml); }).catch((e) => setMsg({ kind: "err", text: e.message }));
  }, [sel]);

  const act = async (what: "save" | "approve" | "reject") => {
    if (!sel) return;
    setMsg(null);
    try {
      if (what === "save") { await api.saveDraft(sel, text); setOrig(text); setMsg({ kind: "ok", text: "Draft saved." }); }
      if (what === "approve") {
        if (text !== orig) await api.saveDraft(sel, text);
        const r = await api.approveDraft(sel);
        setMsg({ kind: "ok", text: `Approved: ${r.id} is now in the case folder as ${r.file}. Commit it and open a pull request for review.` });
        setSel(null); drafts.reload();
      }
      if (what === "reject") {
        const r = await api.rejectDraft(sel);
        setMsg({ kind: "ok", text: `Rejected. Kept for the record as ${r.kept_as}.` });
        setSel(null); drafts.reload();
      }
    } catch (e) { setMsg({ kind: "err", text: (e as Error).message }); }
  };

  const current = drafts.data?.find((d) => d.file === sel);
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">AI drafts · people approve (ADR-0021)</div>
          <h1>Drafts</h1>
          <p className="lede">Cases from imports, generators or exploration wait here until someone who knows the business reads them. Approving moves the file into the case folder.</p>
        </div>
      </div>
      {msg && <Notice kind={msg.kind}>{msg.text}</Notice>}
      {drafts.data && drafts.data.length === 0 && <div className="empty">No drafts waiting for review.</div>}
      {drafts.data && drafts.data.length > 0 && (
        <div className="split">
          <nav className="side" aria-label="Drafts">
            {drafts.data.map((d) => (
              <button key={d.file} className={d.file === sel ? "on" : ""} onClick={() => { setSel(d.file); setMsg(null); }}>
                <span><span className="mono faint">{d.id ?? d.file}</span><br /><span className="t">{d.title ?? "invalid draft"}</span></span>
                <span className="tag">{d.provenance ?? "?"}</span>
              </button>
            ))}
          </nav>
          {sel && (
            <div>
              <div className="muted" style={{ marginBottom: 10 }}>Traces to <Tags items={current?.traces_to ?? []} /> · <span className="mono">{sel}</span></div>
              <YamlEditor value={text} onChange={setText} file={sel} onValidation={setCheck} />
              <div className="actions">
                <button className="btn" disabled={!check?.valid} onClick={() => act("approve")}>Approve</button>
                <button className="btn ghost" disabled={text === orig} onClick={() => act("save")}>Save edits</button>
                <button className="btn danger" onClick={() => act("reject")}>Reject</button>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}
