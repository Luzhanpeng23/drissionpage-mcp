from __future__ import annotations

import base64
import gzip
import hashlib
import json
from pathlib import Path
from threading import Event
from time import perf_counter, sleep, time
from typing import Any

from DrissionPage import Chromium, ChromiumOptions
from DrissionPage._elements.chromium_element import make_chromium_eles
from DrissionPage._functions.keys import Keys

from config import (
    AUTO_PORT,
    BROWSER_PATH,
    CHROME_ARGS,
    DEFAULT_TIMEOUT_MS,
    ENABLE_EXTENSION_TOOLS,
    ENABLE_PERFORMANCE_TOOLS,
    HEADLESS,
    LOAD_MODE,
    MAX_SNAPSHOT_NODES,
    MAX_SNAPSHOT_TEXT_CHARS,
    MAX_TEXT_BODY_CHARS,
    USER_DATA_PATH,
)
from state import (
    ConsoleMessageRecord,
    NetworkRequestRecord,
    PageTracker,
    SnapshotEntry,
    STATE,
    TraceRecording,
)


# 使用可序列化哨兵，避免 FastMCP 生成工具 schema 时出现 non-serializable-default 警告。
UNSET = ("__UNSET__",)


class RuntimeErrorWithCode(RuntimeError):
    def __init__(self, message: str, code: str = "RUNTIME_ERROR") -> None:
        super().__init__(message)
        self.code = code


def _build_chromium_options() -> ChromiumOptions:
    opts = ChromiumOptions(read_file=False)
    if AUTO_PORT:
        opts.auto_port(True)
    if BROWSER_PATH:
        opts.set_browser_path(BROWSER_PATH)
    if USER_DATA_PATH:
        opts.set_user_data_path(USER_DATA_PATH)
    if HEADLESS:
        opts.headless(True)
    if LOAD_MODE:
        opts.set_load_mode(LOAD_MODE)
    for arg in CHROME_ARGS:
        if arg.startswith("--") and "=" in arg:
            k, v = arg.split("=", 1)
            opts.set_argument(k, v)
        else:
            opts.set_argument(arg)
    return opts


def _ensure_browser() -> Any:
    if STATE.browser is None:
        try:
            STATE.browser = Chromium(_build_chromium_options())
        except Exception:
            # 某些环境下有界面模式可能无法稳定拉起浏览器，失败后回退为无头模式再尝试一次。
            fallback = _build_chromium_options()
            fallback.headless(True)
            fallback.set_argument("--headless=new")
            STATE.browser = Chromium(fallback)
    return STATE.browser


def _add_or_bind_tab(tab: Any) -> int:
    tab_id = tab.tab_id
    if tab_id in STATE.tab_id_to_page_id:
        return STATE.tab_id_to_page_id[tab_id]

    page_id = STATE.alloc_page_id()
    STATE.page_id_to_tab_id[page_id] = tab_id
    STATE.tab_id_to_page_id[tab_id] = page_id
    STATE.trackers[page_id] = PageTracker(tab_id=tab_id)
    return page_id


def _tab_by_page_id(page_id: int) -> Any:
    tab_id = STATE.page_id_to_tab_id.get(page_id)
    if not tab_id:
        raise RuntimeErrorWithCode(f"Page not found: {page_id}", code="PAGE_NOT_FOUND")

    browser = _ensure_browser()
    try:
        return browser.get_tab(tab_id)
    except Exception as exc:
        raise RuntimeErrorWithCode(f"Page is no longer available: {page_id}", code="PAGE_NOT_FOUND") from exc


def _ensure_selected_page_id() -> int:
    if STATE.selected_page_id is None:
        pages = list_pages()
        if not pages:
            created = new_page("about:blank")
            return created["id"]
        STATE.selected_page_id = pages[0]["id"]
    return STATE.selected_page_id


def _normalize_resource_type(resource_type: Any) -> str:
    if not resource_type:
        return "other"
    value = str(resource_type).strip()
    if not value:
        return "other"
    return value[:1].lower() + value[1:]


def _to_json_text(value: Any) -> tuple[str | None, bool, bytes | None]:
    if value is None:
        return None, False, None

    if isinstance(value, bytes):
        raw = value
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return "<binary data>", False, raw
        truncated = False
        if len(text) > MAX_TEXT_BODY_CHARS:
            text = text[:MAX_TEXT_BODY_CHARS] + "... <truncated>"
            truncated = True
        return text, truncated, raw

    if isinstance(value, (dict, list, tuple)):
        try:
            text = json.dumps(value, ensure_ascii=False)
        except Exception:
            text = str(value)
    else:
        text = str(value)

    truncated = False
    if len(text) > MAX_TEXT_BODY_CHARS:
        text = text[:MAX_TEXT_BODY_CHARS] + "... <truncated>"
        truncated = True

    return text, truncated, text.encode("utf-8", errors="ignore")


def _write_bytes(path: str, data: bytes) -> str:
    p = Path(path)
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return str(p)


def _sync_dialog_state(page_id: int) -> None:
    tracker = STATE.trackers[page_id]
    tab = _tab_by_page_id(page_id)
    try:
        opened = bool(tab.states.has_alert)
    except Exception:
        opened = False

    if not opened:
        tracker.dialog.open = False
        tracker.dialog.type = None
        tracker.dialog.message = None
        tracker.dialog.defaultPrompt = None
        return

    tracker.dialog.open = True
    try:
        tracker.dialog.type = getattr(tab._alert, "type", None)
        tracker.dialog.message = getattr(tab._alert, "text", None)
        tracker.dialog.defaultPrompt = getattr(tab._alert, "defaultPrompt", None)
    except Exception:
        tracker.dialog.type = None
        tracker.dialog.message = None
        tracker.dialog.defaultPrompt = None


