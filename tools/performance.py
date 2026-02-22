from __future__ import annotations

from typing import Any

import drission_runtime as runtime


def register_performance_tools(mcp: Any) -> None:
    @mcp.tool(
        name="performance_start_trace",
        description="Starts a performance trace recording on the selected page. This can be used to look for performance problems and insights to improve the performance of the page. It will also report Core Web Vital (CWV) scores for the page.",
    )
    def performance_start_trace(reload: bool, autoStop: bool, filePath: str | None = None) -> dict[str, Any]:
        return runtime.performance_start_trace(reload=reload, autoStop=autoStop, filePath=filePath)

    @mcp.tool(
        name="performance_stop_trace",
        description="Stops the active performance trace recording on the selected page.",
    )
    def performance_stop_trace(filePath: str | None = None) -> dict[str, Any]:
        return runtime.performance_stop_trace(filePath=filePath)

    @mcp.tool(
        name="performance_analyze_insight",
        description="Provides more detailed information on a specific Performance Insight of an insight set that was highlighted in the results of a trace recording.",
    )
    def performance_analyze_insight(insightSetId: str, insightName: str) -> dict[str, Any]:
        return runtime.performance_analyze_insight(insightSetId=insightSetId, insightName=insightName)
