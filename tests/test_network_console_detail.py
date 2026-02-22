import sys
from pathlib import Path

import anyio
import pytest
from mcp.server.fastmcp.exceptions import ToolError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import drission_runtime as runtime
import server


@pytest.fixture(autouse=True)
def _reset_runtime_fixture():
    runtime.reset_runtime()
    yield
    runtime.reset_runtime()


async def _call_tool(name: str, arguments: dict | None = None):
    arguments = arguments or {}
    return await server.mcp._tool_manager.call_tool(
        name,
        arguments,
        context=None,
        convert_result=False,
    )


def test_network_and_console_detail_paths():
    async def _run():
        await _call_tool(
            "new_page",
            {"url": "data:text/html,<title>N</title><script>console.log('hello')</script><body>OK</body>"},
        )

        req = await _call_tool("list_network_requests", {})
        con = await _call_tool("list_console_messages", {})

        assert "requests" in req
        assert "messages" in con

        # 覆盖省略 reqid 的兜底路径（可能返回消息，也可能使用最近选中请求）。
        req_detail = await _call_tool("get_network_request", {})
        assert isinstance(req_detail, dict)

        if con["messages"]:
            msgid = con["messages"][-1]["msgid"]
            msg = await _call_tool("get_console_message", {"msgid": msgid})
            assert msg["msgid"] == msgid

        with pytest.raises(ToolError, match="Console message not found"):
            await _call_tool("get_console_message", {"msgid": 999999})

    anyio.run(_run)
