"""项目内统一配置（不依赖环境变量或命令行参数）。"""

from pathlib import Path

# 浏览器启动配置
HEADLESS = False
AUTO_PORT = True

# 可选：显式指定浏览器可执行文件路径，不需要时保持 None
BROWSER_PATH: str | None = None

# 可选：固定 user data 目录，不需要时保持 None
USER_DATA_PATH: str | None = None

# 可选：额外浏览器参数
CHROME_ARGS: list[str] = []

# 页面加载策略：normal / eager / none
LOAD_MODE = "normal"

# 默认超时（毫秒）
DEFAULT_TIMEOUT_MS = 10_000

# 结果体限制（与 TS 风格保持一致：超出后截断并标记）
MAX_TEXT_BODY_CHARS = 10_000
MAX_SNAPSHOT_NODES = 1_200
MAX_SNAPSHOT_TEXT_CHARS = 80_000

# 高风险工具开关（按项目偏好：代码内开关，不使用环境变量/CLI）
ENABLE_PERFORMANCE_TOOLS = False
ENABLE_EXTENSION_TOOLS = False

# 是否在返回结果中包含简要调试信息
INCLUDE_DEBUG_META = False

# 项目根目录（用于 README 中示例路径）
PROJECT_ROOT = Path(__file__).resolve().parent
