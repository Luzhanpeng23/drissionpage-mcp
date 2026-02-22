from __future__ import annotations

from typing import Any, TypedDict

import drission_runtime as runtime


class EvaluateScriptArg(TypedDict):
    uid: str


def register_script_tools(mcp: Any) -> None:
    @mcp.tool(
        name="evaluate_script",
        description="Evaluate a JavaScript function inside the currently selected page. Returns the response as JSON, so returned values have to be JSON-serializable.",
    )
    def evaluate_script(function: str, args: list[EvaluateScriptArg] | None = None) -> dict[str, Any]:
        return runtime.evaluate_script(function=function, args=args)
