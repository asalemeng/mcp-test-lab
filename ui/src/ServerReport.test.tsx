import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { Report } from "./pages/servers/ServerRun";
import type { ServerCheck, ServerRun } from "./types";

const chk = (o: Partial<ServerCheck>): ServerCheck => ({
  id: "X", layer: "contract", layer_name: "2 · Contract", title: "t", status: "pass", severity: "info", tool: null,
  standard: null, spec_rule: null, message: "", evidence: null, standards: {}, ...o,
});

const run: ServerRun = {
  target: "InvoiceHub (demo)", url: "http://127.0.0.1:8800/mcp", created_at: "2026-12-31T01:00:00Z",
  server_info: { name: "invoicehub", version: "0.9.0" }, protocol_version: "2025-11-25", error: null, tools: [],
  summary: { checks: 3, passed: 1, findings: 2, skipped: 0, by_severity: { info: 0, low: 0, medium: 1, high: 0, critical: 1 } },
  gate: { fail_on: "high", exit_code: 1 },
  checks: [
    chk({ id: "C-03", title: "Unknown argument rejected", status: "fail", severity: "medium", tool: "get_invoice" }),
    chk({ id: "SB-06", layer: "authorization", layer_name: "4 · Authorization", title: "acme cannot use globex's invoice_id",
      status: "fail", severity: "critical", tool: "get_invoice", standard: "SB-06", message: "acme got globex's data",
      evidence: { request: { headers: { Authorization: "Bearer ***" } } }, standards: { owasp_mcp_top10: ["MCP02"] } }),
    chk({ id: "T-01", layer: "transport", layer_name: "1 · Transport", title: "Notifications get 202" }),
  ],
};

const show = () => render(<MemoryRouter><Report id="r1" run={run} /></MemoryRouter>);

test("lists findings worst first and blocks the release", () => {
  show();
  expect(screen.getByText("2 findings")).toBeTruthy();
  expect(screen.getByText(/CI would block this release/)).toBeTruthy();
  const rows = document.querySelectorAll(".finding .sev");
  expect([...rows].map((r) => r.textContent)).toEqual(["critical", "medium"]);
  expect(screen.queryByText("Notifications get 202")).toBeNull();  // passed checks hidden by default
});

test("opens a finding to show evidence and standards", () => {
  show();
  fireEvent.click(screen.getByText(/acme cannot use globex/));
  expect(screen.getByText("OWASP MCP Top 10")).toBeTruthy();
  expect(screen.getByText(/Bearer \*\*\*/)).toBeTruthy();
});

test("filters by layer and can show passed checks", () => {
  show();
  fireEvent.click(screen.getByText("4 · Authorization"));
  expect(document.querySelectorAll(".finding")).toHaveLength(1);
  fireEvent.click(screen.getByText("All layers"));
  fireEvent.click(screen.getByText("Show passed and skipped"));
  expect(screen.getByText("Notifications get 202")).toBeTruthy();
});
