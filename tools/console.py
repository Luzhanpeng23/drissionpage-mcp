from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

import drission_runtime as runtime

MessageType = Literal[
    "log",
    "debug",
    "info",
    "error",
    "warn",
    "dir",
    "dirxml",
    "table",
    "trace",
    "clear",
    "startGroup",
    "startGroupCollapsed",
    "endGroup",
    "assert",
    "profile",
    "profileEnd",
    "count",
    "timeEnd",
    "verbose",
    "issue",
]


def register_console_tools(mcp: Any) -> None:
    @mcp.tool(
        name="list_console_messages",
        description="List all console messages for the currently selected page since the last navigation.",
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    def list_console_messages(
        pageSize: Annotated[int | None, Field(gt=0)] = None,
        pageIdx: Annotated[int | None, Field(ge=0)] = None,
        types: list[MessageType] | None = None,
        includePreservedMessages: bool = False,
    ) -> dict[str, Any]:
        return runtime.list_console_messages(
            pageSize=pageSize,
            pageIdx=pageIdx,
            types=types,
            includePreservedMessages=includePreservedMessages,
        )

    @mcp.tool(
        name="get_console_message",
        description="Gets a console message by its ID. You can get all messages by calling list_console_messages.",
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    def get_console_message(msgid: int) -> dict[str, Any]:
        return runtime.get_console_message(msgid=msgid)
