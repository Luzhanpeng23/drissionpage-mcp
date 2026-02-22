# python-drissionpage-mcp

Language / 语言: **English** | [简体中文](README.md)

A local MCP server built on DrissionPage (`stdio` transport), providing browser automation capabilities in a style close to Chrome DevTools MCP.

Internal server name: `drissionpage-mcp-local`

## Documentation

- [Tool reference](#tool-reference)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Tests](#tests)

## Key features

- Page lifecycle management: create, switch, close, navigate, resize
- Element interaction: click, input, drag, upload, key combos
- Snapshot and scripting: accessibility text snapshot + `evaluate_script`
- Observability: Network / Console list and detail APIs
- Screenshots: page/element, inline base64 or file output
- Emulation: network, CPU, UA, geolocation, viewport, color scheme
- Optional advanced capabilities: performance trace and extension tools (disabled by default)

## Disclaimers

- This server controls your local browser directly. Use only on authorized targets.
- Tool calls may access page content, console logs, and network request data.
- Performance/Extension toolsets are high-impact features and are disabled by default in `config.py`.

## Usage statistics

- No telemetry upload is built into this project.
- Runtime state is kept in local process memory only (tab mapping, network/console buffers, snapshot index, etc.).

## Requirements

- Python 3.11+
- Available Chromium/Chrome runtime
- Dependencies:
  - `DrissionPage>=4.1.1`
  - `mcp>=1.0.0`
  - `pytest>=8.0.0`

Install:

```bash
pip install -r requirements.txt
```

## Getting started

### 1) Start server locally (stdio)

```bash
python server.py
```

The server is started via `FastMCP(...).run(transport="stdio")` in `server.py`.

### 2) MCP configuration example (`.mcp.json`)

Put `.mcp.json` in your working directory (usually the project root) or where your client expects it.

#### Example: system Python (generic)

```json
{
  "mcpServers": {
    "drissionpage-local": {
      "command": "python",
      "args": ["server.py"],
      "cwd": "<your-absolute-path>/python-drissionpage-mcp"
    }
  }
}
```

Notes:

- `drissionpage-local` is the client-side alias and can be renamed.
- Internal MCP name is `drissionpage-mcp-local`; you do not need to repeat it in `.mcp.json`.
- Replace `cwd` with your own absolute project path.
- If client working directory is not project root, change `args` to `"<your-absolute-path>/python-drissionpage-mcp/server.py"`.

### 3) Quick verification

```bash
pytest -q
```

## Tool reference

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

### Performance (disabled by default)

- `performance_start_trace`
- `performance_stop_trace`
- `performance_analyze_insight`

### Extensions (disabled by default)

- `install_extension`
- `uninstall_extension`
- `list_extensions`
- `reload_extension`

### Runtime

- `shutdown`

## Configuration

Configuration is centralized in [config.py](config.py), without environment variables or CLI arguments.

| Item | Default | Description |
|---|---:|---|
| `HEADLESS` | `False` | Run browser in headless mode |
| `AUTO_PORT` | `True` | Auto-allocate debugging port |
| `BROWSER_PATH` | `None` | Browser executable path |
| `USER_DATA_PATH` | `None` | Fixed user-data directory |
| `CHROME_ARGS` | `[]` | Extra Chrome arguments |
| `LOAD_MODE` | `"normal"` | Page load strategy: `normal/eager/none` |
| `DEFAULT_TIMEOUT_MS` | `10000` | Default timeout in ms |
| `MAX_TEXT_BODY_CHARS` | `10000` | Max text response body length |
| `MAX_SNAPSHOT_NODES` | `1200` | Snapshot node limit |
| `MAX_SNAPSHOT_TEXT_CHARS` | `80000` | Snapshot text limit |
| `ENABLE_PERFORMANCE_TOOLS` | `False` | Enable performance tools |
| `ENABLE_EXTENSION_TOOLS` | `False` | Enable extension tools |
| `INCLUDE_DEBUG_META` | `False` | Include lightweight debug metadata |

## Concepts

- **UID lifecycle**: `uid` values from `take_snapshot` are tied to current page state and may become stale after DOM/page changes.
- **Emulation semantics**: omitted fields keep current state; explicit `null` (or `auto` for color scheme) resets state.
- **Observability window**: network/console keep current-navigation data plus preserved recent windows, with pagination and detail lookup.
- **File-output semantics**: `take_screenshot` and `get_network_request` can write to file paths and return resolved saved paths.

## Project structure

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

## Tests

```bash
pytest -q
```

Current coverage highlights:

- tool surface registration alignment
- stdio e2e tool-chain smoke tests
- emulation parameter semantics
- network/console detail flows
- snapshot/script/input/pages core flows

## Troubleshooting

- **Browser startup fails**: verify local Chrome/Chromium availability; set `BROWSER_PATH` in `config.py` if needed.
- **Unknown uid in element tools**: call `take_snapshot` again and use the latest `uid`.
- **UNSUPPORTED_OPERATION on Performance/Extensions**: enable corresponding flags in `config.py`.
- **Windows path issues**: prefer absolute paths and `C:/...` style to avoid ambiguity.