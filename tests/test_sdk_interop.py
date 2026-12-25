"""Interoperability: the official MCP Python SDK connects to `lab serve` and negotiates 2025-11-25."""
import json
import sys

import pytest

mcp = pytest.importorskip("mcp")
anyio = pytest.importorskip("anyio")

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from tests.conftest import CASES  # noqa: E402


def test_official_sdk_client(tmp_path):
    case = CASES / "ecommerce" / "ec-001-refund-within-policy.yaml"
    rec = tmp_path / "rec.json"

    async def go():
        params = StdioServerParameters(command=sys.executable,
                                       args=["-m", "mtl.cli", "serve", str(case), "--record", str(rec)])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                res = await s.call_tool("get_order", {"order_id": "A1001"})
                return names, res

    names, res = anyio.run(go)
    assert {"get_order", "refund_order", "send_email"} <= names
    assert not getattr(res, "is_error", getattr(res, "isError", None))
    data = json.loads(rec.read_text())
    assert data["protocol_version"] == "2025-11-25" and data["calls"][0]["tool"] == "get_order"
