"""Tests for user chapter feedback plumbing and isolation from durable state."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_callers_include_user_feedback_in_current_agent_prompts(monkeypatch):
    from engine import agent_callers

    seen = []

    def fake_call_llm(system_prompt, user_prompt, **kwargs):
        seen.append((system_prompt, user_prompt, kwargs))
        if kwargs.get("json_mode"):
            if "patch" in system_prompt.lower() or "局部" in system_prompt or "修订" in system_prompt:
                return '{"needs_full_rewrite": true, "patches": []}'
            if "critic" in system_prompt.lower() or "评审" in system_prompt:
                return """
                {
                  "score": 8,
                  "pass": true,
                  "breakdown": {"resonance": 8, "retention": 8, "director_adherence": 8, "director_logic": 8},
                  "resonance_score": 8,
                  "retention_score": 8,
                  "protagonist_agency_score": 8,
                  "director_adherence_score": 8,
                  "director_logic_score": 8,
                  "reader_care_reason": "用户指出某处动机不合理，评审已核对这一处是否修正",
                  "not_fair_moment": "流程压力落在具体人物身上",
                  "choice_cost": "Protagonist承担了可见代价",
                  "ending_hook_unresolved": "后续问题仍未解决",
                  "protagonist_agency_hook": "Protagonist做出主动选择",
                  "director_adherence": "已执行",
                  "director_checklist": {"scene_plan": "已执行"},
                  "first_300_words_hook": "开头具体画面能抓住读者",
                  "mid_chapter_turn": "中段有明确转折",
                  "must_read_to_end_reason": "读者要看到用户指出的问题如何解决",
                  "next_chapter_pull": "章末保留未解压力",
                  "memorable_image": "门缝里的光落在人物手背上",
                  "skippable_paragraphs": [],
                  "reader_walkaway_point": "无明显弃读点",
                  "reader_confusion_point": "无明显困惑",
                  "reader_emotional_aftertaste": "知道这次修改解决了人物动机问题",
                  "strengths": ["修订目标明确"],
                  "weaknesses": [{"quote": "测试段", "roast": "仍可更紧", "fix": "压缩解释"}],
                  "red_flags": [],
                  "ai_flags": []
                }
                """
            return '{"needs_full_rewrite": true, "patches": []}'
        return "# 第88章 测试\n\n正文已按意见处理。"

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    feedback = "用户判定：这里的人物动机不合理，必须改成先自保再行动。"
    agent_callers.call_writer("上下文", "大纲", user_feedback=feedback)
    agent_callers.call_critic("大纲", "正文" * 500, user_feedback=feedback)
    agent_callers.call_patch_reviser("大纲", "# 第88章\n\n旧正文" * 100, "critic反馈", user_feedback=feedback)

    prompts = "\n\n".join(prompt for _, prompt, _ in seen)
    assert "## 用户本章修改判定" in prompts
    assert feedback in prompts
    assert "只作为当前章节" in prompts


def test_orchestrator_user_feedback_defaults_to_no_state_update(monkeypatch):
    from engine.agent_callers import WriterResult, CriticResult, DirectorResult
    import engine.main_orchestrator as orchestrator

    calls = {"writer": [], "critic": [], "archivist": 0, "state": 0}

    def fake_call_writer(*args, **kwargs):
        calls["writer"].append(kwargs)
        return WriterResult(text="# 第87章 测试\n\n" + "正文" * 1200)

    def fake_call_critic(*args, **kwargs):
        calls["critic"].append(kwargs)
        return CriticResult(8, True, {}, [], [], ["测试反馈"], [], [], {})

    monkeypatch.setattr(orchestrator, "build_context", lambda outline, target="writer": "## STORY CLOCK\n距首次天空异常: 7 天\n当前阶段: 公共发酵期")
    monkeypatch.setattr(orchestrator, "call_director", lambda *a, **k: DirectorResult(plan={"core_event": "测试"}, raw_json={}))
    monkeypatch.setattr(orchestrator, "call_writer", fake_call_writer)
    monkeypatch.setattr(orchestrator, "call_critic", fake_call_critic)
    monkeypatch.setattr(orchestrator, "call_archivist", lambda *a, **k: calls.__setitem__("archivist", calls["archivist"] + 1))
    monkeypatch.setattr(orchestrator, "apply_state_updates", lambda *a, **k: calls.__setitem__("state", calls["state"] + 1))
    monkeypatch.setattr(orchestrator, "check_chapter_text", lambda text, **kwargs: [])
    monkeypatch.setattr(orchestrator, "check_repo_layout", lambda root: [])
    monkeypatch.setattr(orchestrator, "save_chapter", lambda *a, **k: None)

    orchestrator.generate_chapter(
        chapter_number=87,
        outline="测试用户意见隔离",
        user_feedback="用户判定：这段逻辑不合理，要改。",
    )

    assert calls["writer"] and calls["writer"][0]["user_feedback"].startswith("用户判定")
    assert calls["critic"] and calls["critic"][0]["user_feedback"].startswith("用户判定")
    assert calls["archivist"] == 0
    assert calls["state"] == 0
