export interface Info {
  version: string;
  protocol_version: string;
  cases_dir: string;
  runs_dir: string;
  drafts_dir: string;
  agents: string[];
  targets_dir?: string | null;
  allow_local?: boolean;
}

export interface CaseSummary {
  id: string | null;
  file: string;
  title: string | null;
  provenance: string | null;
  characterisation: boolean;
  traces_to: string[];
  tags: string[];
  trials: number | null;
  pack: string | null;
  faults: number;
  valid: boolean;
  error: string | null;
}

export interface CaseDetail extends CaseSummary {
  yaml: string;
  world: Record<string, Record<string, Record<string, unknown>>>;
}

export interface Validation {
  valid: boolean;
  errors: string[];
  id: string | null;
}

export interface RunStatus {
  state: "queued" | "running" | "done" | "error";
  done?: number;
  total?: number;
  current?: string;
  agent?: string;
  exit_code?: number;
  error?: string;
}

export interface RunListItem extends Partial<RunStatus> {
  id: string;
  agent?: string;
  created_at?: string;
  summary?: Record<"pass" | "fail" | "xfail" | "xpass", number>;
  cases?: number;
}

export interface Call {
  seq: number;
  time: string;
  tool: string;
  args: Record<string, unknown>;
  tag: string | null;
  outcome: string;
  executed: boolean;
  fault: string | null;
  result: unknown;
  landed_before?: number | "end" | null;
}

export interface Failure {
  oracle: string;
  message: string;
  evidence: Record<string, unknown>;
}

export interface Change {
  key: string;
  kind: "added" | "removed" | "changed";
  fields: string[];
}

export interface Trial {
  trial: number;
  seed: number;
  passed: boolean;
  failures: Failure[];
  final_message: string | null;
  calls: Call[];
  changes: Change[];
  world_before: Record<string, Record<string, Record<string, unknown>>>;
  world_after: Record<string, Record<string, Record<string, unknown>>>;
}

export interface CaseResult {
  id: string;
  title: string;
  status: "pass" | "fail" | "xfail" | "xpass";
  provenance: string;
  traces_to: string[];
  tags: string[];
  trials: number;
  passes: number;
  pass_at_k: boolean;
  pass_hat_k: boolean;
  pass_rate_ci95: [number, number];
  runs: Trial[];
}

export interface Run {
  tool: string;
  version: string;
  protocol_version: string;
  agent: string;
  created_at: string;
  summary: Record<"pass" | "fail" | "xfail" | "xpass", number>;
  cases: CaseResult[];
}

// ---- Mode B ---------------------------------------------------------------
export type Severity = "info" | "low" | "medium" | "high" | "critical";

export interface TargetSummary {
  file: string;
  valid: boolean;
  error: string | null;
  name?: string;
  url?: string;
  start?: { kind: "container"; image: string } | { kind: "command"; command: string } | null;
  identities?: { name: string; tenant: string; scopes: string[]; token_from: string }[];
  tenants?: string[];
  allow_writes?: boolean;
  allow_destructive?: boolean;
  conformance?: boolean;
  fuzz_cases?: number;
}

export interface TargetDetail extends TargetSummary {
  yaml: string;
  runnable: boolean;
}

export interface ServerCheck {
  id: string;
  layer: string;
  layer_name: string;
  title: string;
  status: "pass" | "fail" | "skip";
  severity: Severity;
  tool: string | null;
  standard: string | null;
  spec_rule: string | null;
  message: string;
  evidence: Record<string, unknown> | null;
  standards: Record<string, unknown>;
}

export interface ServerRunSummary {
  checks: number;
  passed: number;
  findings: number;
  skipped: number;
  by_severity: Record<Severity, number>;
}

export interface ServerRun {
  target: string;
  url: string;
  created_at: string;
  server_info: { name?: string; version?: string };
  protocol_version: string | null;
  error: string | null;
  tools: { name: string; annotations: Record<string, unknown> }[];
  summary: ServerRunSummary;
  checks: ServerCheck[];
  gate: { fail_on: Severity; exit_code: number };
}

export interface ServerRunStatus {
  state: "queued" | "running" | "done" | "error";
  target?: string;
  file?: string;
  layer?: string;
  exit_code?: number;
  error?: string;
}

export interface ServerRunListItem extends ServerRunStatus {
  id: string;
  created_at?: string;
  summary?: ServerRunSummary;
  gate?: { fail_on: Severity; exit_code: number };
  server_info?: { name?: string; version?: string };
}

export interface Comparison {
  same_target: boolean;
  fixed: ServerCheck[];
  new: ServerCheck[];
  still: ServerCheck[];
  meta: [CompareSide, CompareSide];
}

export interface CompareSide {
  id: string;
  target: string;
  created_at: string;
  server_info: { name?: string; version?: string };
  summary: ServerRunSummary;
  exit_code?: number;
}
