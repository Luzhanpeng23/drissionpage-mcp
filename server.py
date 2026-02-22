from __future__ import annotations

from mcp.server.fastmcp import FastMCP

import drission_runtime as runtime
from tools.console import register_console_tools
from tools.emulation import register_emulation_tools
from tools.extensions import register_extensions_tools
from tools.input import register_input_tools
from tools.network import register_network_tools
from tools.pages import register_pages_tools
from tools.performance import register_performance_tools
from tools.screenshot import register_screenshot_tools
from tools.script import register_script_tools
from tools.snapshot import register_snapshot_tools


mcp = FastMCP(name="drissionpage-mcp-local")

register_console_tools(mcp)
register_emulation_tools(mcp)
register_extensions_tools(mcp)
register_input_tools(mcp)
register_network_tools(mcp)
register_pages_tools(mcp)
register_performance_tools(mcp)
register_screenshot_tools(mcp)
register_script_tools(mcp)
register_snapshot_tools(mcp)


@mcp.tool(name="shutdown", description="Close browser runtime and clear in-memory state.")
def shutdown() -> dict[str, bool]:
    runtime.reset_runtime()
    return {"ok": True}


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