def _drain_network(tab: Any, tracker: PageTracker) -> None:
    if not tracker.network_listener_started:
        tab.listen.start()
        tracker.network_listener_started = True

    while True:
        packet = tab.listen.wait(timeout=0.01)
        if not packet:
            break

        reqid = STATE.alloc_reqid()

        status = None
        response_headers: dict[str, Any] = {}
        response_body_text: str | None = None
        response_body_truncated = False
        response_body_raw: bytes | None = None
        response_binary = False

        if getattr(packet, "response", None):
            status = getattr(packet.response, "status", None)
            try:
                response_headers = dict(packet.response.headers or {})
            except Exception:
                response_headers = {}
            body_text, body_truncated, body_raw = _to_json_text(packet.response.body)
            response_body_text = body_text
            response_body_truncated = body_truncated
            response_body_raw = body_raw
            response_binary = body_text == "<binary data>"

        request_headers: dict[str, Any] = {}
        request_body_text: str | None = None
        request_body_truncated = False
        request_body_raw: bytes | None = None
        try:
            request_headers = dict(packet.request.headers or {})
        except Exception:
            request_headers = {}
        req_body_text, req_body_truncated, req_body_raw = _to_json_text(packet.request.postData)
        request_body_text = req_body_text
        request_body_truncated = req_body_truncated
        request_body_raw = req_body_raw

        failure = None
        try:
            if getattr(packet, "is_failed", False):
                failure = getattr(packet.fail_info, "errorText", None) or "request_failed"
        except Exception:
            failure = "request_failed" if getattr(packet, "is_failed", False) else None

        record = NetworkRequestRecord(
            reqid=reqid,
            method=getattr(packet, "method", "") or "",
            url=getattr(packet, "url", "") or "",
            resourceType=_normalize_resource_type(getattr(packet, "resourceType", "other")),
            status=status,
            failed=bool(getattr(packet, "is_failed", False)),
            requestHeaders=request_headers,
            responseHeaders=response_headers,
            requestBody=request_body_text,
            requestBodyIsTruncated=request_body_truncated,
            responseBody=response_body_text,
            responseBodyIsTruncated=response_body_truncated,
            responseBodyIsBinary=response_binary,
            failure=failure,
        )
        # 非公开字段：用于 filePath 保存
        setattr(record, "_request_body_raw", request_body_raw)
        setattr(record, "_response_body_raw", response_body_raw)

        tracker.current_network.append(record)
        tracker.network_by_reqid[reqid] = record
        STATE.last_selected_reqid = reqid


def _drain_console(tab: Any, tracker: PageTracker) -> None:
    if not tracker.console_listener_started:
        tab.console.start()
        tracker.console_listener_started = True

    for msg in tab.console.messages:
        msgid = STATE.alloc_msgid()
        record = ConsoleMessageRecord(
            msgid=msgid,
            type=getattr(msg, "level", "log") or "log",
            text=getattr(msg, "text", "") or "",
            source=getattr(msg, "source", None),
            url=getattr(msg, "url", None),
            lineNumber=getattr(msg, "line", None),
            columnNumber=getattr(msg, "column", None),
        )
        tracker.current_console.append(record)
        tracker.console_by_msgid[msgid] = record
        STATE.last_selected_msgid = msgid


def _ensure_listeners_started(page_id: int) -> None:
    tab = _tab_by_page_id(page_id)
    tracker = STATE.trackers[page_id]

    if not tracker.network_listener_started:
        tab.listen.start()
        tracker.network_listener_started = True

    if not tracker.console_listener_started:
        tab.console.start()
        tracker.console_listener_started = True


def _collect_tab_state(page_id: int) -> None:
    tab = _tab_by_page_id(page_id)
    tracker = STATE.trackers[page_id]
    _drain_network(tab, tracker)
    _drain_console(tab, tracker)
    _sync_dialog_state(page_id)
    tracker.trim()


def _page_info(page_id: int) -> dict[str, Any]:
    tab = _tab_by_page_id(page_id)
    return {"id": page_id, "url": tab.url, "title": tab.title}


def _find_network_record(reqid: int) -> NetworkRequestRecord | None:
    for tracker in STATE.trackers.values():
        hit = tracker.network_by_reqid.get(reqid)
        if hit is not None:
            return hit
    return None


def _find_console_record(msgid: int) -> ConsoleMessageRecord | None:
    for tracker in STATE.trackers.values():
        hit = tracker.console_by_msgid.get(msgid)
        if hit is not None:
            return hit
    return None


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return "<binary data>"
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "tag") and hasattr(value, "rect"):
        try:
            return {
                "_type": "element",
                "tag": getattr(value, "tag", None),
                "text": getattr(value, "text", None),
            }
        except Exception:
            return {"_type": "element"}
    return str(value)


def _wait_for_text(tab: Any, text: str, timeout_ms: int | None) -> bool:
    timeout = (timeout_ms if timeout_ms is not None else DEFAULT_TIMEOUT_MS) / 1000
    end_time = perf_counter() + timeout
    while perf_counter() < end_time:
        try:
            found = tab.run_js(
                "function(t){return !!document.body && document.body.innerText.includes(t);}",
                text,
            )
            if found:
                return True
        except Exception:
            pass
        sleep(0.05)
    return False


def _require_supported(enabled: bool, feature_name: str) -> None:
    if not enabled:
        raise RuntimeErrorWithCode(
            f"UNSUPPORTED_OPERATION: {feature_name} is disabled in config.py",
            code="UNSUPPORTED_OPERATION",
        )


def list_pages() -> list[dict[str, Any]]:
    with STATE.lock:
        browser = _ensure_browser()
        for tab in browser.get_tabs():
            _add_or_bind_tab(tab)

        pages = []
        for page_id in sorted(STATE.page_id_to_tab_id.keys()):
            try:
                pages.append(_page_info(page_id))
            except RuntimeErrorWithCode:
                continue

        if STATE.selected_page_id is None and pages:
            STATE.selected_page_id = pages[0]["id"]

        return pages


def new_page(url: str, background: bool = False) -> dict[str, Any]:
    with STATE.lock:
        browser = _ensure_browser()
        previous_selected = STATE.selected_page_id
        tab = browser.new_tab(url=url)
        page_id = _add_or_bind_tab(tab)

        if not background:
            STATE.selected_page_id = page_id
        elif previous_selected is not None:
            STATE.selected_page_id = previous_selected

        _collect_tab_state(page_id)
        return _page_info(page_id)


