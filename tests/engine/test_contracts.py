"""Regression tests for strict Director/Writer/Critic contracts."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def _minimal_valid_director_plan():
    return {
        "viewpoint_mode": "Protagonist主视角",
        "present_characters": [
            {
                "name": "Protagonist",
                "mode": "现场",
                "current_state": "D7公共发酵期，疲惫但能行动",
                "relationship_to_lu_ci": "本人",
                "knowledge_boundary": "不知道适配者筛查",
            }
        ],
        "core_event": "Protagonist确认the ocean淡白竖光线索",
        "time_anchor": {
            "story_day": "D7",
            "elapsed_since_last_chapter": "三天",
            "elapsed_since_anomaly": "7天",
            "phase": "公共发酵期",
            "time_passage_effect": "官方口径稳定，公众开始习惯异常",
        },
        "plot_three_elements": {
            "time_pressure": "视频正在被删除",
            "causal_pressure": "公开碎片只剩短暂缓存",
            "character_pressure": "Protagonist必须决定是否继续追踪公开海上碎片",
        },
        "opening_hook": "Protagonist蹲在通信柜前修线，头顶天空异常没人再看",
        "story_editor_brief": {
            "reader_retention_question": "读者会想知道Protagonist如何从公共碎片里意识到海上异常",
            "first_300_words_hook": "通信柜、电视新闻和没人再抬头的天空形成反常画面",
            "scene_turning_points": ["新闻闪过海上异常", "缓存视频开始消失"],
            "must_read_to_end_reason": "叠图会揭出同一条淡白竖线",
            "next_chapter_pull": "淡白竖线指向the ocean中心但还不能解释",
            "memorable_image": "坨掉的面旁边，手机缓存一条条变灰",
        },
        "protagonist_choice": "在维修间隙继续追踪公开海上碎片",
        "cost_or_consequence": "错过休息并被异常重新拖回现实压力里",
        "ensemble_mainline_function": {
            "mainline_service": "Protagonist主视角章节，无独立群像段落",
            "scale_or_cost_added": "",
            "why_lu_ci_absent": "",
            "handoff_to_lu_ci_or_main_plot": "the ocean线索交回主线",
        },
        "scene_plan": [
            {
                "scene": 1,
                "location": "老小区通信柜",
                "present_characters": ["Protagonist"],
                "entry_cause": "物业报修",
                "goal": "修好断网",
                "conflict": "线路老化且居民催促",
                "turn": "新闻播出海上异常画面",
                "emotion": "烦躁→警觉",
                "must_show": "万用表、扎带、电视新闻同屏",
                "writer_instructions": "只写排障和发现线索，不写机构接触",
            },
            {
                "scene": 2,
                "location": "拉面馆",
                "present_characters": ["Protagonist"],
                "entry_cause": "修完网后补饭",
                "goal": "追踪海上碎片",
                "conflict": "视频陆续消失",
                "turn": "多个碎片指向同一片海",
                "emotion": "饥饿疲惫→强迫专注",
                "must_show": "面坨掉、手机缓存、截图叠图",
                "writer_instructions": "结尾只留下the ocean线索，不确认裂缝",
            },
        ],
        "ending_hook": "叠图中心出现同一条淡白竖线",
        "forbidden_moves": ["不得提前启动适配者筛查", "不得写私人谍战追逐线"],
    }


def _minimal_valid_ensemble_plan():
    plan = _minimal_valid_director_plan()
    plan["viewpoint_mode"] = "无男主章"
    plan["present_characters"] = [
        {
            "name": "失败候选者母亲",
            "mode": "现场",
            "current_state": "the ocean裂缝确认后，等待医疗隔离区通知",
            "relationship_to_lu_ci": "不认识Protagonist，但她儿子的失败会压到后续第一批任务选择上",
            "knowledge_boundary": "只知道儿子参加保密测试，不懂适配参数和项目全貌",
        }
    ]
    plan["core_event"] = "一名失败候选者的家属在隔离区外收到不可逆损伤通知"
    plan["protagonist_choice"] = ""
    plan["protagonist_agency_hook"] = ""
    plan["reader_care_reason"] = "读者看见被写成测试样本的人背后有母亲和生活，不只是项目数字"
    plan["not_fair_emotion"] = "家属连儿子到底看见了什么都不能问，只能签收一袋私人物品"
    plan["cost_or_consequence"] = "失败适配者的损伤让项目组转向寻找反应更轻、还能沟通执行的人"
    plan["ensemble_mainline_function"] = {
        "mainline_service": "证明Protagonist不是天选爽点，而是失败者之后被迫筛出的第一批合适者",
        "scale_or_cost_added": "把适配测试从参数流程变成真实家庭损失，增加Protagonist后续接受任务的心理代价",
        "why_lu_ci_absent": "Protagonist此时尚未进入项目视野，家属视角更能呈现失败代价",
        "handoff_to_lu_ci_or_main_plot": "隔离区报告结论转入Dawn计划筛选条件：清醒、能沟通、后遗症轻、能执行简单任务",
    }
    plan["scene_plan"] = [
        {
            "scene": 1,
            "location": "隔离区外的家属等待室",
            "present_characters": ["失败候选者母亲", "医生"],
            "entry_cause": "暴露测试后家属被叫到等待室",
            "goal": "母亲想知道儿子能不能醒",
            "conflict": "医生只能给保密范围内的损伤说明",
            "turn": "医生递出私人物品袋而不是探视许可",
            "emotion": "强撑体面→手发僵",
            "must_show": "透明物品袋里的钥匙、饭卡和没来得及寄出的快递单",
            "writer_instructions": "不写项目参数，用家属反应呈现失败代价",
        },
        {
            "scene": 2,
            "location": "隔离区值班台",
            "present_characters": ["医生", "项目记录员"],
            "entry_cause": "家属离开后医生补录测试结论",
            "goal": "记录下一轮筛选条件",
            "conflict": "强反应者无法执行任务，项目必须改筛选逻辑",
            "turn": "记录员把“反应强度”划掉，改写成“清醒沟通能力”",
            "emotion": "麻木→不忍",
            "must_show": "表格栏位被划掉，笔尖停在‘可沟通’三个字上",
            "writer_instructions": "结尾把筛选逻辑交回主线，不提前点名Protagonist",
        },
    ]
    plan["ending_hook"] = "新筛选条件被送进Dawn计划：强不是第一条件，活着清醒才是。"
    return plan

def test_validate_director_plan_rejects_missing_required_fields():
    from engine.agent_callers import validate_director_plan

    errors = validate_director_plan({"core_event": "只有一句话"})

    assert any("present_characters" in e for e in errors)
    assert any("scene_plan" in e for e in errors)
    assert any("forbidden_moves" in e for e in errors)


def test_validate_director_plan_accepts_complete_plan():
    from engine.agent_callers import validate_director_plan

    assert validate_director_plan(_minimal_valid_director_plan()) == []


def test_validate_director_plan_accepts_no_protagonist_ensemble_plan():
    from engine.agent_callers import validate_director_plan

    assert validate_director_plan(_minimal_valid_ensemble_plan()) == []


def test_validate_director_plan_rejects_ensemble_without_mainline_function():
    from engine.agent_callers import validate_director_plan

    plan = _minimal_valid_ensemble_plan()
    plan["ensemble_mainline_function"] = {"mainline_service": "证明失败代价"}

    errors = validate_director_plan(plan)

    assert any("ensemble_mainline_function" in e for e in errors)


def test_validate_director_plan_requires_story_editor_brief():
    from engine.agent_callers import validate_director_plan

    plan = _minimal_valid_director_plan()
    plan.pop("story_editor_brief", None)

    errors = validate_director_plan(plan)

    assert any("story_editor_brief" in e for e in errors)


def test_critic_caps_high_score_when_retention_fields_missing(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return """
        {
          "score": 9,
          "pass": true,
          "breakdown": {
            "friction": 9,
            "humanity": 9,
            "dialogue_tension": 9,
            "pacing_visual": 9,
            "reader_accessibility": 9,
            "character_deai": 9,
            "resonance": 9
          },
          "resonance_score": 9,
          "protagonist_agency_score": 9,
          "director_adherence_score": 9,
          "director_logic_score": 9,
          "reader_care_reason": "Protagonist为具体的人承担风险",
          "not_fair_moment": "普通人被流程当成节点",
          "choice_cost": "Protagonist留下可追责痕迹",
          "ending_hook_unresolved": "淡白竖线仍在扩大",
          "protagonist_agency_hook": "Protagonist在维修间隙继续追踪海上异常",
          "director_adherence": "已执行",
          "director_checklist": {"scene_plan": "已执行"},
          "strengths": ["开场有画面"],
          "weaknesses": [{"quote": "问题段", "roast": "还不够狠", "fix": "加强"}],
          "red_flags": [],
          "ai_flags": []
        }
        """

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_critic("测试大纲", "# 第1章\n\n正文" * 500, director_plan=_minimal_valid_director_plan())

    assert result.score == 7
    assert not result.passed
    assert any("读者留存" in flag or "追更" in flag for flag in result.red_flags)


def test_critic_allows_no_protagonist_ensemble_when_mainline_function_is_strong(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return """
        {
          "score": 9,
          "pass": true,
          "breakdown": {"resonance": 9, "retention": 9, "director_adherence": 9, "director_logic": 9, "ensemble_mainline": 9},
          "resonance_score": 9,
          "retention_score": 9,
          "protagonist_agency_score": 0,
          "director_adherence_score": 9,
          "director_logic_score": 9,
          "reader_care_reason": "失败候选者母亲接过透明物品袋，读者看见测试背后的家庭损失",
          "not_fair_moment": "母亲不能问儿子看见了什么，只能签收钥匙和饭卡",
          "choice_cost": "医生把反应强度划掉，承认下一轮只能找还能清醒沟通的人",
          "ending_hook_unresolved": "新筛选条件被送入Dawn计划，下一章会压到新的候选人身上",
          "ensemble_mainline_function": "正文证明Protagonist不是天选爽点，而是失败者之后的筛选结果；结尾把清醒沟通条件交回Dawn计划主线",
          "director_adherence": "已执行无男主群像方案",
          "director_checklist": {"scene_plan": "两场均完成", "ensemble_mainline_function": "已兑现"},
          "first_300_words_hook": "透明物品袋先出现，母亲以为是探视许可，结果看见钥匙和饭卡",
          "mid_chapter_turn": "医生递出的不是探视许可，而是私人物品签收单",
          "must_read_to_end_reason": "结尾改写筛选逻辑，把失败代价转成Dawn计划下一步",
          "next_chapter_pull": "清醒沟通能力成为新条件，但读者还不知道会筛到谁",
          "memorable_image": "表格上的反应强度被划掉，笔尖停在可沟通三个字上",
          "skippable_paragraphs": ["无；两场都承担筛选逻辑转折"],
          "reader_walkaway_point": "无明确弃读点；开场物品袋误会、中段签收单转折、结尾筛选条件改写连续推进",
          "reader_confusion_point": "无明显困惑；暴露测试只通过家属签收和表格改字呈现，不依赖参数术语",
          "reader_emotional_aftertaste": "读者留下的是透明物品袋里钥匙和饭卡带来的家庭损失感",
          "strengths": ["群像服务主线"],
          "weaknesses": [{"quote": "物品袋", "roast": "可再刺一点", "fix": "加强母亲动作"}],
          "red_flags": [],
          "ai_flags": []
        }
        """

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_critic("失败候选者群像", "# 第5章\n\n正文" * 500, director_plan=_minimal_valid_ensemble_plan())

    assert result.score == 9
    assert result.passed
    assert not any("Protagonist主动性不足" in flag for flag in result.red_flags)


def test_critic_caps_ensemble_high_score_when_mainline_function_missing(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return """
        {
          "score": 9,
          "pass": true,
          "breakdown": {"resonance": 9, "retention": 9, "director_adherence": 9, "director_logic": 9},
          "resonance_score": 9,
          "retention_score": 9,
          "protagonist_agency_score": 0,
          "director_adherence_score": 9,
          "director_logic_score": 9,
          "reader_care_reason": "母亲签收物品袋",
          "not_fair_moment": "不能探视",
          "choice_cost": "医生改筛选条件",
          "ending_hook_unresolved": "新条件送入项目",
          "director_adherence": "已执行",
          "director_checklist": {"scene_plan": "已执行"},
          "first_300_words_hook": "透明物品袋和探视许可误会",
          "mid_chapter_turn": "递出私人物品袋",
          "must_read_to_end_reason": "结尾改筛选条件",
          "next_chapter_pull": "新条件会筛到新人",
          "memorable_image": "笔尖停在可沟通三个字上",
          "skippable_paragraphs": [],
          "reader_walkaway_point": null,
          "reader_confusion_point": null,
          "reader_emotional_aftertaste": "透明物品袋带来的家庭损失感",
          "strengths": ["有画面"],
          "weaknesses": [{"quote": "物品袋", "roast": "还可以", "fix": "加强"}],
          "red_flags": [],
          "ai_flags": []
        }
        """

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_critic("失败候选者群像", "# 第5章\n\n正文" * 500, director_plan=_minimal_valid_ensemble_plan())

    assert result.score == 7
    assert not result.passed
    assert any("ensemble_mainline_function" in flag for flag in result.red_flags)


def test_world_rules_include_active_realm_and_resource_rules():
    from engine.state_manager import build_context

    context = build_context("示例章：测试上下文构建", target="director")

    assert "当前活跃世界" in context
    assert "Other Realm" in context
    assert "竞争机制" in context
    assert "资源层规则" in context
    assert "Dawn号" in context


def test_writer_context_hides_hidden_secrets_but_director_sees_them():
    import json
    from pathlib import Path

    from engine.state_manager import build_context

    outline = "示例章：测试上下文构建"
    writer_context = build_context(outline, target="writer")
    director_context = build_context(outline, target="director")

    characters = json.loads(Path("state_db/characters.json").read_text(encoding="utf-8"))
    hidden_values = []
    for character in characters.get("characters", {}).values():
        hidden = character.get("hidden_secrets", [])
        if isinstance(hidden, list):
            hidden_values.extend(str(item) for item in hidden if str(item).strip())
        elif str(hidden).strip():
            hidden_values.append(str(hidden))

    assert hidden_values, "fixture should contain at least one hidden secret"
    for secret in hidden_values:
        assert secret not in writer_context
    assert any(secret in director_context for secret in hidden_values)


def test_critic_context_includes_story_clock():
    from engine.state_manager import build_context

    context = build_context("示例章：测试上下文构建", target="critic")

    assert "STORY CLOCK" in context
    assert "距首次天空异常" in context


def test_director_context_includes_serial_editor_rhythm_radar():
    from engine.state_manager import build_context

    context = build_context("示例章：测试上下文构建", target="director")

    assert "SERIAL EDITOR RHYTHM RADAR" in context
    assert "最近章节节奏" in context
    assert "连续章节风险" in context
    assert "Director 必须避免重复上一章的开场、冲突模式和章末钩子" in context


def test_writer_context_does_not_include_serial_editor_radar():
    from engine.state_manager import build_context

    context = build_context("示例章：测试上下文构建", target="writer")

    assert "SERIAL EDITOR RHYTHM RADAR" not in context


def test_quality_gate_is_generic_not_chapter_specific():
    from engine.quality_gate import check_chapter_text, has_errors

    text = "# 第4章 测试\n\nProtagonist看到适配者名单，旁边写着100.00%。私人车辆停在楼下，有不明人员追逐他。" * 80
    issues = check_chapter_text(text, elapsed_days_since_anomaly=7, phase="公共发酵期")

    assert not has_errors(issues)
    assert not any(i.code == "STALE_FIRST_ACT_CANON" for i in issues)


def test_failed_draft_does_not_overwrite_existing_chapter(monkeypatch):
    """Regression: failed drafts must not overwrite the existing chapter file."""
    from engine.agent_callers import WriterResult, CriticResult
    import engine.main_orchestrator as orchestrator

    chapter_path = orchestrator.CHAPTERS_DIR / "vol1-ch099.md"
    original_text = "# 第99章 旧稿\n\n" + "旧稿正文" * 400
    chapter_path.write_text(original_text, encoding="utf-8")

    def fake_build_context(outline, target="writer"):
        return "## STORY CLOCK\n距首次天空异常: 7 天\n当前阶段: 公共发酵期"

    def fake_call_writer(*args, **kwargs):
        return WriterResult(text="# 第99章 失败稿\n\n短稿。")

    def fake_call_critic(*args, **kwargs):
        return CriticResult(
            score=8,
            passed=True,
            breakdown={},
            strengths=[],
            red_flags=[],
            weaknesses=["测试反馈"],
            actionable_feedback=[],
            ai_flags=[],
            raw_json={},
        )

    monkeypatch.setattr(orchestrator, "build_context", fake_build_context)
    monkeypatch.setattr(orchestrator, "call_director", lambda *a, **k: type("R", (), {"plan": _minimal_valid_director_plan()})())
    monkeypatch.setattr(orchestrator, "call_writer", fake_call_writer)
    monkeypatch.setattr(orchestrator, "call_critic", fake_call_critic)
    monkeypatch.setattr(orchestrator, "run_opening_audition_step", lambda writer_context, outline, director_plan: director_plan)
    monkeypatch.setattr(orchestrator, "run_reader_simulator_step", lambda *a, **k: None)
    monkeypatch.setattr(orchestrator, "update_reader_ledger_step", lambda *a, **k: {})
    monkeypatch.setattr(orchestrator, "check_repo_layout", lambda root: [])

    try:
        try:
            orchestrator.generate_chapter(
                chapter_number=99,
                outline="测试失败稿不覆盖旧稿",
                update_state=False,
                strict_quality=True,
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError("strict quality should abort invalid draft")

        assert chapter_path.read_text(encoding="utf-8") == original_text
    finally:
        chapter_path.unlink(missing_ok=True)


def test_orchestrator_passes_story_clock_to_quality_gate(monkeypatch):
    """Regression: quality gate must receive STORY CLOCK so first-act stale canon becomes error."""
    from engine.agent_callers import WriterResult, CriticResult
    import engine.main_orchestrator as orchestrator

    calls = []

    def fake_build_context(outline, target="writer"):
        return "\n".join([
            "## STORY CLOCK",
            "当前时间锚: D7",
            "距首次天空异常: 7 天",
            "当前阶段: 公共发酵期",
        ])

    def fake_check_chapter_text(text, **kwargs):
        calls.append(kwargs)
        return []

    monkeypatch.setattr(orchestrator, "build_context", fake_build_context)
    monkeypatch.setattr(orchestrator, "call_director", lambda *a, **k: type("R", (), {"plan": _minimal_valid_director_plan()})())
    monkeypatch.setattr(orchestrator, "call_writer", lambda *a, **k: WriterResult(text="# 第98章 测试\n\n" + "正文" * 1000))
    monkeypatch.setattr(orchestrator, "call_critic", lambda *a, **k: CriticResult(8, True, {}, [], [], ["测试反馈"], [], [], {}))
    monkeypatch.setattr(orchestrator, "run_opening_audition_step", lambda writer_context, outline, director_plan: director_plan)
    monkeypatch.setattr(orchestrator, "run_reader_simulator_step", lambda *a, **k: None)
    monkeypatch.setattr(orchestrator, "check_chapter_text", fake_check_chapter_text)
    monkeypatch.setattr(orchestrator, "check_repo_layout", lambda root: [])
    monkeypatch.setattr(orchestrator, "save_chapter", lambda *a, **k: None)

    orchestrator.generate_chapter(
        chapter_number=98,
        outline="测试 story clock 传入 quality gate",
        update_state=False,
        strict_quality=True,
    )

    assert calls
    assert all(call.get("elapsed_days_since_anomaly") == 7 for call in calls)
    assert all(call.get("phase") == "公共发酵期" for call in calls)


def test_orchestrator_reruns_director_when_critic_flags_director_logic(monkeypatch):
    """Regression: Critic director_logic failure should rerun Director before Writer revision."""
    from engine.agent_callers import WriterResult, CriticResult, DirectorResult
    import engine.main_orchestrator as orchestrator

    director_calls = []
    writer_plans = []

    def make_plan(label):
        plan = _minimal_valid_director_plan()
        plan["core_event"] = label
        return plan

    def fake_call_director(*args, **kwargs):
        director_calls.append(len(director_calls) + 1)
        return DirectorResult(plan=make_plan(f"方案{len(director_calls)}"), raw_json={})

    def fake_call_writer(context, outline, director_plan=None, revision_feedback=None, previous_draft=None, user_feedback=None):
        writer_plans.append(director_plan["core_event"] if director_plan else None)
        return WriterResult(text="# 第97章 测试\n\n" + "正文" * 1000)

    critiques = iter([
        CriticResult(7, False, {"director_logic": 5}, [], ["Director 逻辑错误"], ["逻辑错误"], ["重跑 Director"], [], {"director_logic_score": 5}),
        CriticResult(8, True, {"director_logic": 8}, [], [], ["测试反馈"], [], [], {"director_logic_score": 8}),
    ])

    monkeypatch.setattr(orchestrator, "build_context", lambda outline, target="writer": "## STORY CLOCK\n距首次天空异常: 7 天\n当前阶段: 公共发酵期")
    monkeypatch.setattr(orchestrator, "call_director", fake_call_director)
    monkeypatch.setattr(orchestrator, "call_writer", fake_call_writer)
    monkeypatch.setattr(orchestrator, "call_critic", lambda *a, **k: next(critiques))
    monkeypatch.setattr(orchestrator, "run_opening_audition_step", lambda writer_context, outline, director_plan: director_plan)
    monkeypatch.setattr(orchestrator, "run_reader_simulator_step", lambda *a, **k: None)
    monkeypatch.setattr(orchestrator, "check_chapter_text", lambda text, **kwargs: [])
    monkeypatch.setattr(orchestrator, "check_repo_layout", lambda root: [])
    monkeypatch.setattr(orchestrator, "save_chapter", lambda *a, **k: None)

    orchestrator.generate_chapter(
        chapter_number=97,
        outline="测试 Director 逻辑回退",
        update_state=False,
        strict_quality=True,
    )

    assert len(director_calls) == 2
    assert writer_plans == ["方案1", "方案2"]


def test_context_guard_rejects_generic_metadata_pollution():
    from engine.state_manager import find_stale_context_residue

    dirty = "## STORY STATE\n章节摘要混入README和GitHub仓库链接，并写着SHA256调试记录。"
    hits = find_stale_context_residue(dirty)

    assert any("README" in hit for hit in hits)
    assert any("SHA256" in hit for hit in hits)


def test_context_guard_allows_negated_guardrails():
    from engine.state_manager import find_stale_context_residue

    clean_guardrail = "不得把README、SHA256调试记录或GitHub仓库链接写进正文上下文。"

    assert find_stale_context_residue(clean_guardrail) == []

def test_critic_caps_high_score_when_reader_replay_is_vague(monkeypatch):
    from engine import agent_callers

    def fake_call_llm(*args, **kwargs):
        return """
        {
          "score": 9,
          "pass": true,
          "breakdown": {"resonance": 9, "retention": 9, "director_adherence": 9, "director_logic": 9},
          "resonance_score": 9,
          "retention_score": 9,
          "protagonist_agency_score": 9,
          "director_adherence_score": 9,
          "director_logic_score": 9,
          "reader_care_reason": "Protagonist为了一个具体的人承担风险",
          "not_fair_moment": "普通人被流程当成节点",
          "choice_cost": "Protagonist留下可追责痕迹",
          "ending_hook_unresolved": "舱门外的敲击还没有解释",
          "protagonist_agency_hook": "Protagonist拒绝立刻交出名单",
          "director_adherence": "已执行",
          "director_checklist": {"scene_plan": "已执行"},
          "first_300_words_hook": "制造悬念，引发期待",
          "mid_chapter_turn": "中段更紧张",
          "must_read_to_end_reason": "让读者想知道真相",
          "next_chapter_pull": "制造悬念",
          "memorable_image": "画面很震撼",
          "skippable_paragraphs": [],
          "reader_walkaway_point": "无明显弃读点",
          "reader_confusion_point": "无明显困惑",
          "reader_emotional_aftertaste": "震撼、期待、紧张",
          "strengths": ["结构完整"],
          "weaknesses": [{"quote": "问题段", "roast": "空", "fix": "具体化"}],
          "red_flags": [],
          "ai_flags": []
        }
        """

    monkeypatch.setattr(agent_callers, "_call_llm", fake_call_llm)

    result = agent_callers.call_critic("测试大纲", "# 第1章\n\n正文" * 500, director_plan=_minimal_valid_director_plan())

    assert result.score == 7
    assert not result.passed
    assert any("空泛" in flag or "读者回放" in flag for flag in result.red_flags)

