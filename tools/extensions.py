from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

import drission_runtime as runtime


def register_extensions_tools(mcp: Any) -> None:
    @mcp.tool(name="install_extension", description="Installs a Chrome extension from the given path.")
    def install_extension(path: str) -> dict[str, Any]:
        return runtime.install_extension(path=path)

    @mcp.tool(name="uninstall_extension", description="Uninstalls a Chrome extension by its ID.")
    def uninstall_extension(id: str) -> dict[str, Any]:
        return runtime.uninstall_extension(id=id)

    @mcp.tool(
        name="list_extensions",
        description="Lists all extensions via this server, including their name, ID, version, and enabled status.",
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    def list_extensions() -> dict[str, Any]:
        return runtime.list_extensions()

    @mcp.tool(name="reload_extension", description="Reloads an unpacked Chrome extension by its ID.")
    def reload_extension(id: str) -> dict[str, Any]:
        return runtime.reload_extension(id=id)
