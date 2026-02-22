from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from threading import RLock
from typing import Any


PRESERVED_NAVIGATION_COUNT = 3
MAX_ITEMS_PER_PAGE = 2000


@dataclass
class NetworkRequestRecord:
    reqid: int
    method: str
    url: str
    resourceType: str
    status: int | None
    failed: bool
    requestHeaders: dict[str, Any] = field(default_factory=dict)
    responseHeaders: dict[str, Any] = field(default_factory=dict)
    requestBody: str | None = None
    requestBodyIsTruncated: bool = False
    requestBodyFilePath: str | None = None
    responseBody: str | None = None
    responseBodyIsTruncated: bool = False
    responseBodyFilePath: str | None = None
    responseBodyIsBinary: bool = False
    failure: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "reqid": self.reqid,
            "method": self.method,
            "url": self.url,
            "resourceType": self.resourceType,
            "status": self.status,
            "failed": self.failed,
        }

    def to_detail_dict(self) -> dict[str, Any]:
        return {
            **self.to_dict(),
            "requestHeaders": self.requestHeaders,
            "requestBody": self.requestBody,
            "requestBodyIsTruncated": self.requestBodyIsTruncated,
            "requestBodyFilePath": self.requestBodyFilePath,
            "responseHeaders": self.responseHeaders,
            "responseBody": self.responseBody,
            "responseBodyIsTruncated": self.responseBodyIsTruncated,
            "responseBodyFilePath": self.responseBodyFilePath,
            "responseBodyIsBinary": self.responseBodyIsBinary,
            "failure": self.failure,
        }


@dataclass
class ConsoleMessageRecord:
    msgid: int
    type: str
    text: str
    source: str | None
    url: str | None
    lineNumber: int | None
    columnNumber: int | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "msgid": self.msgid,
            "type": self.type,
            "text": self.text,
            "source": self.source,
            "url": self.url,
            "lineNumber": self.lineNumber,
            "columnNumber": self.columnNumber,
        }


@dataclass
class DialogState:
    open: bool = False
    type: str | None = None
    message: str | None = None
    defaultPrompt: str | None = None


@dataclass
class SnapshotEntry:
    uid: str
    backend_node_id: int
    role: str
    name: str | None
    text: str | None
    frame_id: str | None


@dataclass
class TraceRecording:
    traceId: str
    filePath: str | None
    generatedAt: float
    summary: dict[str, Any]
    rawTracePath: str | None = None
    insightSets: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class PageTracker:
    tab_id: str
    network_listener_started: bool = False
    console_listener_started: bool = False
    current_network: list[NetworkRequestRecord] = field(default_factory=list)
    current_console: list[ConsoleMessageRecord] = field(default_factory=list)
    preserved_network: deque[list[NetworkRequestRecord]] = field(
        default_factory=lambda: deque(maxlen=PRESERVED_NAVIGATION_COUNT)
    )
    preserved_console: deque[list[ConsoleMessageRecord]] = field(
        default_factory=lambda: deque(maxlen=PRESERVED_NAVIGATION_COUNT)
    )
    network_by_reqid: dict[int, NetworkRequestRecord] = field(default_factory=dict)
    console_by_msgid: dict[int, ConsoleMessageRecord] = field(default_factory=dict)
    dialog: DialogState = field(default_factory=DialogState)
    snapshot_seq: int = 0
    snapshot_uid_map: dict[str, SnapshotEntry] = field(default_factory=dict)
    snapshot_stable_to_uid: dict[str, str] = field(default_factory=dict)
    emulation_state: dict[str, Any] = field(
        default_factory=lambda: {
            "networkConditions": None,
            "cpuThrottlingRate": 1,
            "geolocation": None,
            "userAgent": None,
            "colorScheme": None,
            "viewport": None,
            "_initialUserAgent": None,
        }
    )

    def roll_navigation_window(self) -> None:
        if self.current_network:
            self.preserved_network.append(list(self.current_network))
            self.current_network.clear()
        if self.current_console:
            self.preserved_console.append(list(self.current_console))
            self.current_console.clear()
        self.clear_snapshot_index()

    def clear_snapshot_index(self) -> None:
        self.snapshot_uid_map.clear()
        self.snapshot_stable_to_uid.clear()
        self.snapshot_seq += 1

    def put_snapshot_entry(self, stable_key: str, entry: SnapshotEntry) -> None:
        old_uid = self.snapshot_stable_to_uid.get(stable_key)
        if old_uid and old_uid in self.snapshot_uid_map:
            del self.snapshot_uid_map[old_uid]
        self.snapshot_stable_to_uid[stable_key] = entry.uid
        self.snapshot_uid_map[entry.uid] = entry

    def trim(self) -> None:
        if len(self.current_network) > MAX_ITEMS_PER_PAGE:
            overflow = len(self.current_network) - MAX_ITEMS_PER_PAGE
            for dropped in self.current_network[:overflow]:
                self.network_by_reqid.pop(dropped.reqid, None)
            del self.current_network[:overflow]
        if len(self.current_console) > MAX_ITEMS_PER_PAGE:
            overflow = len(self.current_console) - MAX_ITEMS_PER_PAGE
            for dropped in self.current_console[:overflow]:
                self.console_by_msgid.pop(dropped.msgid, None)
            del self.current_console[:overflow]


class RuntimeState:
    def __init__(self) -> None:
        self.lock = RLock()
        self.browser = None
        self.page_id_to_tab_id: dict[int, str] = {}
        self.tab_id_to_page_id: dict[str, int] = {}
        self.trackers: dict[int, PageTracker] = {}
        self.selected_page_id: int | None = None
        self.next_page_id = 1
        self.next_reqid = 1
        self.next_msgid = 1
        self.next_uid = 1
        self.last_selected_reqid: int | None = None
        self.last_selected_msgid: int | None = None

        self.trace_running = False
        self.trace_current: dict[str, Any] | None = None
        self.recorded_traces: list[TraceRecording] = []

        self.extension_registry: dict[str, dict[str, Any]] = {}

    def alloc_page_id(self) -> int:
        page_id = self.next_page_id
        self.next_page_id += 1
        return page_id

    def alloc_reqid(self) -> int:
        reqid = self.next_reqid
        self.next_reqid += 1
        return reqid

    def alloc_msgid(self) -> int:
        msgid = self.next_msgid
        self.next_msgid += 1
        return msgid

    def alloc_uid(self) -> str:
        uid = f"n{self.next_uid}"
        self.next_uid += 1
        return uid


STATE = RuntimeState()
