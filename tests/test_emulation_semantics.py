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


def test_emulate_empty_and_null_semantics():
    async def _run():
        pages = await _call_tool("list_pages", {})
        page_id = pages["pages"][0]["id"]

        # 显式设置某项 emulation。
        emu_set = await _call_tool("emulate", {"colorScheme": "dark"})
        assert emu_set["pageId"] == page_id
        assert emu_set["applied"]["colorScheme"] == "dark"

        # 空参数调用应保持现状，不应重置。
        emu_empty = await _call_tool("emulate", {})
        assert emu_empty["pageId"] == page_id
        assert emu_empty["applied"]["colorScheme"] == "dark"

        # 传 null/auto 的字段应按重置语义处理。
        emu_reset = await _call_tool(
            "emulate",
            {
                "geolocation": None,
                "userAgent": None,
                "viewport": None,
                "colorScheme": "auto",
            },
        )
        assert emu_reset["pageId"] == page_id
        assert emu_reset["applied"]["geolocation"] is None
        assert emu_reset["applied"]["userAgent"] is None
        assert emu_reset["applied"]["viewport"] is None
        assert emu_reset["applied"]["colorScheme"] is None

    anyio.run(_run)


def test_emulate_unsupported_network_conditions():
    async def _run():
        await _call_tool("list_pages", {})
        with pytest.raises(ToolError, match="(Unsupported networkConditions|validation errors for emulateArguments)"):
            await _call_tool("emulate", {"networkConditions": "NotARealMode"})

    anyio.run(_run)


def test_emulate_color_scheme_null_vs_omit():
    async def _run():
        await _call_tool("list_pages", {})

        # 先显式设置为 dark。
        dark = await _call_tool("emulate", {"colorScheme": "dark"})
        assert dark["applied"]["colorScheme"] == "dark"

        # 省略该字段：保持现状。
        omitted = await _call_tool("emulate", {})
        assert omitted["applied"]["colorScheme"] == "dark"

        # 显式 null：重置。
        reset = await _call_tool("emulate", {"colorScheme": None})
        assert reset["applied"]["colorScheme"] is None

    anyio.run(_run)
