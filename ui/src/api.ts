import type {
  CaseDetail, CaseSummary, Comparison, Info, Run, RunListItem, RunStatus, ServerRun, ServerRunListItem,
  ServerRunStatus, TargetDetail, TargetSummary, Validation,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    // The server refuses changing requests without this header (blocks cross-site requests).
    headers: { "Content-Type": "application/json", "X-Lab-Client": "workbench" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, (data as { detail?: string }).detail ?? res.statusText);
  return data as T;
}

const enc = (s: string) => s.split("/").map(encodeURIComponent).join("/");

export const api = {
  info: () => call<Info>("GET", "/api/info"),
  cases: () => call<CaseSummary[]>("GET", "/api/cases"),
  case: (id: string) => call<CaseDetail>("GET", `/api/cases/${encodeURIComponent(id)}`),
  saveCase: (id: string, yaml: string) => call<{ ok: boolean }>("PUT", `/api/cases/${encodeURIComponent(id)}`, { yaml }),
  createCase: (file: string, yaml: string) => call<{ id: string; file: string }>("POST", "/api/cases", { file, yaml }),
  validate: (yaml: string, file?: string) => call<Validation>("POST", "/api/validate", { yaml, file }),
  drafts: () => call<CaseSummary[]>("GET", "/api/drafts"),
  draft: (file: string) => call<{ file: string; yaml: string }>("GET", `/api/drafts/${enc(file)}`),
  saveDraft: (file: string, yaml: string) =>
    call<{ valid: boolean; errors: string[] }>("PUT", `/api/drafts/${enc(file)}`, { yaml }),
  approveDraft: (file: string) => call<{ id: string; file: string }>("POST", `/api/drafts/${enc(file)}/approve`),
  rejectDraft: (file: string) => call<{ kept_as: string }>("POST", `/api/drafts/${enc(file)}/reject`),
  runs: () => call<RunListItem[]>("GET", "/api/runs"),
  run: (id: string) => call<{ status: RunStatus; run: Run | null }>("GET", `/api/runs/${encodeURIComponent(id)}`),
  startRun: (agent: string, case_ids: string[], trials?: number) =>
    call<{ id: string }>("POST", "/api/runs", { agent, case_ids, trials }),
  // Mode B
  targets: () => call<TargetSummary[]>("GET", "/api/targets"),
  target: (file: string) => call<TargetDetail>("GET", `/api/targets/${enc(file)}`),
  serverRuns: () => call<ServerRunListItem[]>("GET", "/api/server-runs"),
  serverRun: (id: string) =>
    call<{ status: ServerRunStatus; run: ServerRun | null }>("GET", `/api/server-runs/${encodeURIComponent(id)}`),
  startServerRun: (body: { target: string; skip: string[]; fail_on: string; fuzz_cases?: number; seed?: number }) =>
    call<{ id: string }>("POST", "/api/server-runs", body),
  compare: (a: string, b: string) =>
    call<Comparison>("GET", `/api/server-runs/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
};
