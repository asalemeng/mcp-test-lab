import { useState } from "react";
import type { ServerCheck, ServerRunSummary, Severity } from "../../types";

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
export const LAYER_KEYS = ["conformance", "transport", "contract", "fuzz", "authorization", "annotations"] as const;
export const LAYER_NAMES: Record<string, string> = {
  conformance: "1 · Conformance (official suite)", transport: "1 · Transport", contract: "2 · Contract",
  fuzz: "3 · Robustness (fuzz)", authorization: "4 · Authorization", annotations: "5 · Annotation truth",
};
const RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3, info: 4 };

export const bySeverity = (a: ServerCheck, b: ServerCheck) =>
  RANK[a.severity] - RANK[b.severity] || a.id.localeCompare(b.id) || (a.tool ?? "").localeCompare(b.tool ?? "");

export function Sev({ s }: { s: string }) {
  return <span className={`sev ${s}`}>{s}</span>;
}

export function SeverityCounts({ summary }: { summary: ServerRunSummary }) {
  const present = SEVERITIES.filter((s) => summary.by_severity[s]);
  if (!present.length) return <span className="ok-text">none</span>;
  return <span style={{ display: "inline-flex", gap: 6, flexWrap: "wrap" }}>
    {present.map((s) => <span key={s} className={`sev ${s}`}>{summary.by_severity[s]} {s}</span>)}
  </span>;
}

const STANDARD_LABEL: Record<string, string> = {
  owasp_mcp_top10: "OWASP MCP Top 10", owasp_agentic_top10: "OWASP Agentic Top 10",
  owasp_llm_top10: "OWASP LLM Top 10", mitre_atlas: "MITRE ATLAS", nist_ai_600_1: "NIST AI 600-1",
  eu_ai_act: "EU AI Act",
};

function fmt(v: unknown): string {
  return Array.isArray(v) ? v.join(", ") : typeof v === "string" ? v : JSON.stringify(v);
}

/** One check: a row that opens to show what happened, the rule, the standards and the evidence. */
export function CheckRow({ c, open: start = false }: { c: ServerCheck; open?: boolean }) {
  const [open, setOpen] = useState(start);
  const shown = c.status === "fail" ? c.severity : c.status;
  return (
    <div className="finding">
      <button aria-expanded={open} onClick={() => setOpen(!open)}>
        <Sev s={shown} />
        <span>
          <b className="mono">{c.id}</b> {c.title}
          {c.message && <div className="what">{c.message}</div>}
        </span>
        <span className="ref">{c.tool ?? ""}{c.standard ? ` · ${c.standard}` : ""}</span>
      </button>
      {open && (
        <div className="body">
          <dl>
            <dt>Layer</dt><dd>{c.layer_name}</dd>
            {c.tool && <><dt>Tool</dt><dd className="mono">{c.tool}</dd></>}
            {c.spec_rule && <><dt>Rule</dt><dd>{c.spec_rule}</dd></>}
            {Object.entries(c.standards ?? {}).map(([k, v]) => (
              <span key={k} style={{ display: "contents" }}><dt>{STANDARD_LABEL[k] ?? k}</dt><dd>{fmt(v)}</dd></span>
            ))}
          </dl>
          {c.evidence && (
            <>
              <div className="kicker" style={{ marginTop: 10 }}>Evidence (tokens replaced by ***)</div>
              <pre className="json">{JSON.stringify(c.evidence, null, 2)}</pre>
            </>
          )}
        </div>
      )}
    </div>
  );
}
