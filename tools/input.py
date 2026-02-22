from __future__ import annotations

from typing import Any, TypedDict

import drission_runtime as runtime


class FillFormElement(TypedDict):
    uid: str
    value: str


def register_input_tools(mcp: Any) -> None:
    @mcp.tool(name="click", description="Clicks on the provided element")
    def click(uid: str, dblClick: bool = False, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.click(uid=uid, dblClick=dblClick, includeSnapshot=includeSnapshot)

    @mcp.tool(name="click_at", description="Clicks at the provided coordinates")
    def click_at(x: float, y: float, dblClick: bool = False, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.click_at(x=x, y=y, dblClick=dblClick, includeSnapshot=includeSnapshot)

    @mcp.tool(name="hover", description="Hover over the provided element")
    def hover(uid: str, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.hover(uid=uid, includeSnapshot=includeSnapshot)

    @mcp.tool(name="fill", description="Type text into a input, text area or select an option from a <select> element.")
    def fill(uid: str, value: str, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.fill(uid=uid, value=value, includeSnapshot=includeSnapshot)

    @mcp.tool(name="drag", description="Drag an element onto another element")
    def drag(from_uid: str, to_uid: str, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.drag(from_uid=from_uid, to_uid=to_uid, includeSnapshot=includeSnapshot)

    @mcp.tool(name="fill_form", description="Fill out multiple form elements at once")
    def fill_form(elements: list[FillFormElement], includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.fill_form(elements=elements, includeSnapshot=includeSnapshot)

    @mcp.tool(name="upload_file", description="Upload a file through a provided element.")
    def upload_file(uid: str, filePath: str, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.upload_file(uid=uid, filePath=filePath, includeSnapshot=includeSnapshot)

    @mcp.tool(
        name="press_key",
        description="Press a key or key combination. Use this when other input methods like fill() cannot be used (e.g., keyboard shortcuts, navigation keys, or special key combinations).",
    )
    def press_key(key: str, includeSnapshot: bool = False) -> dict[str, Any]:
        return runtime.press_key(key=key, includeSnapshot=includeSnapshot)
