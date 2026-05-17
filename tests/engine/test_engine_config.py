"""
test_engine_config.py — API 配置自动加载测试
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_load_dotenv_does_not_override_existing_env(tmp_path, monkeypatch):
    from engine.engine_config import load_dotenv

    env_file = tmp_path / ".env"
    env_file.write_text(
        "OPENAI_API_KEY=from_file\n"
        "OPENAI_BASE_URL='https://example.com/v1'\n"
        "NOVEL_ENGINE_MODEL=example-model\n",
        encoding="utf-8",
    )
    for key in ["OPENAI_BASE_URL", "NOVEL_ENGINE_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "from_env")

    loaded = load_dotenv(env_file)

    assert loaded["OPENAI_API_KEY"] == "from_file"
    assert os.environ["OPENAI_API_KEY"] == "from_env"
    assert os.environ["OPENAI_BASE_URL"] == "https://example.com/v1"
    assert os.environ["NOVEL_ENGINE_MODEL"] == "example-model"


def test_load_engine_config_falls_back_to_current_hermes_model(tmp_path, monkeypatch):
    import engine.engine_config as cfg

    hermes_config = tmp_path / "config.yaml"
    hermes_config.write_text(
        "model:\n"
        "  provider: xiaomi-2\n"
        "  default: mimo-v2.5-pro\n"
        "providers:\n"
        "  sub2api:\n"
        "    api_key: sk-sub2api\n"
        "    base_url: https://sub2api.example/v1\n"
        "    default_model: gpt-test\n"
        "  xiaomi-2:\n"
        "    api_key: tp-current1234567890\n"
        "    base_url: https://current.example/v1\n"
        "    default_model: fallback-model\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cfg, "HERMES_CONFIG_PATH", hermes_config)
    monkeypatch.setattr(cfg, "LOCAL_ENV_PATH", tmp_path / "missing.env")
    monkeypatch.setattr(cfg, "_candidate_hermes_config_paths", lambda: [hermes_config])
    monkeypatch.setattr(cfg, "DEFAULT_HERMES_PROVIDER", "")
    for key in ["OPENAI_API_KEY", "OPENAI_BASE_URL", "NOVEL_ENGINE_MODEL"]:
        monkeypatch.delenv(key, raising=False)

    result = cfg.load_engine_config()

    assert result["api_key"] == "tp-current1234567890"
    assert result["base_url"] == "https://current.example/v1"
    assert result["model"] == "mimo-v2.5-pro"
    assert result["hermes_provider"] == "xiaomi-2"


def test_explicit_novel_engine_provider_can_override_current_hermes_provider(tmp_path, monkeypatch):
    import engine.engine_config as cfg

    hermes_config = tmp_path / "config.yaml"
    hermes_config.write_text(
        "model:\n"
        "  provider: xiaomi-2\n"
        "  default: mimo-v2.5-pro\n"
        "providers:\n"
        "  sub2api:\n"
        "    api_key: sk-sub2api1234567890\n"
        "    base_url: https://sub2api.example/v1\n"
        "    default_model: gpt-test\n"
        "  xiaomi-2:\n"
        "    api_key: tp-current\n"
        "    base_url: https://current.example/v1\n"
        "    default_model: fallback-model\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cfg, "LOCAL_ENV_PATH", tmp_path / "missing.env")
    monkeypatch.setattr(cfg, "_candidate_hermes_config_paths", lambda: [hermes_config])
    monkeypatch.setattr(cfg, "DEFAULT_HERMES_PROVIDER", "sub2api")
    for key in ["OPENAI_API_KEY", "OPENAI_BASE_URL", "NOVEL_ENGINE_MODEL"]:
        monkeypatch.delenv(key, raising=False)

    result = cfg.load_engine_config()

    assert result["api_key"] == "sk-sub2api1234567890"
    assert result["base_url"] == "https://sub2api.example/v1"
    assert result["model"] == "mimo-v2.5-pro"
    assert result["hermes_provider"] == "sub2api"
