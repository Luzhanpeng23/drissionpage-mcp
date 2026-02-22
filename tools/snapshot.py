from __future__ import annotations

from typing import Annotated, Any

from mcp.types import ToolAnnotations
from pydantic import Field

import drission_runtime as runtime


def register_snapshot_tools(mcp: Any) -> None:
    @mcp.tool(
        name="take_snapshot",
        description="Take a text snapshot of the currently selected page based on the a11y tree. The snapshot lists page elements along with a unique identifier (uid).",
        annotations=ToolAnnotations(readOnlyHint=False),
    )
    def take_snapshot(verbose: bool = False, filePath: str | None = None) -> dict[str, Any]:
        return runtime.take_snapshot(verbose=verbose, filePath=filePath)

    @mcp.tool(
        name="wait_for",
        description="Wait for the specified text to appear on the selected page.",
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    def wait_for(text: str, timeout: Annotated[int | None, Field(ge=0)] = None) -> dict[str, Any]:
        return runtime.wait_for(text=text, timeout=timeout)
