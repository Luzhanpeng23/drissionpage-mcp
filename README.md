# python-drissionpage-mcp

语言 / Language：**简体中文** | [English](README.en.md)

基于 DrissionPage 的本地 MCP Server（`stdio`），提供接近 Chrome DevTools MCP 风格的浏览器自动化能力。

Server 内部名称：`drissionpage-mcp-local`

## 文档导航

- [工具清单（Tool reference）](#工具清单tool-reference)
- [配置说明（Configuration）](#配置说明configuration)
- [排查指南（Troubleshooting）](#排查指南troubleshooting)
- [测试](#测试)

## Key features

- 页面生命周期管理：创建、切换、关闭、导航、窗口调整
- 元素交互：点击、输入、拖拽、上传、组合键
- 快照与脚本：a11y 文本快照 + `evaluate_script`
- 可观测性：Network / Console 列表与详情
- 截图：页面/元素截图，支持内联 base64 与文件落盘
- Emulation：网络、CPU、UA、地理位置、viewport、色彩偏好
- 可选高级能力：Performance trace、Extensions（默认关闭）

## Disclaimers

- 本服务直接驱动本机浏览器，请仅在你授权的页面和环境中使用。
- 工具调用可能读取页面内容、控制台与网络请求信息，请注意数据边界。
- Performance/Extensions 属于高影响能力，默认在 `config.py` 关闭。

## Usage statistics

- 本项目不内置遥测上报逻辑。
- 默认只在本地进程内维护运行时状态（标签页映射、网络/控制台缓存、快照索引等）。

## Requirements

- Python 3.11+
- Chromium/Chrome 可用运行环境
- 依赖：
  - `DrissionPage>=4.1.1`
  - `mcp>=1.0.0`
  - `pytest>=8.0.0`

安装：

```bash
pip install -r requirements.txt
```

## Getting started

### 1) 本地直接启动（stdio）

```bash
python server.py
```

`server.py` 中通过 `FastMCP(...).run(transport="stdio")` 启动。

### 2) MCP 配置示例（.mcp.json）

将 `.mcp.json` 放在你的工作目录（通常为项目根目录）或客户端要求的位置。

#### 示例：系统 Python（通用写法）

```json
{
  "mcpServers": {
    "drissionpage-local": {
      "command": "python",
      "args": ["server.py"],
      "cwd": "<你的项目绝对路径>/python-drissionpage-mcp"
    }
  }
}
```

说明：

- `drissionpage-local` 是客户端侧别名，可自定义。
- 服务内部名是 `drissionpage-mcp-local`，无需在 `.mcp.json` 重复声明。
- `cwd` 请替换为你自己的项目绝对路径，不要直接照抄示例路径。
- 若客户端工作目录不是项目根目录，可将 `args` 改为 `"<你的项目绝对路径>/python-drissionpage-mcp/server.py"`。

### 3) 快速验证

```bash
pytest -q
```

## 工具清单（Tool reference）

### Pages

- `list_pages`
- `new_page`
- `select_page`
- `close_page`
- `navigate_page`
- `resize_page`
- `handle_dialog`
- `get_tab_id`

### Input

- `click`
- `click_at`
- `hover`
- `fill`
- `drag`
- `fill_form`
- `upload_file`
- `press_key`

### Snapshot / Script

- `take_snapshot`
- `wait_for`
- `evaluate_script`

### Network / Console

- `list_network_requests`
- `get_network_request`
- `list_console_messages`
- `get_console_message`

### Screenshot

- `take_screenshot`

### Emulation

- `emulate`

### Performance（默认禁用）

- `performance_start_trace`
- `performance_stop_trace`
- `performance_analyze_insight`

### Extensions（默认禁用）

- `install_extension`
- `uninstall_extension`
- `list_extensions`
- `reload_extension`

### Runtime

- `shutdown`

## 配置说明（Configuration）

配置集中在 [config.py](config.py)，不依赖环境变量或命令行参数。

| 配置项 | 默认值 | 说明 |
|---|---:|---|
| `HEADLESS` | `False` | 是否无头模式 |
| `AUTO_PORT` | `True` | 是否自动分配调试端口 |
| `BROWSER_PATH` | `None` | 浏览器可执行文件路径 |
| `USER_DATA_PATH` | `None` | 固定用户数据目录 |
| `CHROME_ARGS` | `[]` | 额外浏览器参数 |
| `LOAD_MODE` | `"normal"` | 页面加载策略：`normal/eager/none` |
| `DEFAULT_TIMEOUT_MS` | `10000` | 默认超时（毫秒） |
| `MAX_TEXT_BODY_CHARS` | `10000` | 文本响应体最大长度 |
| `MAX_SNAPSHOT_NODES` | `1200` | 快照节点上限 |
| `MAX_SNAPSHOT_TEXT_CHARS` | `80000` | 快照文本上限 |
| `ENABLE_PERFORMANCE_TOOLS` | `False` | 是否启用性能工具 |
| `ENABLE_EXTENSION_TOOLS` | `False` | 是否启用扩展工具 |
| `INCLUDE_DEBUG_META` | `False` | 是否返回简要调试元数据 |

## Concepts

- **UID 生命周期**：`take_snapshot` 生成的 `uid` 与当前页面状态绑定，页面变化后可能失效；失效时需重新快照。
- **Emulation 语义**：字段“省略”表示保持现状，显式 `null`（或 `auto` 对 colorScheme）表示重置。
- **可观测窗口**：network/console 维护当前导航与最近若干导航的缓存窗口，支持分页和详情查询。
- **文件落盘语义**：`take_screenshot` / `get_network_request` 支持写入文件路径并返回实际保存路径。

## 目录结构

```text
python-drissionpage-mcp/
├─ server.py
├─ drission_runtime.py
├─ state.py
├─ config.py
├─ requirements.txt
├─ tools/
│  ├─ pages.py
│  ├─ input.py
│  ├─ snapshot.py
│  ├─ script.py
│  ├─ network.py
│  ├─ console.py
│  ├─ screenshot.py
│  ├─ emulation.py
│  ├─ performance.py
│  └─ extensions.py
└─ tests/
```

## 测试

```bash
pytest -q
```

当前测试覆盖重点：

- 工具注册面一致性
- stdio e2e 工具链烟测
- emulation 参数语义
- network/console 详情路径
- snapshot/script/input/pages 关键流程

## 排查指南（Troubleshooting）

- **浏览器启动失败**：检查本机 Chrome/Chromium 可用性；必要时在 `config.py` 指定 `BROWSER_PATH`。
- **元素操作提示 Unknown uid**：先重新执行 `take_snapshot`，再使用最新 `uid`。
- **Performance/Extensions 调用报 UNSUPPORTED_OPERATION**：在 `config.py` 打开对应开关。
- **路径问题（Windows）**：优先绝对路径与 `C:/...` 形式，避免相对路径歧义。