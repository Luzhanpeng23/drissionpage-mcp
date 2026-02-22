import sys
from pathlib import Path

import anyio
import pytest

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


def test_stdio_like_full_tool_chain_smoke():
    async def _run():
        pages = await _call_tool("list_pages", {})
        page_id = pages["pages"][0]["id"]

        await _call_tool(
            "navigate_page",
            {
                "pageId": page_id,
                "type": "url",
                "url": "data:text/html,<title>E2E</title><body>Bridge Chain</body>",
            },
        )
        await _call_tool("emulate", {})
        req = await _call_tool("list_network_requests", {})
        con = await _call_tool("list_console_messages", {})

        assert isinstance(req["requests"], list)
        assert isinstance(con["messages"], list)

    anyio.run(_run)
