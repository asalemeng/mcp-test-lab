import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api";
import { fmtDate, Notice } from "../../components";
import { useLoad } from "../../hooks";
import type { CompareSide, ServerCheck } from "../../types";
import { CheckRow } from "./common";

function Side({ m, label }: { m: CompareSide; label: string }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <b><Link to={`/servers/runs/${m.id}`}>{m.server_info.name ?? m.target} {m.server_info.version ?? ""}</Link></b>
      <span>{fmtDate(m.created_at)} · {m.summary.findings} findings · exit {m.exit_code ?? "?"}</span>
    </div>
  );
}

function Column({ title, items, cls, empty }: { title: string; items: ServerCheck[]; cls: string; empty: string }) {
  return (
    <section>
      <h2 className={cls}>{title} ({items.length})</h2>
      {items.length === 0 ? <p className="muted">{empty}</p>
        : <div className="findings" style={{ borderTop: 0 }}>{items.map((c, i) => <CheckRow key={i} c={c} />)}</div>}
    </section>
  );
}

export function ComparePage() {
  const [p] = useSearchParams();
  const a = p.get("a") ?? "", b = p.get("b") ?? "";
  const res = useLoad(() => api.compare(a, b), [a, b]);
  if (res.error) return <Notice kind="err">{res.error}</Notice>;
  const d = res.data;
  if (!d) return <p className="muted">Loading…</p>;
  return (
    <>
      <div className="page-head"><div><div className="kicker">Compare two server runs</div>
        <h1>{d.fixed.length} fixed · {d.new.length} new · {d.still.length} still open</h1>
        <p className="lede">Findings are matched by check, tool and title. "Before" is the older run.</p></div></div>
      {!d.same_target && <Notice kind="err">These runs tested different targets, so the comparison may not mean much.</Notice>}
      <div className="stats"><Side m={d.meta[0]} label="Before" /><Side m={d.meta[1]} label="After" /></div>
      <div className="cols3" style={{ marginTop: 20 }}>
        <Column title="Fixed" items={d.fixed} cls="ok-text" empty="Nothing was fixed." />
        <Column title="New" items={d.new} cls="bad-text" empty="No new findings." />
        <Column title="Still open" items={d.still} cls="" empty="Nothing left over." />
      </div>
    </>
  );
}
