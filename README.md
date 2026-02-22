# python-drissionpage-mcp

基于 **Python + DrissionPage + MCP Python SDK** 的独立 MCP 子项目（stdio），用于对齐当前仓库 `chrome-devtools-mcp` 的核心工具语义。

## 当前范围

已实现工具：

- console
  - `list_console_messages`
  - `get_console_message`
- emulation
  - `emulate`
- extensions（受开关控制）
  - `install_extension`
  - `uninstall_extension`
  - `list_extensions`
  - `reload_extension`
- input
  - `click`
  - `click_at`
  - `hover`
  - `fill`
  - `drag`
  - `fill_form`
  - `upload_file`
  - `press_key`
- network
  - `list_network_requests`
  - `get_network_request`
- pages
  - `list_pages`
  - `new_page`
  - `select_page`
  - `close_page`
  - `navigate_page`
  - `resize_page`
  - `handle_dialog`
  - `get_tab_id`
- performance（受开关控制）
  - `performance_start_trace`
  - `performance_stop_trace`
  - `performance_analyze_insight`
- screenshot
  - `take_screenshot`
- script
  - `evaluate_script`
- snapshot
  - `take_snapshot`
  - `wait_for`
- utility
  - `shutdown`（便于测试时关闭浏览器与清理状态）

优先验证链路：

`list_pages -> navigate_page -> emulate -> list_network_requests -> list_console_messages`

## 目录结构

```text
python-drissionpage-mcp/
  requirements.txt
  config.py
  state.py
  drission_runtime.py
  server.py
  tools/
    pages.py
    emulation.py
    network.py
    console.py
    snapshot.py
    script.py
    screenshot.py
    input.py
    performance.py
    extensions.py
  tests/
    test_mvp_flow.py
    test_emulation_semantics.py
    test_pages_extra.py
    test_snapshot_and_script.py
    test_input_tools.py
    test_network_console_detail.py
    test_performance_tools.py
    test_extensions_tools.py
    test_e2e_stdio.py
```

## 安装与运行

在 `python-drissionpage-mcp` 目录下：

```bash
pip install -r requirements.txt
python server.py
```

服务默认使用 **stdio transport**。

## 配置方式

按项目偏好，参数直接写在 `config.py` 中，不依赖环境变量或命令行参数。

例如：

- 是否 `HEADLESS`
- 是否 `AUTO_PORT`
- `BROWSER_PATH`
- `USER_DATA_PATH`
- `CHROME_ARGS`
- 默认超时和内容截断阈值
- 高风险工具开关：
  - `ENABLE_PERFORMANCE_TOOLS`
  - `ENABLE_EXTENSION_TOOLS`

## 测试

```bash
pytest tests -q
```

当前测试覆盖：

1. 主链路调用。
2. emulate 空参数/重置语义与失败路径。
3. pages 扩展工具（`resize_page` / `get_tab_id` / `handle_dialog`）。
4. snapshot/script 工具链。
5. input 工具的基本路径和无效 uid 失败路径。
6. network/console detail 工具路径。
7. performance/extensions 在开关关闭时返回 `UNSUPPORTED_OPERATION`。
8. stdio 风格全链 smoke。

## 能力边界与说明

- `emulate`：
  - 支持区分“未传参数（保持不变）”和“显式 `null`（重置）”的语义。
  - 工具参数 schema 使用可序列化哨兵默认值，避免 FastMCP/Pydantic 的 non-serializable-default 警告。
  - `networkConditions` / `cpuThrottlingRate` 在不同运行时下可能退化为兼容字段；返回值会包含 `notes`。
- snapshot/uid：
  - `take_snapshot` 生成当前快照 uid 映射。
  - 导航后旧 uid 会失效，需要重新 snapshot。
- `get_network_request`：
  - 支持 inline body 和 `requestFilePath` / `responseFilePath` 落盘。
  - 文本 body 超阈值会截断，并带截断标记。
- performance/extensions：
  - 默认关闭；关闭时返回 `UNSUPPORTED_OPERATION`，避免影响主链。
- 运行环境兼容：
  - 浏览器启动会先按常规配置尝试；若失败，会自动回退到无头模式再尝试一次，提升 CI/受限环境稳定性。
