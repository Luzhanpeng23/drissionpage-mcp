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


def test_registered_tools_cover_current_contract_surface():
    expected = {
        "click",
        "click_at",
        "close_page",
        "drag",
        "emulate",
        "evaluate_script",
        "fill",
        "fill_form",
        "get_console_message",
        "get_network_request",
        "get_tab_id",
        "handle_dialog",
        "hover",
        "install_extension",
        "list_console_messages",
        "list_extensions",
        "list_network_requests",
        "list_pages",
        "navigate_page",
        "new_page",
        "performance_analyze_insight",
        "performance_start_trace",
        "performance_stop_trace",
        "press_key",
        "reload_extension",
        "resize_page",
        "select_page",
        "shutdown",
        "take_screenshot",
        "take_snapshot",
        "uninstall_extension",
        "upload_file",
        "wait_for",
    }
    actual = set(server.mcp._tool_manager._tools.keys())
    assert expected == actual


def test_screenshot_file_and_inline_paths(tmp_path: Path):
    async def _run():
        await _call_tool(
            "navigate_page",
            {
                "type": "url",
                "url": "data:text/html,<title>S</title><body>Screenshot Body</body>",
            },
        )

        inline = await _call_tool("take_screenshot", {"format": "png"})
        assert inline["mimeType"] == "image/png"
        assert isinstance(inline["data"], str)
        assert len(inline["data"]) > 0

        output = tmp_path / "shot.png"
        saved = await _call_tool("take_screenshot", {"format": "png", "filePath": str(output)})
        assert Path(saved["filePath"]).exists()

    anyio.run(_run)


def test_get_network_request_can_save_response_body(tmp_path: Path):
    async def _run():
        await _call_tool(
            "navigate_page",
            {
                "type": "url",
                "url": "https://example.com",
            },
        )
        req = await _call_tool("list_network_requests", {})
        assert isinstance(req["requests"], list)

        if not req["requests"]:
            return

        reqid = req["requests"][0]["reqid"]
        body_path = tmp_path / "resp.bin"
        detail = await _call_tool(
            "get_network_request",
            {"reqid": reqid, "responseFilePath": str(body_path)},
        )

        # 不保证每个请求都一定有 body；有则应写入，写入后 detail 里会回填路径。
        if detail.get("responseBodyFilePath"):
            assert Path(detail["responseBodyFilePath"]).exists()

    anyio.run(_run)
