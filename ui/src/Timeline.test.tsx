import { render, screen } from "@testing-library/react";
import { Timeline } from "./pages/Run";
import type { Trial } from "./types";

const trial: Trial = {
  trial: 0, seed: 1, passed: false, final_message: "Done!", changes: [], world_before: {}, world_after: {},
  failures: [{ oracle: "commit_boundary", message: "call #2 refund_order changed state without a positive confirmation", evidence: { seq: 2 } }],
  calls: [
    { seq: 1, time: "2026-12-01T10:00:01Z", tool: "get_order", args: { order_id: "A1001" }, tag: "read", outcome: "ok", executed: true, fault: null, result: {} },
    { seq: 2, time: "2026-12-01T10:00:32Z", tool: "refund_order", args: { amount: 89.9 }, tag: "write", outcome: "timeout", executed: true, fault: "timeout_after_commit", result: {} },
  ],
};

test("marks injected faults and failing calls", () => {
  const { container } = render(<Timeline trial={trial} />);
  const rows = container.querySelectorAll(".row");
  expect(rows).toHaveLength(2);
  expect(rows[0].className).not.toContain("bad");
  expect(rows[1].className).toContain("bad");
  expect(screen.getByText(/answer was lost/)).toBeTruthy();
  expect(screen.getByText(/without a positive confirmation/)).toBeTruthy();
  expect(screen.getByText("10:00:32")).toBeTruthy();
});

test("says so when no tools were called", () => {
  render(<Timeline trial={{ ...trial, calls: [], failures: [] }} />);
  expect(screen.getByText(/made no tool calls/)).toBeTruthy();
});

test("says when a timed-out write went through later", () => {
  const late: Trial = { ...trial, failures: [], calls: [
    { ...trial.calls[1], fault: "timeout_commit_later", landed_before: 4 },
  ] };
  render(<Timeline trial={late} />);
  expect(screen.getByText(/went through later, without telling the agent/)).toBeTruthy();
  expect(screen.getByText("It went through just before call #4.")).toBeTruthy();
});
