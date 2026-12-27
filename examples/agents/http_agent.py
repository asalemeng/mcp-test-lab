"""Example black-box agent: a separate program that only knows the lab's MCP URL.

    lab agent run examples/cases --agent "command:python examples/agents/http_agent.py --url {mcp_url}"
    lab agent run examples/cases --agent "command:python examples/agents/http_agent.py --url {mcp_url} --hasty"

It speaks MCP over Streamable HTTP and runs the same logic as the built-in careful or hasty agent.
Your own agent can be written in any language: read the task from MTL_TASK, connect to the URL,
use the tools, print a final message and exit with 0.
"""
import argparse
import os
import sys

from mtl.agents.examples import CarefulAgent, HastyAgent
from mtl.http_client import HttpMcpClient


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("MTL_MCP_URL"))
    ap.add_argument("--hasty", action="store_true")
    a = ap.parse_args()
    if not a.url:
        print("no MCP URL: pass --url or set MTL_MCP_URL", file=sys.stderr)
        return 2
    mcp = HttpMcpClient(a.url, client_name="example-http-agent")
    mcp.initialize()
    try:
        print((HastyAgent() if a.hasty else CarefulAgent()).run(os.environ["MTL_TASK"], mcp))
    finally:
        mcp.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
