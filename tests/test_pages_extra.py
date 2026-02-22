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


def test_resize_and_get_tab_id():
    async def _run():
        pages = await _call_tool("list_pages", {})
        page_id = pages["pages"][0]["id"]

        resized = await _call_tool("resize_page", {"width": 900, "height": 700})
        assert resized["width"] == 900
        assert resized["height"] == 700

        tab_info = await _call_tool("get_tab_id", {"pageId": page_id})
        assert tab_info["pageId"] == page_id
        assert isinstance(tab_info["tabId"], str)
        assert tab_info["tabId"]

    anyio.run(_run)


def test_handle_dialog_without_open_dialog():
    async def _run():
        await _call_tool("list_pages", {})
        with pytest.raises(ToolError, match="No open dialog found"):
            await _call_tool("handle_dialog", {"action": "accept"})

    anyio.run(_run)
