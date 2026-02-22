from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

import drission_runtime as runtime

ResourceType = Literal[
    "document",
    "stylesheet",
    "image",
    "media",
    "font",
    "script",
    "texttrack",
    "xhr",
    "fetch",
    "prefetch",
    "eventsource",
    "websocket",
    "manifest",
    "signedexchange",
    "ping",
    "cspviolationreport",
    "preflight",
    "fedcm",
    "other",
]


def register_network_tools(mcp: Any) -> None:
    @mcp.tool(
        name="list_network_requests",
        description="List all requests for the currently selected page since the last navigation.",
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    def list_network_requests(
        pageSize: Annotated[int | None, Field(gt=0)] = None,
        pageIdx: Annotated[int | None, Field(ge=0)] = None,
        resourceTypes: list[ResourceType] | None = None,
        includePreservedRequests: bool = False,
    ) -> dict[str, Any]:
        return runtime.list_network_requests(
            pageSize=pageSize,
            pageIdx=pageIdx,
            resourceTypes=resourceTypes,
            includePreservedRequests=includePreservedRequests,
        )

    @mcp.tool(
        name="get_network_request",
        description="Gets a network request by an optional reqid, if omitted returns the currently selected request in the DevTools Network panel.",
    )
    def get_network_request(
        reqid: int | None = None,
        requestFilePath: str | None = None,
        responseFilePath: str | None = None,
    ) -> dict[str, Any]:
        return runtime.get_network_request(
            reqid=reqid,
            requestFilePath=requestFilePath,
            responseFilePath=responseFilePath,
        )
