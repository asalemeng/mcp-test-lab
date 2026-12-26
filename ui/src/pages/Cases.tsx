import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Notice, Tags } from "../components";
import { useLoad } from "../hooks";

export function CasesPage() {
  const nav = useNavigate();
  const cases = useLoad(api.cases);
  const info = useLoad(api.info);
  return (
    <>
      <div className="page-head">
        <div>
          <div className="kicker">{info.data?.cases_dir}</div>
          <h1>Cases</h1>
          <p className="lede">Each case is a YAML file: the world it starts from, the task, the faults to inject and what must be true at the end.</p>
        </div>
        <button className="btn" onClick={() => nav("/cases/new")}>New case</button>
      </div>
      {cases.error && <Notice kind="err">{cases.error}</Notice>}
      {cases.data && (
        <div className="table-wrap"><table className="list">
          <thead><tr><th>ID</th><th>Title</th><th>Traces to</th><th>Provenance</th><th>Faults</th><th>Trials</th><th className="hide-sm">File</th></tr></thead>
          <tbody>
            {cases.data.map((c) => (
              <tr key={c.file} className={c.valid ? "click" : ""} onClick={() => c.id && nav(`/cases/${c.id}`)}>
                <td className="mono">{c.id ?? <span style={{ color: "var(--red)" }}>invalid</span>}</td>
                <td>{c.title ?? <span className="muted">{c.error?.split("\n")[0]}</span>}
                  {c.characterisation && <span className="tag" title="Expected values taken from current behaviour">characterisation</span>}</td>
                <td><Tags items={c.traces_to} /></td>
                <td className="mono">{c.provenance}</td>
                <td>{c.faults || "-"}</td>
                <td>{c.trials}</td>
                <td className="mono faint hide-sm">{c.file}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </>
  );
}
