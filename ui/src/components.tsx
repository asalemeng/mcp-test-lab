import { useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { useDebounced } from "./hooks";
import type { Validation } from "./types";

export function Verdict({ status }: { status: string }) {
  return <span className={`verdict ${status}`}>{status.toUpperCase()}</span>;
}

export function Tags({ items }: { items: string[] }) {
  if (!items.length) return <span className="faint">-</span>;
  return <>{items.map((t) => <span className="tag" key={t}>{t}</span>)}</>;
}

export function Notice({ kind = "", children }: { kind?: "" | "ok" | "err"; children: React.ReactNode }) {
  return <div className={`notice ${kind}`} role={kind === "err" ? "alert" : "status"}>{children}</div>;
}

export const fmtDate = (iso?: string) =>
  iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "-";

export const short = (v: unknown, n = 90) => {
  const s = typeof v === "string" ? v : JSON.stringify(v);
  return s.length > n ? s.slice(0, n - 1) + "…" : s;
};

/** YAML editor with line numbers and live validation against the server's case rules. */
export function YamlEditor({ value, onChange, file, onValidation }: {
  value: string;
  onChange: (v: string) => void;
  file?: string;
  onValidation?: (v: Validation | null) => void;
}) {
  const debounced = useDebounced(value, 350);
  const [check, setCheck] = useState<Validation | null>(null);
  useEffect(() => {
    let live = true;
    if (!debounced.trim() || debounced !== value) { setCheck(null); return; }  // still loading or typing
    api.validate(debounced, file).then((v) => { if (live) { setCheck(v); onValidation?.(v); } })
      .catch(() => { if (live) setCheck(null); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced, file, value]);
  const lines = useMemo(() => value.split("\n").map((_, i) => i + 1).join("\n"), [value]);
  return (
    <div className="editor-wrap">
      <div className="editor">
        <div className="gutter" aria-hidden>{lines}</div>
        <textarea aria-label="Case YAML" spellCheck={false} value={value}
          rows={Math.max(24, value.split("\n").length + 2)}
          onChange={(e) => onChange(e.target.value)} />
      </div>
      <div className={`check ${check?.valid ? "ok" : "no"}`} aria-live="polite">
        <div className="kicker">Live check</div>
        {check === null ? <p className="muted">Checking…</p> : check.valid ? (
          <><h2>Valid case</h2><p className="muted mono">{check.id}</p>
            <p className="muted">Matches the case schema, and its fixture loads.</p></>
        ) : (
          <><h2>{check.errors.length} problem{check.errors.length === 1 ? "" : "s"}</h2>
            <ul>{check.errors.map((e, i) => <li key={i}>{e.trim()}</li>)}</ul>
            <p className="muted">Saving is possible once the case is valid.</p></>
        )}
      </div>
    </div>
  );
}
