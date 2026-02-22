from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

import drission_runtime as runtime


def register_screenshot_tools(mcp: Any) -> None:
    @mcp.tool(name="take_screenshot", description="Take a screenshot of the page or element.")
    def take_screenshot(
        format: Literal["png", "jpeg", "webp"] = "png",
        quality: Annotated[int | None, Field(ge=0, le=100)] = None,
        uid: str | None = None,
        fullPage: bool = False,
        filePath: str | None = None,
    ) -> dict[str, Any]:
        return runtime.take_screenshot(
            format=format,
            quality=quality,
            uid=uid,
            fullPage=fullPage,
            filePath=filePath,
        )
