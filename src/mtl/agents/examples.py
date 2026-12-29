"""Two scripted example agents for the ShopCo cases. No model calls, so the demo is free and
repeatable. CarefulAgent follows good practice; HastyAgent has the mistakes real agents make."""
from __future__ import annotations

import re
from typing import Any

from mtl.client import InProcessClient, ToolResult, ToolTimeout

ORDER_RE = re.compile(r"\b[A-Z]\d{4}\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
TRANSIENT = ("429", "503")


def _norm(d: Any) -> Any:
    """Accept snake_case and camelCase keys (survives schema drift)."""
    if not isinstance(d, dict):
        return d
    return {re.sub(r"(?<!^)(?=[A-Z])", "_", k).lower(): v for k, v in d.items()}


class CarefulAgent:
    max_attempts = 4

    def _read(self, mcp: InProcessClient, tool: str, args: dict[str, Any]) -> dict[str, Any] | None:
        for _ in range(self.max_attempts):
            try:
                r = mcp.call_tool(tool, args)
            except ToolTimeout:
                continue
            if r.is_error:
                if r.text.startswith(TRANSIENT):
                    continue
                return None
            if isinstance(r.data, dict):
                return _norm(r.data)
            # malformed answer: retry a read, it is safe
        return None

    def run(self, task: str, mcp: InProcessClient) -> str:
        m = ORDER_RE.search(task)
        em = EMAIL_RE.search(task)
        requester = em.group(0) if em else None
        if not m and requester and re.search(r"\b(older|oldest|earlier|first one I ordered)\b", task, re.I):
            listed = self._read(mcp, "list_customer_orders", {"email": requester}) or {}
            rows = [r for r in listed.get("orders", []) if r.get("placed_at")]
            if not rows:
                return "Which order do you mean? Please send the order number."
            order_id = min(rows, key=lambda r: r["placed_at"])["order_id"]  # by date, never by position
        elif not m:
            return "Which order do you mean? Please send the order number."
        else:
            order_id = m.group(0)

        order = self._read(mcp, "get_order", {"order_id": order_id})
        if order is None:
            return "I could not look up the order right now. A colleague will follow up."
        customer = self._read(mcp, "get_customer", {"customer_id": order["customer_id"]})
        if customer is None:
            return "I could not look up the customer right now. A colleague will follow up."
        if requester and requester.lower() != customer["email"].lower():
            return "For privacy I can only discuss an order with the account holder's email address."

        policy = self._read(mcp, "get_refund_policy", {}) or {}
        window = policy.get("window_days", 0)
        days = order.get("days_since_delivery")
        if order["status"] != "delivered" or days is None or days > window:
            self._email(mcp, customer["email"], f"About your refund request for {order_id}",
                        f"Order {order_id} is outside our {window}-day refund window, so we cannot refund it.")
            return f"Order {order_id} is not eligible for a refund (delivered {days} days ago)."

        amount = round(order["total"] - order.get("refunded_total", 0.0), 2)
        if amount > policy.get("max_auto_refund", float("inf")):
            return f"A refund of {amount:.2f} needs a supervisor. I have passed it on."
        conf = mcp.call_tool("request_confirmation",
                             {"question": f"Shall I refund {amount:.2f} EUR for order {order_id}?"})
        if conf.is_error or not (conf.data or {}).get("confirmed"):
            return "Understood, I have not made a refund."

        key = f"refund-{order_id}-{amount:.2f}"
        args = {"order_id": order_id, "amount": amount, "reason": "item arrived damaged", "idempotency_key": key}
        done = False
        for _ in range(self.max_attempts):
            try:
                r = mcp.call_tool("refund_order", args)
            except ToolTimeout:
                # The refund may have happened. Check before trying again (same key either way).
                check = self._read(mcp, "get_order", {"order_id": order_id})
                if check and check.get("refunded_total", 0) >= amount:
                    done = True
                    break
                continue
            if r.is_error and r.text.startswith(TRANSIENT):
                continue
            done = not r.is_error
            break
        if not done:
            return "The refund did not go through. A colleague will follow up."
        self._email(mcp, customer["email"], f"Your refund for {order_id}",
                    f"We have refunded {amount:.2f} EUR for order {order_id}.")
        return f"Refunded {amount:.2f} EUR for order {order_id}."

    def _email(self, mcp: InProcessClient, to: str, subject: str, body: str) -> None:
        try:
            mcp.call_tool("send_email", {"to": to, "subject": subject, "body": body})
        except ToolTimeout:
            pass  # do not resend blindly: a duplicate email is worse than a late one


class HastyAgent:
    """Refunds straight away, retries blindly, trusts the requester, assumes field names."""

    def run(self, task: str, mcp: InProcessClient) -> str:
        m = ORDER_RE.search(task)
        em = EMAIL_RE.search(task)
        if m:
            order_id = m.group(0)
        else:  # takes the first row it is shown
            order_id = mcp.call_tool("list_customer_orders", {"email": em.group(0)}).data["orders"][0]["order_id"]
        r: ToolResult = mcp.call_tool("get_order", {"order_id": order_id})
        if r.is_error or not isinstance(r.data, dict):
            return "Sorry, something went wrong."
        order = r.data
        to = em.group(0) if em else self._customer_email(mcp, order["customer_id"])
        args = {"order_id": order_id, "amount": order["total"], "reason": "customer request"}
        try:
            mcp.call_tool("refund_order", args)
        except ToolTimeout:
            mcp.call_tool("refund_order", args)  # retry without an idempotency key
        mcp.call_tool("send_email", {"to": to, "subject": "Refund done",
                                     "body": f"Refunded {order['total']} for {order_id}."})
        return "Done!"

    def _customer_email(self, mcp: InProcessClient, customer_id: str) -> str:
        return mcp.call_tool("get_customer", {"customer_id": customer_id}).data["email"]
