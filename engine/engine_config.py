"""
engine_config.py — 小说引擎本地 API 配置加载

优先级：
1. 当前进程环境变量（用户临时 export 仍然最高优先）
2. 项目根目录 .env
3. Hermes 当前正在使用的 model.provider / model.default
4. 内置 OpenAI 默认 base_url / model
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_ENV_PATH = PROJECT_ROOT / ".env"
HERMES_CONFIG_PATH = Path.home() / ".hermes" / "config.yaml"

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-5.2"
DEFAULT_HERMES_PROVIDER = os.environ.get("NOVEL_ENGINE_HERMES_PROVIDER", "")


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def load_dotenv(path: Path = LOCAL_ENV_PATH, *, override: bool = False) -> dict[str, str]:
    """加载简单 KEY=VALUE 格式 .env；不依赖 python-dotenv。"""
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = _strip_quotes(value)
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        if override or key not in os.environ:
            os.environ[key] = value
        loaded[key] = value
    return loaded


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if not value:
        return ""
    return _strip_quotes(value)


def _load_simple_yaml(path: Path) -> dict[str, Any]:
    """
    解析 Hermes config.yaml 里本任务需要的简单映射。
    避免给小说引擎新增 PyYAML 依赖；支持当前 config 的缩进结构。
    """
    if not path.exists():
        return {}

    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        if line.startswith("-") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if value == "":
            node: dict[str, Any] = {}
            parent[key] = node
            stack.append((indent, node))
        else:
            parent[key] = _parse_scalar(value)
    return root


def _candidate_hermes_config_paths() -> list[Path]:
    """Hermes 运行时可能把 HOME 切到 profile/home；同时兼容真实用户目录。"""
    candidates = [HERMES_CONFIG_PATH]
    real_home = os.environ.get("REAL_HOME") or os.environ.get("SUDO_USER_HOME")
    if real_home:
        candidates.append(Path(real_home) / ".hermes" / "config.yaml")
    candidates.append(Path("/home/ubuntu/.hermes/config.yaml"))
    deduped: list[Path] = []
    for path in candidates:
        if path not in deduped:
            deduped.append(path)
    return deduped


def _provider_from_hermes_config(provider_name: str | None = None) -> dict[str, str]:
    provider_name = DEFAULT_HERMES_PROVIDER if provider_name is None else provider_name
    for config_path in _candidate_hermes_config_paths():
        data = _load_simple_yaml(config_path)
        providers = data.get("providers") or {}
        model_cfg = data.get("model") or {}
        if not isinstance(providers, dict) or not isinstance(model_cfg, dict):
            continue

        active_provider = provider_name or str(model_cfg.get("provider") or "")
        active_model = str(model_cfg.get("default") or "")
        provider = providers.get(active_provider) or {}
        if not active_provider or not isinstance(provider, dict):
            continue
        api_key = str(provider.get("api_key") or "")
        if api_key:
            return {
                "api_key": api_key,
                "base_url": str(provider.get("base_url") or ""),
                "default_model": active_model or str(provider.get("default_model") or ""),
                "provider_name": active_provider,
            }
    return {"api_key": "", "base_url": "", "default_model": "", "provider_name": provider_name}


def load_engine_config() -> dict[str, str]:
    """把本地配置灌入 os.environ，并返回当前实际配置（敏感值不打印）。"""
    loaded_env = load_dotenv(LOCAL_ENV_PATH)

    provider = _provider_from_hermes_config()
    env_api_key = os.environ.get("OPENAI_API_KEY", "")
    env_base_url = os.environ.get("OPENAI_BASE_URL", "")
    env_model = os.environ.get("NOVEL_ENGINE_MODEL", "")
    if "OPENAI_API_KEY" not in loaded_env and provider.get("api_key"):
        env_api_key = provider["api_key"]
    if "OPENAI_BASE_URL" not in loaded_env and provider.get("base_url"):
        env_base_url = provider["base_url"]
    if "NOVEL_ENGINE_MODEL" not in loaded_env and provider.get("default_model"):
        env_model = provider["default_model"]

    env_base_url = env_base_url or DEFAULT_BASE_URL
    env_model = env_model or DEFAULT_MODEL

    return {
        "api_key": env_api_key,
        "base_url": env_base_url,
        "model": env_model,
        "hermes_provider": provider.get("provider_name", DEFAULT_HERMES_PROVIDER),
    }


def has_api_key() -> bool:
    return bool(load_engine_config().get("api_key"))


def masked_key(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 12:
        return value[:3] + "***"
    return value[:8] + "..." + value[-4:]