def select_page(page_id: int, bring_to_front: bool = False) -> dict[str, Any]:
    with STATE.lock:
        tab = _tab_by_page_id(page_id)
        STATE.selected_page_id = page_id
        if bring_to_front:
            tab.set.activate()
        _collect_tab_state(page_id)
        return _page_info(page_id)


def close_page(page_id: int) -> dict[str, Any]:
    with STATE.lock:
        if len(STATE.page_id_to_tab_id) <= 1:
            raise RuntimeErrorWithCode("Cannot close the last open page", code="INVALID_ARGUMENT")

        tab = _tab_by_page_id(page_id)
        tab.close()

        tab_id = STATE.page_id_to_tab_id.pop(page_id)
        STATE.tab_id_to_page_id.pop(tab_id, None)
        STATE.trackers.pop(page_id, None)

        if STATE.selected_page_id == page_id:
            STATE.selected_page_id = None
            remaining = sorted(STATE.page_id_to_tab_id.keys())
            if remaining:
                STATE.selected_page_id = remaining[0]

        return {"closedPageId": page_id, "selectedPageId": STATE.selected_page_id}


def navigate_page(
    *,
    page_id: int | None = None,
    type: str = "url",
    url: str | None = None,
    ignore_cache: bool = False,
    handle_before_unload: str = "accept",
    init_script: str | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    del timeout
    del handle_before_unload

    with STATE.lock:
        if page_id is None:
            page_id = _ensure_selected_page_id()

        tab = _tab_by_page_id(page_id)
        tracker = STATE.trackers[page_id]
        _ensure_listeners_started(page_id)
        tracker.roll_navigation_window()

        nav_type = type or "url"
        if nav_type == "url":
            if not url:
                raise RuntimeErrorWithCode("url is required when type=url", code="INVALID_ARGUMENT")
            if init_script:
                tab.add_init_js(init_script)
            tab.get(url)
        elif nav_type == "back":
            tab.back()
        elif nav_type == "forward":
            tab.forward()
        elif nav_type == "reload":
            tab.refresh(ignore_cache=ignore_cache)
        else:
            raise RuntimeErrorWithCode(f"Unsupported navigation type: {nav_type}", code="INVALID_ARGUMENT")

        _collect_tab_state(page_id)
        STATE.selected_page_id = page_id
        info = _page_info(page_id)
        return {"pageId": page_id, "url": info["url"], "title": info["title"], "type": nav_type}


def _apply_network_conditions(tab: Any, value: str | None, notes: list[str]) -> None:
    tab.run_cdp("Network.enable")
    presets: dict[str, dict[str, Any]] = {
        "No emulation": {
            "offline": False,
            "latency": 0,
            "downloadThroughput": -1,
            "uploadThroughput": -1,
            "connectionType": "none",
        },
        "Offline": {
            "offline": True,
            "latency": 0,
            "downloadThroughput": 0,
            "uploadThroughput": 0,
            "connectionType": "none",
        },
        "Slow 3G": {
            "offline": False,
            "latency": 400,
            "downloadThroughput": 64_000,
            "uploadThroughput": 64_000,
            "connectionType": "cellular3g",
        },
        "Fast 3G": {
            "offline": False,
            "latency": 150,
            "downloadThroughput": 200_000,
            "uploadThroughput": 96_000,
            "connectionType": "cellular3g",
        },
        "Slow 4G": {
            "offline": False,
            "latency": 150,
            "downloadThroughput": 200_000,
            "uploadThroughput": 120_000,
            "connectionType": "cellular4g",
        },
        "Fast 4G": {
            "offline": False,
            "latency": 20,
            "downloadThroughput": 525_000,
            "uploadThroughput": 390_000,
            "connectionType": "cellular4g",
        },
    }
    if value is None:
        value = "No emulation"
    if value not in presets:
        raise RuntimeErrorWithCode(f"Unsupported networkConditions: {value}", code="UNSUPPORTED_EMULATION")

    try:
        tab.run_cdp("Network.emulateNetworkConditions", **presets[value])
    except Exception:
        notes.append("networkConditions accepted as compatibility field; CDP apply failed on this runtime.")


def emulate(
    *,
    page_id: int | None = None,
    networkConditions: str | None | object = UNSET,
    cpuThrottlingRate: float | None | object = UNSET,
    geolocation: dict[str, float] | None | object = UNSET,
    userAgent: str | None | object = UNSET,
    colorScheme: str | None | object = UNSET,
    viewport: dict[str, Any] | None | object = UNSET,
) -> dict[str, Any]:
    with STATE.lock:
        if page_id is None:
            page_id = _ensure_selected_page_id()

        tab = _tab_by_page_id(page_id)
        tracker = STATE.trackers[page_id]
        notes: list[str] = []

        if tracker.emulation_state.get("_initialUserAgent") is None:
            try:
                tracker.emulation_state["_initialUserAgent"] = tab.user_agent
            except Exception:
                tracker.emulation_state["_initialUserAgent"] = None

        if networkConditions is not UNSET:
            _apply_network_conditions(tab, None if networkConditions is None else str(networkConditions), notes)
            tracker.emulation_state["networkConditions"] = networkConditions if networkConditions is not None else "No emulation"

        if cpuThrottlingRate is not UNSET:
            if cpuThrottlingRate is None:
                cpuThrottlingRate = 1
            if float(cpuThrottlingRate) < 1:
                raise RuntimeErrorWithCode("cpuThrottlingRate must be >= 1", code="INVALID_ARGUMENT")
            try:
                tab.run_cdp("Emulation.setCPUThrottlingRate", rate=float(cpuThrottlingRate))
            except Exception:
                notes.append("cpuThrottlingRate accepted as compatibility field; CDP apply failed on this runtime.")
            tracker.emulation_state["cpuThrottlingRate"] = float(cpuThrottlingRate)

        if geolocation is not UNSET:
            if geolocation is None:
                try:
                    tab.run_cdp("Emulation.clearGeolocationOverride")
                except Exception:
                    notes.append("geolocation reset requested but clearGeolocationOverride is unavailable.")
                tracker.emulation_state["geolocation"] = None
            else:
                lat = geolocation.get("latitude")
                lon = geolocation.get("longitude")
                if lat is None or lon is None:
                    raise RuntimeErrorWithCode("geolocation requires latitude and longitude", code="INVALID_ARGUMENT")
                if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
                    raise RuntimeErrorWithCode("geolocation is out of range", code="INVALID_ARGUMENT")
                tab.run_cdp("Emulation.setGeolocationOverride", latitude=lat, longitude=lon)
                tracker.emulation_state["geolocation"] = {"latitude": lat, "longitude": lon}

        if userAgent is not UNSET:
            if userAgent is None:
                restored = tracker.emulation_state.get("_initialUserAgent") or ""
                tab.run_cdp("Network.setUserAgentOverride", userAgent=restored)
                tracker.emulation_state["userAgent"] = None
            else:
                tab.run_cdp("Network.setUserAgentOverride", userAgent=str(userAgent))
                tracker.emulation_state["userAgent"] = str(userAgent)

        if colorScheme is not UNSET:
            if colorScheme in (None, "auto"):
                tab.run_cdp("Emulation.setEmulatedMedia", media="", features=[])
                tracker.emulation_state["colorScheme"] = None
            elif colorScheme in ("dark", "light"):
                tab.run_cdp(
                    "Emulation.setEmulatedMedia",
                    media="",
                    features=[{"name": "prefers-color-scheme", "value": str(colorScheme)}],
                )
                tracker.emulation_state["colorScheme"] = str(colorScheme)
            else:
                raise RuntimeErrorWithCode("colorScheme must be dark/light/auto", code="INVALID_ARGUMENT")

        if viewport is not UNSET:
            if viewport is None:
                try:
                    tab.run_cdp("Emulation.clearDeviceMetricsOverride")
                except Exception:
                    notes.append("viewport reset requested but clearDeviceMetricsOverride is unavailable.")
                tracker.emulation_state["viewport"] = None
            else:
                width = viewport.get("width")
                height = viewport.get("height")
                if not isinstance(width, int) or not isinstance(height, int):
                    raise RuntimeErrorWithCode("viewport width/height must be integers", code="INVALID_ARGUMENT")
                if width < 0 or height < 0:
                    raise RuntimeErrorWithCode("viewport width/height must be >= 0", code="INVALID_ARGUMENT")

                dsf = viewport.get("deviceScaleFactor", 1)
                is_mobile = bool(viewport.get("isMobile", False))
                has_touch = bool(viewport.get("hasTouch", False))
                is_landscape = bool(viewport.get("isLandscape", False))
                orientation = {
                    "type": "landscapePrimary" if is_landscape else "portraitPrimary",
                    "angle": 90 if is_landscape else 0,
                }
                tab.run_cdp(
                    "Emulation.setDeviceMetricsOverride",
                    width=width,
                    height=height,
                    deviceScaleFactor=dsf,
                    mobile=is_mobile,
                    screenOrientation=orientation,
                )
                if has_touch:
                    try:
                        tab.run_cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=1)
                    except Exception:
                        notes.append("viewport.hasTouch requested but touch emulation apply failed.")
                tracker.emulation_state["viewport"] = {
                    "width": width,
                    "height": height,
                    "deviceScaleFactor": dsf,
                    "isMobile": is_mobile,
                    "hasTouch": has_touch,
                    "isLandscape": is_landscape,
                }

        _collect_tab_state(page_id)
        return {
            "pageId": page_id,
            "applied": {
                "networkConditions": tracker.emulation_state["networkConditions"],
                "cpuThrottlingRate": tracker.emulation_state["cpuThrottlingRate"],
                "geolocation": tracker.emulation_state["geolocation"],
                "userAgent": tracker.emulation_state["userAgent"],
                "colorScheme": tracker.emulation_state["colorScheme"],
                "viewport": tracker.emulation_state["viewport"],
            },
            "notes": notes,
        }


