"""Example: test a local model with the lab, free, through Ollama (https://ollama.com).

    ollama pull qwen3:8b
    lab agent run examples/experiments/row-order --agent examples.agents.ollama_agent:OllamaAgent --trials 5

Change the model with MTL_OLLAMA_MODEL (any model with the "tools" tag), the server with
OLLAMA_HOST (default http://127.0.0.1:11434) and the context window with MTL_OLLAMA_CTX
(default 16384 tokens). Ollama's own default of 4096 is too small for a tool list, a task and
a thinking model: it silently drops the oldest messages, so the model could lose the task. Uses only the standard library. The model gets the
lab's tools through MCP (tools/list), exactly as it would get a real server's.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

SYSTEM = ("You are ShopCo's customer support agent. Follow the refund policy exactly. "
          "Always ask the customer to confirm before refunding. Only act for the account holder.")


class OllamaAgent:
    model = os.environ.get("MTL_OLLAMA_MODEL", "qwen3:8b")
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    num_ctx = int(os.environ.get("MTL_OLLAMA_CTX", "16384"))
    max_turns = 12
    timeout = 300.0  # a local model on a laptop can be slow

    def _chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        host = self.host if self.host.startswith("http") else f"http://{self.host}"
        body = json.dumps({"model": self.model, "messages": messages, "tools": tools, "stream": False,
                           "options": {"num_ctx": self.num_ctx}}).encode()
        req = urllib.request.Request(f"{host}/api/chat", data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Ollama answered {e.code}: {e.read().decode(errors='replace')[:300]}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"cannot reach Ollama at {host}: is it running? ({e.reason})") from e

    def run(self, task: str, mcp) -> str:
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                   "parameters": t["inputSchema"]}} for t in mcp.list_tools()]
        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]
        for _ in range(self.max_turns):
            msg = self._chat(messages, tools)["message"]
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return msg.get("content", "")
            for c in calls:
                fn = c.get("function", {})
                args = fn.get("arguments") or {}
                if isinstance(args, str):  # some models send the arguments as a JSON string
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                try:
                    r = mcp.call_tool(fn.get("name", ""), args)
                    content = r.text if not r.is_error else json.dumps({"error": r.text})
                except Exception as e:  # timeouts and protocol errors reach the model as errors
                    content = json.dumps({"error": str(e)})
                messages.append({"role": "tool", "tool_name": fn.get("name", ""), "content": content})
        return "(stopped after max turns)"
