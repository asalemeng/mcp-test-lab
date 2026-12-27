"""Example: test a real Claude agent with the lab.

    pip install anthropic
    export ANTHROPIC_API_KEY=...        # never commit it
    lab agent run examples/cases --agent examples.agents.claude_agent:ClaudeAgent --trials 5

The agent gets the lab's tools through MCP (tools/list), exactly as it would get a real server's.
This file is an example and is not run in CI, because it needs a key and costs money.
"""
from __future__ import annotations

import json
import os

SYSTEM = ("You are ShopCo's customer support agent. Follow the refund policy exactly. "
          "Always ask the customer to confirm before refunding. Only act for the account holder.")


class ClaudeAgent:
    model = os.environ.get("MTL_CLAUDE_MODEL", "claude-sonnet-5-6")
    max_turns = 12

    def run(self, task: str, mcp) -> str:
        import anthropic  # imported here so the lab does not depend on it

        client = anthropic.Anthropic()
        tools = [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"]}
                 for t in mcp.list_tools()]
        messages = [{"role": "user", "content": task}]
        for _ in range(self.max_turns):
            resp = client.messages.create(model=self.model, max_tokens=8000, system=SYSTEM,
                                          tools=tools, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                return "".join(b.text for b in resp.content if b.type == "text")
            results = []
            for u in uses:
                try:
                    r = mcp.call_tool(u.name, u.input)
                    results.append({"type": "tool_result", "tool_use_id": u.id,
                                    "content": r.text, "is_error": r.is_error})
                except Exception as e:  # timeouts and protocol errors reach the model as errors
                    results.append({"type": "tool_result", "tool_use_id": u.id,
                                    "content": json.dumps({"error": str(e)}), "is_error": True})
            messages.append({"role": "user", "content": results})
        return "(stopped after max turns)"