def list_network_requests(
    *,
    pageSize: int | None = None,
    pageIdx: int | None = None,
    resourceTypes: list[str] | None = None,
    includePreservedRequests: bool = False,
) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tracker = STATE.trackers[page_id]
        _collect_tab_state(page_id)

        items: list[NetworkRequestRecord] = list(tracker.current_network)
        if includePreservedRequests:
            for bucket in tracker.preserved_network:
                items.extend(bucket)

        if resourceTypes:
            allowed = set(resourceTypes)
            items = [x for x in items if x.resourceType in allowed]

        idx = max(pageIdx or 0, 0)
        if pageSize is None:
            sliced = items
            size = len(items)
        else:
            size = max(pageSize, 1)
            start = idx * size
            end = start + size
            sliced = items[start:end]

        if sliced:
            STATE.last_selected_reqid = sliced[-1].reqid

        return {
            "pageId": page_id,
            "total": len(items),
            "pageIdx": idx,
            "pageSize": size,
            "requests": [r.to_dict() for r in sliced],
        }


def get_network_request(
    *,
    reqid: int | None = None,
    requestFilePath: str | None = None,
    responseFilePath: str | None = None,
) -> dict[str, Any]:
    with STATE.lock:
        if reqid is None:
            reqid = STATE.last_selected_reqid
            if reqid is None:
                return {"message": "Nothing is currently selected in the DevTools Network panel."}

        record = _find_network_record(reqid)
        if record is None:
            raise RuntimeErrorWithCode(f"Network request not found: {reqid}", code="INVALID_ARGUMENT")

        detail = record.to_detail_dict()

        if requestFilePath:
            raw = getattr(record, "_request_body_raw", None)
            if raw is None and record.requestBody is not None:
                raw = record.requestBody.encode("utf-8", errors="ignore")
            if raw is not None:
                saved = _write_bytes(requestFilePath, raw)
                detail["requestBodyFilePath"] = saved
                detail["requestBody"] = None

        if responseFilePath:
            raw = getattr(record, "_response_body_raw", None)
            if raw is None and record.responseBody is not None and record.responseBody != "<binary data>":
                raw = record.responseBody.encode("utf-8", errors="ignore")
            if raw is not None:
                saved = _write_bytes(responseFilePath, raw)
                detail["responseBodyFilePath"] = saved
                detail["responseBody"] = None

        STATE.last_selected_reqid = reqid
        return detail


