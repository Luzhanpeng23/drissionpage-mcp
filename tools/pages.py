from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

import drission_runtime as runtime


def register_pages_tools(mcp: Any) -> None:
    @mcp.tool(
        name="list_pages",
        description="Get a list of pages open in the browser.",
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True),
    )
    def list_pages() -> dict[str, Any]:
        return {"pages": runtime.list_pages()}

    @mcp.tool(name="new_page", description="Creates a new page")
    def new_page(
        url: str = "about:blank",
        background: bool = False,
        timeout: Annotated[int | None, Field(ge=0)] = None,
    ) -> dict[str, Any]:
        del timeout
        return runtime.new_page(url, background=background)

    @mcp.tool(name="select_page", description="Select a page as context for future tool calls.")
    def select_page(pageId: int, bringToFront: bool = False) -> dict[str, Any]:
        return runtime.select_page(pageId, bring_to_front=bringToFront)

    @mcp.tool(name="close_page", description="Closes the page by its index. The last open page cannot be closed.")
    def close_page(pageId: int) -> dict[str, Any]:
        return runtime.close_page(pageId)

    @mcp.tool(name="navigate_page", description="Navigates the currently selected page to a URL.")
    def navigate_page(
        type: Literal["url", "back", "forward", "reload"] = "url",
        url: str | None = None,
        ignoreCache: bool = False,
        handleBeforeUnload: Literal["accept", "decline"] = "accept",
        initScript: str | None = None,
        timeout: Annotated[int | None, Field(ge=0)] = None,
        pageId: int | None = None,
    ) -> dict[str, Any]:
        return runtime.navigate_page(
            page_id=pageId,
            type=type,
            url=url,
            ignore_cache=ignoreCache,
            handle_before_unload=handleBeforeUnload,
            init_script=initScript,
            timeout=timeout,
        )

    @mcp.tool(name="resize_page", description="Resizes the selected page's window so that the page has specified dimension")
    def resize_page(
        width: Annotated[int, Field(ge=0)],
        height: Annotated[int, Field(ge=0)],
    ) -> dict[str, Any]:
        return runtime.resize_page(width=width, height=height)

    @mcp.tool(name="handle_dialog", description="If a browser dialog was opened, use this command to handle it")
    def handle_dialog(action: Literal["accept", "dismiss"], promptText: str | None = None) -> dict[str, Any]:
        return runtime.handle_dialog(action=action, promptText=promptText)

    @mcp.tool(
        name="get_tab_id",
        description="Get the tab ID of the page",
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    def get_tab_id(pageId: int) -> dict[str, Any]:
        return runtime.get_tab_id(page_id=pageId)
