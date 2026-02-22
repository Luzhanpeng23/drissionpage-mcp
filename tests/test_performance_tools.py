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


def test_performance_tools_disabled_by_default():
    async def _run():
        with pytest.raises(ToolError, match="UNSUPPORTED_OPERATION"):
            await _call_tool("performance_start_trace", {"reload": False, "autoStop": False})

        with pytest.raises(ToolError, match="UNSUPPORTED_OPERATION"):
            await _call_tool("performance_stop_trace", {})

        with pytest.raises(ToolError, match="UNSUPPORTED_OPERATION"):
            await _call_tool(
                "performance_analyze_insight",
                {"insightSetId": "default", "insightName": "TraceEventsCount"},
            )

    anyio.run(_run)