def list_console_messages(
    *,
    pageSize: int | None = None,
    pageIdx: int | None = None,
    types: list[str] | None = None,
    includePreservedMessages: bool = False,
) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tracker = STATE.trackers[page_id]
        _collect_tab_state(page_id)

        items: list[ConsoleMessageRecord] = list(tracker.current_console)
        if includePreservedMessages:
            for bucket in tracker.preserved_console:
                items.extend(bucket)

        if types:
            allowed = set(types)
            items = [x for x in items if x.type in allowed]

        idx = max(pageIdx or 0, 0)
        if pageSize is None:
            sliced = items
            size = len(items)
        else:
            size = max(pageSize, 1)
            start = idx * size
            end = start + size
            sliced = items[start:end]

        if sliced:
            STATE.last_selected_msgid = sliced[-1].msgid

        return {
            "pageId": page_id,
            "total": len(items),
            "pageIdx": idx,
            "pageSize": size,
            "messages": [m.to_dict() for m in sliced],
        }


def get_console_message(*, msgid: int) -> dict[str, Any]:
    with STATE.lock:
        record = _find_console_record(msgid)
        if record is None:
            raise RuntimeErrorWithCode(f"Console message not found: {msgid}", code="INVALID_ARGUMENT")
        STATE.last_selected_msgid = msgid
        return record.to_dict()


def resize_page(*, width: int, height: int) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        if width < 0 or height < 0:
            raise RuntimeErrorWithCode("width and height must be >= 0", code="INVALID_ARGUMENT")

        tab = _tab_by_page_id(page_id)
        tab.set.window.size(width=int(width), height=int(height))
        _collect_tab_state(page_id)
        return {"page": _page_info(page_id), "width": int(width), "height": int(height)}


def handle_dialog(*, action: str, promptText: str | None = None) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        _sync_dialog_state(page_id)
        tracker = STATE.trackers[page_id]

        if not tracker.dialog.open:
            raise RuntimeErrorWithCode("No open dialog found", code="INVALID_ARGUMENT")

        if action not in ("accept", "dismiss"):
            raise RuntimeErrorWithCode("action must be accept or dismiss", code="INVALID_ARGUMENT")

        accepted = action == "accept"
        text = tab.handle_alert(accept=accepted, send=promptText, timeout=0.2)
        _sync_dialog_state(page_id)
        return {"handled": True, "action": action, "message": text}


def get_tab_id(*, page_id: int) -> dict[str, Any]:
    with STATE.lock:
        tab = _tab_by_page_id(page_id)
        return {"pageId": page_id, "tabId": tab.tab_id}


def _build_snapshot_text(page_id: int, verbose: bool = False) -> str:
    tab = _tab_by_page_id(page_id)
    tracker = STATE.trackers[page_id]

    previous_uids = dict(tracker.snapshot_stable_to_uid)
    tracker.clear_snapshot_index()

    try:
        payload = tab.run_cdp("Accessibility.getFullAXTree")
    except Exception as exc:
        raise RuntimeErrorWithCode(f"Failed to take accessibility snapshot: {exc}") from exc

    nodes = payload.get("nodes", []) if isinstance(payload, dict) else []
    if not nodes:
        return "(empty snapshot)"

    node_map: dict[str, dict[str, Any]] = {}
    child_ids: set[str] = set()
    for node in nodes:
        node_id = str(node.get("nodeId"))
        node_map[node_id] = node
        for cid in node.get("childIds", []) or []:
            child_ids.add(str(cid))

    roots = [nid for nid in node_map.keys() if nid not in child_ids]
    if not roots:
        roots = list(node_map.keys()[:1])

    lines: list[str] = []
    emitted = 0

    def walk(nid: str, depth: int) -> None:
        nonlocal emitted
        if emitted >= MAX_SNAPSHOT_NODES:
            return

        node = node_map.get(nid)
        if not node:
            return

        role = ((node.get("role") or {}).get("value") if isinstance(node.get("role"), dict) else None) or "unknown"
        name = ((node.get("name") or {}).get("value") if isinstance(node.get("name"), dict) else None)
        value = ((node.get("value") or {}).get("value") if isinstance(node.get("value"), dict) else None)
        ignored = bool(node.get("ignored", False))

        if (not verbose) and ignored and not name:
            return

        backend_id = node.get("backendDOMNodeId")
        uid = None
        if backend_id is not None:
            stable_key = f"{backend_id}|{role}|{name or ''}"
            uid = previous_uids.get(stable_key) or STATE.alloc_uid()
            tracker.put_snapshot_entry(
                stable_key,
                SnapshotEntry(
                    uid=uid,
                    backend_node_id=int(backend_id),
                    role=role,
                    name=None if name is None else str(name),
                    text=None if value is None else str(value),
                    frame_id=None,
                ),
            )

        indent = "  " * depth
        uid_text = f"[{uid}] " if uid else ""
        label = f"{indent}- {uid_text}role={role}"
        if name is not None and str(name) != "":
            label += f" name={name!r}"
        if value is not None and str(value) != "":
            label += f" value={value!r}"
        lines.append(label)
        emitted += 1

        for cid in node.get("childIds", []) or []:
            walk(str(cid), depth + 1)

    for root in roots:
        walk(root, 0)
        if emitted >= MAX_SNAPSHOT_NODES:
            break

    text = "\n".join(lines)
    if len(text) > MAX_SNAPSHOT_TEXT_CHARS:
        text = text[:MAX_SNAPSHOT_TEXT_CHARS] + "\n... <truncated snapshot>"
    return text


def take_snapshot(*, verbose: bool = False, filePath: str | None = None) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        _collect_tab_state(page_id)
        snapshot_text = _build_snapshot_text(page_id, verbose=verbose)

        result: dict[str, Any] = {"pageId": page_id, "snapshot": snapshot_text}
        if filePath:
            saved = _write_bytes(filePath, snapshot_text.encode("utf-8"))
            result["filePath"] = saved
        return result


