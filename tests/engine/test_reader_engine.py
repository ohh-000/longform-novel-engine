"""Contracts for commercial-reader optimization helpers."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_reader_simulator_caps_high_score_when_payoff_missing(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return json.dumps({
            "continue_score": 9,
            "payoff_score": 5,
            "confusion_score": 2,
            "first_300_words_continue": "会继续看，因为通信柜和异常天空有反常同屏。",
            "drop_off_points": [],
            "boring_segments": [],
            "confusing_terms": [],
            "payoff_moments": [],
            "continue_reasons": ["开场有反常画面"],
            "reader_emotion_curve": ["好奇", "等待", "落空"],
            "next_chapter_pull": "想知道淡白竖线是什么。",
            "actionable_feedback": ["补一个可被读者感知的阶段性兑现。"],
        }, ensure_ascii=False)

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_reader_simulator("测试大纲", "正文" * 800, director_plan={"ending_hook": "淡白竖线"})

    assert result.score == 7
    assert not result.passed
    assert any("兑现" in flag for flag in result.red_flags)


def test_reader_simulator_requires_concrete_reader_replay(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return json.dumps({
            "continue_score": 9,
            "payoff_score": 9,
            "confusion_score": 1,
            "first_300_words_continue": "制造悬念，很吸引人。",
            "drop_off_points": [],
            "boring_segments": [],
            "confusing_terms": [],
            "payoff_moments": ["爽点明显"],
            "continue_reasons": ["很精彩"],
            "reader_emotion_curve": ["震撼", "期待"],
            "next_chapter_pull": "制造悬念。",
            "actionable_feedback": [],
        }, ensure_ascii=False)

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_reader_simulator("测试大纲", "正文" * 800)

    assert result.score == 7
    assert not result.passed
    assert any("空泛" in flag for flag in result.red_flags)


def test_opening_audition_selects_strongest_candidate(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return json.dumps({
            "selected_index": 2,
            "selected_mode": "情绪压迫版",
            "reason": "第二版从欠费短信切入，立刻把Protagonist个人压力和天空异常扣在一起。",
            "candidates": [
                {"mode": "悬疑钩子版", "text": "天空裂开。", "hook_score": 7},
                {"mode": "情绪压迫版", "text": "欠费短信弹出来时，Protagonist正蹲在没人抬头看的天空下面修线。", "hook_score": 9},
                {"mode": "视觉冲击版", "text": "the ocean上空一条淡白竖线。", "hook_score": 8},
            ],
            "writer_instruction": "采用第二版的欠费短信和通信柜开场，前三百字必须保留个人压力。",
        }, ensure_ascii=False)

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_opening_audition("上下文", "大纲", director_plan={"opening_hook": "通信柜"})

    assert result.selected_index == 2
    assert result.selected_text.startswith("欠费短信")
    assert "个人压力" in result.writer_instruction


def test_reader_expectation_ledger_update_tracks_payoff_and_new_hooks():
    from engine.reader_expectations import update_reader_expectations

    ledger = {
        "open_loops": [
            {"id": "old-1", "question": "淡白竖线是什么？", "urgency": 8, "status": "open"},
            {"id": "old-2", "question": "Protagonist会不会被机构发现？", "urgency": 6, "status": "open"},
        ],
        "recent_payoffs": [],
    }
    reader_report = {
        "payoff_moments": ["Protagonist叠图确认多个海上碎片都指向同一条淡白竖线"],
        "next_chapter_pull": "淡白竖线中心出现新的坐标，但视频正在消失。",
        "drop_off_points": ["中段术语解释略长"],
    }
    director_plan = {
        "story_editor_brief": {
            "reader_retention_question": "Protagonist能不能在缓存消失前锁定the ocean线索？",
            "next_chapter_pull": "坐标会指向the ocean中心",
        }
    }

    updated = update_reader_expectations(ledger, chapter_number=4, director_plan=director_plan, reader_report=reader_report)

    assert len(updated["open_loops"]) <= 8
    assert any(loop["source_chapter"] == 4 and "缓存消失" in loop["question"] for loop in updated["open_loops"])
    assert any("淡白竖线" in payoff["moment"] for payoff in updated["recent_payoffs"])
    assert updated["reader_risks"][-1]["chapter"] == 4


def test_orchestrator_uses_opening_audition_and_reader_simulator_feedback(monkeypatch):
    from engine.agent_callers import WriterResult, CriticResult
    import engine.main_orchestrator as orchestrator

    writer_kwargs = []
    expectation_updates = []

    def fake_call_opening_audition(*args, **kwargs):
        return type("Opening", (), {
            "selected_index": 1,
            "selected_text": "欠费短信弹出。",
            "writer_instruction": "前三百字采用欠费短信开场。",
            "raw_json": {},
        })()

    def fake_call_writer(context, outline, **kwargs):
        writer_kwargs.append(kwargs)
        return WriterResult(text="# 第96章 测试\n\n" + "正文" * 1000)

    def fake_call_reader_simulator(*args, **kwargs):
        return type("Reader", (), {
            "score": 8,
            "passed": True,
            "red_flags": [],
            "actionable_feedback": ["保留欠费短信钩子。"],
            "raw_json": {"payoff_moments": ["欠费短信和异常同屏"], "next_chapter_pull": "坐标消失前要追上"},
        })()

    def fake_update_reader_expectations(ledger, chapter_number, director_plan, reader_report):
        expectation_updates.append((chapter_number, reader_report))
        return {"open_loops": [{"question": "坐标消失前要追上", "source_chapter": chapter_number}], "recent_payoffs": []}

    monkeypatch.setattr(orchestrator, "update_reader_ledger_step", fake_update_reader_expectations)
    monkeypatch.setattr(orchestrator, "build_context", lambda outline, target="writer": "## STORY CLOCK\n距首次天空异常: 7 天\n当前阶段: 公共发酵期")
    monkeypatch.setattr(orchestrator, "call_director", lambda *a, **k: type("R", (), {"plan": {"opening_hook": "通信柜", "story_editor_brief": {"next_chapter_pull": "坐标"}}})())
    monkeypatch.setattr(orchestrator, "call_opening_audition", fake_call_opening_audition)
    monkeypatch.setattr(orchestrator, "call_writer", fake_call_writer)
    monkeypatch.setattr(orchestrator, "call_critic", lambda *a, **k: CriticResult(8, True, {}, [], [], [], [], [], {}))
    monkeypatch.setattr(orchestrator, "call_reader_simulator", fake_call_reader_simulator)
    monkeypatch.setattr(orchestrator, "load_reader_expectations", lambda: {"open_loops": [], "recent_payoffs": []})
    monkeypatch.setattr(orchestrator, "update_reader_expectations", fake_update_reader_expectations)
    monkeypatch.setattr(orchestrator, "save_reader_expectations", lambda ledger: None)
    monkeypatch.setattr(orchestrator, "check_chapter_text", lambda text, **kwargs: [])
    monkeypatch.setattr(orchestrator, "check_repo_layout", lambda root: [])
    monkeypatch.setattr(orchestrator, "save_chapter", lambda *a, **k: None)

    orchestrator.generate_chapter(chapter_number=96, outline="测试开头竞稿与读者模拟", update_state=False, strict_quality=True)

    assert any("欠费短信" in str(kwargs.get("director_plan")) for kwargs in writer_kwargs)
    assert expectation_updates and expectation_updates[0][0] == 96
