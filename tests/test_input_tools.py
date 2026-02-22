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


def test_click_at_and_press_key_happy_path():
    async def _run():
        await _call_tool("list_pages", {})

        click_result = await _call_tool("click_at", {"x": 10, "y": 10})
        assert click_result["ok"] is True

        key_result = await _call_tool("press_key", {"key": "Enter"})
        assert key_result["ok"] is True

    anyio.run(_run)


def test_uid_based_input_invalid_uid_path():
    async def _run():
        await _call_tool("list_pages", {})

        with pytest.raises(ToolError, match="Unknown uid"):
            await _call_tool("fill", {"uid": "n999999", "value": "hello"})

        with pytest.raises(ToolError, match="Unknown uid"):
            await _call_tool("upload_file", {"uid": "n999999", "filePath": __file__})

    anyio.run(_run)