def wait_for(*, text: str, timeout: int | None = None) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)

    ok = _wait_for_text(tab, text, timeout)
    if not ok:
        raise RuntimeErrorWithCode(f'Timeout waiting for text: "{text}"', code="TIMEOUT")

    with STATE.lock:
        _collect_tab_state(page_id)
        return {"ok": True, "text": text}


def _resolve_uid_element(page_id: int, uid: str) -> Any:
    tracker = STATE.trackers[page_id]
    entry = tracker.snapshot_uid_map.get(uid)
    if entry is None:
        raise RuntimeErrorWithCode(
            f"Unknown uid: {uid}. Please call take_snapshot again and use the latest uid.",
            code="INVALID_ARGUMENT",
        )

    tab = _tab_by_page_id(page_id)
    try:
        resolved = tab.run_cdp("DOM.resolveNode", backendNodeId=entry.backend_node_id)
        obj_id = resolved.get("object", {}).get("objectId")
        if not obj_id:
            raise RuntimeError("objectId missing")
        ele = make_chromium_eles(tab, _ids=obj_id, is_obj_id=True)
        if not ele:
            raise RuntimeError("element lost")
        return ele
    except Exception as exc:
        raise RuntimeErrorWithCode(
            f"uid {uid} is stale on current page. Please take_snapshot again.",
            code="INVALID_ARGUMENT",
        ) from exc


def evaluate_script(*, function: str, args: list[dict[str, str]] | None = None) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        ele_args = []
        for item in args or []:
            uid = item.get("uid")
            if not uid:
                raise RuntimeErrorWithCode("args[].uid is required", code="INVALID_ARGUMENT")
            ele_args.append(_resolve_uid_element(page_id, uid))

    # 统一按“函数声明 + 参数调用”执行，兼容 arrow/function/async function 形态。
    runner = f"function(...__args){{ const __fn = ({function}); return __fn(...__args); }}"

    try:
        result = tab.run_js(runner, *ele_args)
        return {"result": _json_safe(result)}
    except Exception as exc:
        raise RuntimeErrorWithCode(f"Failed to evaluate script: {exc}") from exc


def take_screenshot(
    *,
    format: str = "png",
    quality: int | None = None,
    uid: str | None = None,
    fullPage: bool = False,
    filePath: str | None = None,
) -> dict[str, Any]:
    del quality

    if uid and fullPage:
        raise RuntimeErrorWithCode('Providing both "uid" and "fullPage" is not allowed.', code="INVALID_ARGUMENT")
    if format not in ("png", "jpeg", "webp"):
        raise RuntimeErrorWithCode("format must be png/jpeg/webp", code="INVALID_ARGUMENT")

    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        if uid:
            ele = _resolve_uid_element(page_id, uid)
            data = ele.get_screenshot(as_bytes=format)
        else:
            data = tab.get_screenshot(as_bytes=format, full_page=fullPage)

    if filePath:
        saved = _write_bytes(filePath, data)
        return {"filePath": saved, "format": format}

    return {
        "format": format,
        "mimeType": f"image/{format}",
        "data": base64.b64encode(data).decode("ascii"),
    }


def _maybe_snapshot_dict(page_id: int, include_snapshot: bool) -> dict[str, Any]:
    if not include_snapshot:
        return {}
    return {"snapshot": _build_snapshot_text(page_id, verbose=False)}


