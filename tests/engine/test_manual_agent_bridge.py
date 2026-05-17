"""Tests for the Manual Agent Bridge handoff mode."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_manual_bridge_writes_request_and_reads_response(tmp_path, monkeypatch):
    import engine.manual_agent_bridge as bridge

    monkeypatch.setenv("NOVEL_ENGINE_MANUAL_AGENT_DIR", str(tmp_path))
    monkeypatch.setenv("NOVEL_ENGINE_MANUAL_AGENT_TIMEOUT", "2")
    monkeypatch.setenv("NOVEL_ENGINE_MANUAL_AGENT_POLL", "0.01")
    monkeypatch.setattr(bridge, "_COUNTER", 0)

    # 预先写入响应，模拟当前 Hermes 对话接管后回填。
    (tmp_path / "response_001.md").write_text("{\"score\": 10}", encoding="utf-8")

    result = bridge.call_manual_agent(
        system_prompt="你是 Critic，负责评审。",
        user_prompt="请评审这一章。",
        temperature=0.3,
        max_tokens=1000,
        json_mode=True,
    )

    assert result == "{\"score\": 10}"
    request_json = tmp_path / "request_001_critic.json"
    request_md = tmp_path / "request_001_critic.md"
    assert request_json.exists()
    assert request_md.exists()
    assert "请评审这一章" in request_md.read_text(encoding="utf-8")


def test_call_llm_uses_manual_bridge_without_api(monkeypatch):
    from engine import agent_callers

    monkeypatch.setattr(agent_callers, "call_manual_agent", lambda **kwargs: "manual-output")

    assert agent_callers._call_llm("system", "user") == "manual-output"
