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


def test_snapshot_wait_for_and_script_eval():
    async def _run():
        pages = await _call_tool("list_pages", {})
        page_id = pages["pages"][0]["id"]

        await _call_tool(
            "navigate_page",
            {
                "pageId": page_id,
                "type": "url",
                "url": "data:text/html,<title>SnapTest</title><body>Hello Snapshot</body>",
            },
        )

        waited = await _call_tool("wait_for", {"text": "Hello Snapshot", "timeout": 5000})
        assert waited["ok"] is True

        snap = await _call_tool("take_snapshot", {})
        assert snap["pageId"] == page_id
        assert isinstance(snap["snapshot"], str)
        assert len(snap["snapshot"]) > 0

        eval_result = await _call_tool("evaluate_script", {"function": "() => document.title"})
        assert eval_result["result"] == "SnapTest"

    anyio.run(_run)
