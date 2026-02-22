from __future__ import annotations

from typing import Any, Literal, TypedDict

import drission_runtime as runtime

UNSET_ARG = "__UNSET__"

NetworkConditions = Literal[
    "No emulation",
    "Offline",
    "Slow 3G",
    "Fast 3G",
    "Slow 4G",
    "Fast 4G",
]
ColorScheme = Literal["dark", "light", "auto"]


class Geolocation(TypedDict):
    latitude: float
    longitude: float


class Viewport(TypedDict, total=False):
    width: int
    height: int
    deviceScaleFactor: float
    isMobile: bool
    hasTouch: bool
    isLandscape: bool


def _map_unset(value: Any) -> Any:
    return runtime.UNSET if value == UNSET_ARG else value


def register_emulation_tools(mcp: Any) -> None:
    @mcp.tool(name="emulate", description="Emulates various features on the selected page.")
    def emulate(
        networkConditions: NetworkConditions | None | Literal["__UNSET__"] = UNSET_ARG,
        cpuThrottlingRate: float | None | Literal["__UNSET__"] = UNSET_ARG,
        geolocation: Geolocation | None | Literal["__UNSET__"] = UNSET_ARG,
        userAgent: str | None | Literal["__UNSET__"] = UNSET_ARG,
        colorScheme: ColorScheme | None | Literal["__UNSET__"] = UNSET_ARG,
        viewport: Viewport | None | Literal["__UNSET__"] = UNSET_ARG,
        pageId: int | None = None,
    ) -> dict[str, Any]:
        return runtime.emulate(
            page_id=pageId,
            networkConditions=_map_unset(networkConditions),
            cpuThrottlingRate=_map_unset(cpuThrottlingRate),
            geolocation=_map_unset(geolocation),
            userAgent=_map_unset(userAgent),
            colorScheme=_map_unset(colorScheme),
            viewport=_map_unset(viewport),
        )
