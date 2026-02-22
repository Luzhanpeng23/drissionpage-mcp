import sys
from pathlib import Path

import anyio
import pytest
from mcp.server.fastmcp.exceptions import ToolError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import server
import drission_runtime as runtime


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


def test_mvp_main_chain():
    async def _run():
        pages = await _call_tool("list_pages")
        assert "pages" in pages
        assert len(pages["pages"]) >= 1

        page_id = pages["pages"][0]["id"]
        nav = await _call_tool(
            "navigate_page",
            {"pageId": page_id, "type": "url", "url": "https://example.com"},
        )
        assert nav["pageId"] == page_id

        emu = await _call_tool("emulate", {})
        assert emu["pageId"] == page_id

        req = await _call_tool("list_network_requests", {})
        assert "requests" in req
        assert isinstance(req["requests"], list)

        con = await _call_tool("list_console_messages", {})
        assert "messages" in con
        assert isinstance(con["messages"], list)

    anyio.run(_run)


def test_invalid_page_id_path():
    async def _run():
        await _call_tool("list_pages", {})
        with pytest.raises(ToolError, match="Page not found"):
            await _call_tool("select_page", {"pageId": 999999})

    anyio.run(_run)


def test_unsupported_emulate_param_path():
    async def _run():
        await _call_tool("list_pages", {})
        with pytest.raises(ToolError, match="(Unsupported networkConditions|validation errors for emulateArguments)"):
            await _call_tool("emulate", {"networkConditions": "NotARealMode"})

    anyio.run(_run)


def test_empty_network_and_console_return_empty_lists():
    async def _run():
        page = await _call_tool("new_page", {"url": "about:blank"})
        await _call_tool("select_page", {"pageId": page["id"]})

        req = await _call_tool("list_network_requests", {})
        con = await _call_tool("list_console_messages", {})

        assert req["requests"] == []
        assert con["messages"] == []

    anyio.run(_run)