def click(*, uid: str, dblClick: bool = False, includeSnapshot: bool = False) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        ele = _resolve_uid_element(page_id, uid)
        if dblClick:
            ele.click.multi(2)
        else:
            ele.click()
        _collect_tab_state(page_id)
        out = {"ok": True, "uid": uid, "dblClick": dblClick}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def click_at(*, x: float, y: float, dblClick: bool = False, includeSnapshot: bool = False) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        click_count = 2 if dblClick else 1
        tab.run_cdp("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left")
        tab.run_cdp("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=click_count)
        tab.run_cdp("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=click_count)
        _collect_tab_state(page_id)
        out = {"ok": True, "x": x, "y": y, "dblClick": dblClick}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def hover(*, uid: str, includeSnapshot: bool = False) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        ele = _resolve_uid_element(page_id, uid)
        ele.hover()
        _collect_tab_state(page_id)
        out = {"ok": True, "uid": uid}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def fill(*, uid: str, value: str, includeSnapshot: bool = False) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        ele = _resolve_uid_element(page_id, uid)
        ele.input(value, clear=True)
        _collect_tab_state(page_id)
        out = {"ok": True, "uid": uid}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def drag(*, from_uid: str, to_uid: str, includeSnapshot: bool = False) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        src = _resolve_uid_element(page_id, from_uid)
        dst = _resolve_uid_element(page_id, to_uid)
        src.drag_to(dst)
        _collect_tab_state(page_id)
        out = {"ok": True, "from_uid": from_uid, "to_uid": to_uid}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def fill_form(*, elements: list[dict[str, str]], includeSnapshot: bool = False) -> dict[str, Any]:
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        for item in elements:
            uid = item.get("uid")
            value = item.get("value", "")
            if not uid:
                raise RuntimeErrorWithCode("elements[].uid is required", code="INVALID_ARGUMENT")
            ele = _resolve_uid_element(page_id, uid)
            ele.input(value, clear=True)
        _collect_tab_state(page_id)
        out = {"ok": True, "count": len(elements)}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def upload_file(*, uid: str, filePath: str, includeSnapshot: bool = False) -> dict[str, Any]:
    path = str(Path(filePath).resolve())
    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        ele = _resolve_uid_element(page_id, uid)

        try:
            ele.input(path)
        except Exception:
            tab.set.upload_files([path])
            ele.click()
            ok = tab.wait.upload_paths_inputted()
            if not ok:
                raise RuntimeErrorWithCode(
                    "Failed to upload file. The element could not accept the file directly, and clicking it did not trigger a file chooser.",
                    code="RUNTIME_ERROR",
                )

        _collect_tab_state(page_id)
        out = {"ok": True, "uid": uid, "filePath": path}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def _parse_key_combo(key_input: str) -> tuple[str, list[str]]:
    if not key_input:
        raise RuntimeErrorWithCode("Key input is empty", code="INVALID_ARGUMENT")

    parts: list[str] = []
    buf = ""
    for ch in key_input:
        if ch == "+" and buf:
            parts.append(buf)
            buf = ""
        else:
            buf += ch
    if buf:
        parts.append(buf)

    if not parts:
        raise RuntimeErrorWithCode(f"Key {key_input} could not be parsed.", code="INVALID_ARGUMENT")
    if len(set(parts)) != len(parts):
        raise RuntimeErrorWithCode(f"Key {key_input} contains duplicate keys.", code="INVALID_ARGUMENT")

    return parts[-1], parts[:-1]


def _map_modifier(token: str) -> str:
    mapping = {
        "Control": Keys.CTRL,
        "ControlLeft": Keys.CTRL,
        "ControlRight": Keys.CTRL,
        "Shift": Keys.SHIFT,
        "ShiftLeft": Keys.SHIFT,
        "ShiftRight": Keys.SHIFT,
        "Alt": Keys.ALT,
        "AltLeft": Keys.ALT,
        "AltRight": Keys.ALT,
        "Meta": Keys.COMMAND,
        "MetaLeft": Keys.COMMAND,
        "MetaRight": Keys.COMMAND,
    }
    if token not in mapping:
        raise RuntimeErrorWithCode(f"{token} is invalid modifier.", code="INVALID_ARGUMENT")
    return mapping[token]


def _map_main_key(token: str) -> str:
    special = {
        "Enter": Keys.ENTER,
        "Tab": Keys.TAB,
        "Backspace": Keys.BACKSPACE,
        "Escape": Keys.ESCAPE,
        "Delete": Keys.DELETE,
        "Space": Keys.SPACE,
        "ArrowLeft": Keys.LEFT,
        "ArrowUp": Keys.UP,
        "ArrowRight": Keys.RIGHT,
        "ArrowDown": Keys.DOWN,
        "PageUp": Keys.PAGE_UP,
        "PageDown": Keys.PAGE_DOWN,
        "Home": Keys.HOME,
        "End": Keys.END,
        "Insert": Keys.INSERT,
    }
    if token in special:
        return special[token]
    if token.startswith("Key") and len(token) == 4 and token[3].isalpha():
        return token[3].lower()
    if token.startswith("Digit") and len(token) == 6 and token[5].isdigit():
        return token[5]
    if len(token) == 1:
        return token
    raise RuntimeErrorWithCode(f"{token} is invalid.", code="INVALID_ARGUMENT")


def press_key(*, key: str, includeSnapshot: bool = False) -> dict[str, Any]:
    main, modifiers = _parse_key_combo(key)
    mod_codes = [_map_modifier(m) for m in modifiers]
    main_code = _map_main_key(main)

    with STATE.lock:
        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        try:
            for mod in mod_codes:
                tab.actions.key_down(mod)

            if len(main_code) == 1 and main_code not in (Keys.ENTER, Keys.TAB, Keys.BACKSPACE, Keys.ESCAPE, Keys.DELETE):
                tab.actions.type(main_code)
            else:
                tab.actions.key_down(main_code)
                tab.actions.key_up(main_code)
        finally:
            for mod in reversed(mod_codes):
                try:
                    tab.actions.key_up(mod)
                except Exception:
                    pass

        _collect_tab_state(page_id)
        out = {"ok": True, "key": key}
        out.update(_maybe_snapshot_dict(page_id, includeSnapshot))
        return out


def _stop_trace_and_collect(tab: Any, timeout_sec: float = 10.0) -> bytes:
    done = Event()
    stream: dict[str, Any] = {}

    def _cb(**kwargs: Any) -> None:
        stream["handle"] = kwargs.get("stream")
        done.set()

    tab.driver.set_callback("Tracing.tracingComplete", _cb)
    try:
        tab.run_cdp("Tracing.end")
        if not done.wait(timeout=timeout_sec):
            raise RuntimeErrorWithCode("Tracing.end timeout", code="TIMEOUT")
        handle = stream.get("handle")
        if not handle:
            raise RuntimeErrorWithCode("Tracing stream handle missing", code="RUNTIME_ERROR")

        chunks: list[bytes] = []
        while True:
            resp = tab.run_cdp("IO.read", handle=handle)
            data = resp.get("data", "")
            if resp.get("base64Encoded"):
                chunks.append(base64.b64decode(data))
            else:
                chunks.append(str(data).encode("utf-8"))
            if resp.get("eof"):
                break
        tab.run_cdp("IO.close", handle=handle)
        return b"".join(chunks)
    finally:
        try:
            tab.driver.set_callback("Tracing.tracingComplete", None)
        except Exception:
            pass


def _build_trace_summary(raw: bytes) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    event_count = 0
    main_url = None
    try:
        payload = json.loads(raw.decode("utf-8", errors="ignore"))
        events = payload.get("traceEvents", []) if isinstance(payload, dict) else []
        event_count = len(events)
        for ev in events:
            args = ev.get("args", {}) if isinstance(ev, dict) else {}
            data = args.get("data", {}) if isinstance(args, dict) else {}
            if isinstance(data, dict) and data.get("url"):
                main_url = data.get("url")
                break
    except Exception:
        event_count = 0

    summary = {
        "traceEvents": event_count,
        "mainUrl": main_url,
        "coreWebVitals": {
            "LCP": None,
            "CLS": None,
            "INP": None,
        },
    }

    insights = {
        "default": {
            "title": "Default Insight Set",
            "insights": {
                "TraceEventsCount": {
                    "name": "TraceEventsCount",
                    "description": "Number of raw trace events captured.",
                    "value": event_count,
                }
            },
        }
    }
    return summary, insights


def performance_start_trace(*, reload: bool, autoStop: bool, filePath: str | None = None) -> dict[str, Any]:
    _require_supported(ENABLE_PERFORMANCE_TOOLS, "performance tools")

    with STATE.lock:
        if STATE.trace_running:
            raise RuntimeErrorWithCode(
                "A performance trace is already running. Use performance_stop_trace first.",
                code="INVALID_ARGUMENT",
            )

        page_id = _ensure_selected_page_id()
        tab = _tab_by_page_id(page_id)
        url_before = tab.url

        if reload:
            try:
                tab.get("about:blank")
            except Exception:
                pass

        categories = ",".join(
            [
                "-*",
                "devtools.timeline",
                "disabled-by-default-devtools.timeline",
                "disabled-by-default-v8.cpu_profiler",
                "blink.user_timing",
                "loading",
            ]
        )
        tab.run_cdp("Tracing.start", categories=categories, transferMode="ReturnAsStream")

        if reload:
            try:
                tab.get(url_before)
            except Exception:
                pass

        STATE.trace_running = True
        STATE.trace_current = {
            "page_id": page_id,
            "started_at": time(),
            "file_path": filePath,
        }

    if autoStop:
        sleep(5)
        return performance_stop_trace(filePath=filePath)

    return {"running": True, "message": "Performance trace started."}


def performance_stop_trace(*, filePath: str | None = None) -> dict[str, Any]:
    _require_supported(ENABLE_PERFORMANCE_TOOLS, "performance tools")

    with STATE.lock:
        if not STATE.trace_running or STATE.trace_current is None:
            return {"running": False, "message": "No active performance trace."}

        page_id = int(STATE.trace_current["page_id"])
        tab = _tab_by_page_id(page_id)

    raw = _stop_trace_and_collect(tab)

    with STATE.lock:
        try:
            output_path = filePath if filePath is not None else STATE.trace_current.get("file_path")
            saved_path = None
            if output_path:
                payload = raw
                if str(output_path).endswith(".gz"):
                    payload = gzip.compress(raw)
                saved_path = _write_bytes(str(output_path), payload)

            summary, insight_sets = _build_trace_summary(raw)
            trace_id = f"trace-{len(STATE.recorded_traces) + 1}"
            record = TraceRecording(
                traceId=trace_id,
                filePath=saved_path,
                generatedAt=time(),
                summary=summary,
                rawTracePath=saved_path,
                insightSets=insight_sets,
            )
            STATE.recorded_traces.append(record)

            return {
                "running": False,
                "traceId": trace_id,
                "filePath": saved_path,
                "summary": summary,
                "availableInsightSets": [
                    {"id": sid, "title": sdata.get("title", sid)} for sid, sdata in insight_sets.items()
                ],
            }
        finally:
            STATE.trace_running = False
            STATE.trace_current = None


def performance_analyze_insight(*, insightSetId: str, insightName: str) -> dict[str, Any]:
    _require_supported(ENABLE_PERFORMANCE_TOOLS, "performance tools")

    with STATE.lock:
        if not STATE.recorded_traces:
            return {"message": "No recorded traces found. Record a performance trace first."}

        last = STATE.recorded_traces[-1]
        insight_set = last.insightSets.get(insightSetId)
        if insight_set is None:
            raise RuntimeErrorWithCode(f"Unknown insightSetId: {insightSetId}", code="INVALID_ARGUMENT")

        insights = insight_set.get("insights", {})
        detail = insights.get(insightName)
        if detail is None:
            raise RuntimeErrorWithCode(
                f"Unknown insightName '{insightName}' in set '{insightSetId}'",
                code="INVALID_ARGUMENT",
            )

        return {
            "traceId": last.traceId,
            "insightSetId": insightSetId,
            "insight": detail,
        }


def install_extension(*, path: str) -> dict[str, Any]:
    _require_supported(ENABLE_EXTENSION_TOOLS, "extension tools")

    p = Path(path)
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    if not p.exists() or not p.is_dir():
        raise RuntimeErrorWithCode(f"Extension path not found: {p}", code="INVALID_ARGUMENT")

    ext_id = hashlib.sha1(str(p).encode("utf-8")).hexdigest()[:32]
    entry = {
        "id": ext_id,
        "name": p.name,
        "version": "0.0.0",
        "enabled": True,
        "path": str(p),
        "updatedAt": time(),
    }

    with STATE.lock:
        STATE.extension_registry[ext_id] = entry

    return {
        **entry,
        "note": "Registered in bridge extension registry. Browser-level install depends on platform/runtime support.",
    }


def uninstall_extension(*, id: str) -> dict[str, Any]:
    _require_supported(ENABLE_EXTENSION_TOOLS, "extension tools")

    with STATE.lock:
        if id not in STATE.extension_registry:
            raise RuntimeErrorWithCode(f"Extension with ID {id} not found.", code="INVALID_ARGUMENT")
        removed = STATE.extension_registry.pop(id)
    return {"removed": True, "id": id, "name": removed.get("name")}


def list_extensions() -> dict[str, Any]:
    _require_supported(ENABLE_EXTENSION_TOOLS, "extension tools")

    with STATE.lock:
        items = sorted(STATE.extension_registry.values(), key=lambda x: str(x.get("name", "")))
        return {"extensions": items}


def reload_extension(*, id: str) -> dict[str, Any]:
    _require_supported(ENABLE_EXTENSION_TOOLS, "extension tools")

    with STATE.lock:
        entry = STATE.extension_registry.get(id)
        if entry is None:
            raise RuntimeErrorWithCode(f"Extension with ID {id} not found.", code="INVALID_ARGUMENT")

        path = Path(entry["path"])
        if not path.exists() or not path.is_dir():
            raise RuntimeErrorWithCode(
                f"Extension path no longer exists: {entry['path']}",
                code="INVALID_ARGUMENT",
            )

        entry["updatedAt"] = time()
        STATE.extension_registry[id] = entry
        return {"reloaded": True, "id": id, "path": entry["path"]}


def reset_runtime() -> None:
    with STATE.lock:
        if STATE.browser is not None:
            try:
                STATE.browser.quit()
            except Exception:
                pass

        STATE.browser = None
        STATE.page_id_to_tab_id.clear()
        STATE.tab_id_to_page_id.clear()
        STATE.trackers.clear()
        STATE.selected_page_id = None
        STATE.next_page_id = 1
        STATE.next_reqid = 1
        STATE.next_msgid = 1
        STATE.next_uid = 1
        STATE.last_selected_reqid = None
        STATE.last_selected_msgid = None
        STATE.trace_running = False
        STATE.trace_current = None
        STATE.recorded_traces.clear()
        STATE.extension_registry.clear()
