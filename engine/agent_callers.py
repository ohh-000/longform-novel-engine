"""
agent_callers.py — 多 Agent API 调用模块

职责：
  1. Writer: 生成/修改章节正文
  2. Critic: 评审初稿，返回结构化 JSON 评分
  3. Archivist: 从定稿中提取状态变更，返回 JSON 更新指令

所有 Agent 使用 OpenAI 兼容 API（支持 OpenAI / DeepSeek / 本地模型等）。
"""

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from openai import OpenAI, APITimeoutError, APIError, BadRequestError

from engine.engine_config import load_engine_config, masked_key
from engine.manual_agent_bridge import call_manual_agent


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------

# 自动加载配置：环境变量 > 项目 .env > Hermes provider(sub2api) > OpenAI 默认值
_ENGINE_CONFIG = load_engine_config()
API_KEY = _ENGINE_CONFIG["api_key"]
BASE_URL = _ENGINE_CONFIG["base_url"]
MODEL = _ENGINE_CONFIG["model"]

# 超时和重试
API_TIMEOUT = 120  # 秒
MAX_API_RETRIES = 2  # API 调用本身的重试次数


def _get_client() -> OpenAI:
    """创建 OpenAI 客户端。"""
    return OpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=API_TIMEOUT)


def _call_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 8000,
    json_mode: bool = False,
) -> str:
    """
    底层 LLM 调用封装。带重试和错误处理。

    参数:
        system_prompt: 系统提示词
        user_prompt: 用户提示词
        temperature: 温度
        max_tokens: 最大输出 token
        json_mode: 是否要求 JSON 输出

    返回:
        模型输出文本

    异常:
        RuntimeError: API 调用失败且重试耗尽
    """
    manual_response = call_manual_agent(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        json_mode=json_mode,
    )
    if manual_response is not None:
        return manual_response

    client = _get_client()
    kwargs = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    def _without_json_mode() -> dict:
        fallback = dict(kwargs)
        fallback.pop("response_format", None)
        fallback["messages"] = [
            {"role": "system", "content": system_prompt + "\n\n重要：只输出合法 JSON，不要 Markdown 代码块，不要解释。"},
            {"role": "user", "content": user_prompt},
        ]
        return fallback

    last_error = None
    json_mode_disabled = False
    for attempt in range(MAX_API_RETRIES + 1):
        try:
            call_kwargs = _without_json_mode() if json_mode_disabled else kwargs
            response = client.chat.completions.create(**call_kwargs)
            content = response.choices[0].message.content
            if not content:
                raise RuntimeError("模型返回空内容")
            return content.strip()
        except BadRequestError as e:
            last_error = e
            msg = str(e).lower()
            if json_mode and not json_mode_disabled and any(k in msg for k in ["response_format", "json_object", "json mode", "unsupported"]):
                print("  [api] 当前模型/中转不支持 response_format=json_object，自动降级为普通 JSON 文本模式")
                json_mode_disabled = True
                continue
            raise RuntimeError(f"API 请求错误: {e}")
        except APITimeoutError as e:
            last_error = e
            wait = 2 ** attempt
            print(f"  [api] 超时，{wait}s 后重试 ({attempt+1}/{MAX_API_RETRIES+1})")
            time.sleep(wait)
        except APIError as e:
            last_error = e
            if getattr(e, "status_code", None) == 429:  # Rate limit
                wait = 5 * (attempt + 1)
                print(f"  [api] 限速，{wait}s 后重试")
                time.sleep(wait)
            else:
                raise RuntimeError(f"API 错误 ({getattr(e, 'status_code', '?')}): {getattr(e, 'message', e)}")
        except Exception as e:
            raise RuntimeError(f"API 调用异常: {e}")

    raise RuntimeError(f"API 调用失败，已重试 {MAX_API_RETRIES} 次: {last_error}")


# ---------------------------------------------------------------------------
# JSON 解析辅助
# ---------------------------------------------------------------------------

def _parse_json_response(raw: str) -> dict:
    """
    从模型输出中提取 JSON。

    处理情况：
      1. 纯 JSON → 直接解析
      2. JSON 包在 ```json ... ``` 中 → 提取后解析
      3. JSON 夹在其他文本中 → 尝试找 { ... } 块

    异常:
        ValueError: 无法提取有效 JSON
    """
    # 情况1：直接解析
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # 情况2：从代码块中提取
    code_block_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw, re.DOTALL)
    if code_block_match:
        try:
            return json.loads(code_block_match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 情况3：找最外层的 { ... }
    brace_match = re.search(r"\{.*\}", raw, re.DOTALL)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            pass

    raise ValueError(f"无法从模型输出中提取 JSON:\n{raw[:500]}...")


def _parse_score(value: Any, default: int = 0) -> int:
    """把模型返回的评分安全转为 0-10 int。"""
    try:
        score = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(0, min(10, score))


def _coerce_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _is_empty_review_value(value: Any) -> bool:
    """Treat model placeholders like “无/没有/null” as empty for Critic contracts."""
    if value in (None, "", [], {}):
        return True
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"null", "none", "n/a", "无", "没有", "暂无", "不存在", "无明显", "未提供"}:
            return True
    return False


def _looks_vague_review_text(value: Any, *, min_len: int = 12) -> bool:
    """Detect polite but useless reader-replay text that should not pass as evidence."""
    if _is_empty_review_value(value) or not isinstance(value, str):
        return True
    text = value.strip()
    if len(text) < min_len:
        return True
    vague_phrases = [
        "吸引读者", "引发期待", "制造悬念", "增强代入", "让读者想知道",
        "震撼", "紧张", "期待", "好奇", "有追更欲", "情绪复杂", "氛围很好",
    ]
    # A useful reader replay normally contains a concrete object/action/relationship/cost, not only editorial labels.
    concrete_marks = ["第", "段", "句", "画面", "动作", "对话", "门", "手", "血", "名单", "通行证", "水", "光", "舱", "母亲", "Protagonist"]
    return any(p in text for p in vague_phrases) and not any(m in text for m in concrete_marks)


def _looks_no_issue_text(value: Any) -> bool:
    """Detect explicit 'no issue' reader replay phrased with concrete support."""
    if _is_empty_review_value(value) or not isinstance(value, str):
        return False
    text = value.strip()
    no_issue_marks = ["无明确", "无明显", "没有明确", "没有明显", "不存在明确", "不存在明显"]
    return any(mark in text for mark in no_issue_marks)


# ---------------------------------------------------------------------------
# Agent 调用结果
# ---------------------------------------------------------------------------

@dataclass
class WriterResult:
    text: str  # 正文内容


@dataclass
class PatchRevisionResult:
    text: str
    patches_applied: int
    needs_full_rewrite: bool
    raw_json: dict


@dataclass
class DirectorResult:
    plan: dict
    raw_json: dict


@dataclass
class CriticResult:
    score: int
    passed: bool
    breakdown: dict
    strengths: list[Any]
    red_flags: list[Any]
    weaknesses: list[Any]
    actionable_feedback: list[Any]
    ai_flags: list[Any]
    raw_json: dict


@dataclass
class OpeningAuditionResult:
    selected_index: int
    selected_text: str
    writer_instruction: str
    raw_json: dict


@dataclass
class ReaderSimulatorResult:
    score: int
    passed: bool
    red_flags: list[Any]
    actionable_feedback: list[Any]
    raw_json: dict


@dataclass
class ArchivistResult:
    character_updates: dict
    new_characters: list
    timeline_entry: Optional[dict]
    foreshadowing_changes: list
    combat_log: Optional[dict] = None
    resource_changes: Optional[dict] = None
    raw_json: dict = None


# ---------------------------------------------------------------------------
# Prompt 文件加载
# ---------------------------------------------------------------------------

AGENTS_DIR = Path(__file__).parent.parent / "agents"


def _load_agent_prompt(name: str) -> str:
    """从 agents/{name}.md 读取 Agent 系统提示，避免代码和文档两套规则不同步。"""
    path = AGENTS_DIR / f"{name}.md"
    try:
        content = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as e:
        raise RuntimeError(f"缺少 Agent prompt 文件: {path}") from e
    if not content:
        raise RuntimeError(f"Agent prompt 文件为空: {path}")
    return content


# ---------------------------------------------------------------------------
# Director Agent
# ---------------------------------------------------------------------------

DIRECTOR_REQUIRED_FIELDS = [
    "viewpoint_mode",
    "present_characters",
    "core_event",
    "time_anchor",
    "plot_three_elements",
    "opening_hook",
    "story_editor_brief",
    "protagonist_choice",
    "cost_or_consequence",
    "ensemble_mainline_function",
    "scene_plan",
    "ending_hook",
    "forbidden_moves",
]

DIRECTOR_SCENE_REQUIRED_FIELDS = [
    "location",
    "present_characters",
    "entry_cause",
    "goal",
    "conflict",
    "turn",
    "must_show",
    "writer_instructions",
]

STORY_EDITOR_REQUIRED_FIELDS = [
    "reader_retention_question",
    "first_300_words_hook",
    "scene_turning_points",
    "must_read_to_end_reason",
    "next_chapter_pull",
    "memorable_image",
]

def _is_blank(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}

def validate_director_plan(plan: dict) -> list[str]:
    """Return schema/contract errors for a Director plan; empty list means usable."""
    errors: list[str] = []
    if not isinstance(plan, dict):
        return ["Director plan must be a JSON object"]

    viewpoint_mode = str(plan.get("viewpoint_mode", "")).strip()
    is_ensemble = viewpoint_mode in {"群像章", "群像段落", "配角视角", "无男主章", "无男主段落"}

    for field in DIRECTOR_REQUIRED_FIELDS:
        if is_ensemble and field == "protagonist_choice":
            continue
        if _is_blank(plan.get(field)):
            errors.append(f"missing required Director field: {field}")

    story_editor = plan.get("story_editor_brief")
    if story_editor is not None and not isinstance(story_editor, dict):
        errors.append("story_editor_brief must be an object")
    elif isinstance(story_editor, dict):
        for field in STORY_EDITOR_REQUIRED_FIELDS:
            if _is_blank(story_editor.get(field)):
                errors.append(f"story_editor_brief missing {field}")
        turns = story_editor.get("scene_turning_points")
        if turns is not None and not isinstance(turns, list):
            errors.append("story_editor_brief.scene_turning_points must be a list")

    viewpoint_mode = str(plan.get("viewpoint_mode", "")).strip()
    is_ensemble = viewpoint_mode in {"群像章", "群像段落", "配角视角", "无男主章", "无男主段落"}
    present = plan.get("present_characters")
    if present is not None and not isinstance(present, list):
        errors.append("present_characters must be a list")
    elif isinstance(present, list):
        for idx, item in enumerate(present, start=1):
            if not isinstance(item, dict):
                errors.append(f"present_characters[{idx}] must be an object")
                continue
            for field in ["name", "mode", "current_state", "relationship_to_lu_ci", "knowledge_boundary"]:
                if _is_blank(item.get(field)):
                    errors.append(f"present_characters[{idx}] missing {field}")

    ensemble_function = plan.get("ensemble_mainline_function")
    if is_ensemble:
        if not isinstance(ensemble_function, dict):
            errors.append("ensemble_mainline_function must be an object for ensemble/no-protagonist plans")
        else:
            for field in ["mainline_service", "scale_or_cost_added", "why_lu_ci_absent", "handoff_to_lu_ci_or_main_plot"]:
                if _is_blank(ensemble_function.get(field)):
                    errors.append(f"ensemble_mainline_function missing {field}")
    elif _is_blank(plan.get("protagonist_choice")):
        errors.append("missing required Director field: protagonist_choice")

    scenes = plan.get("scene_plan")
    if scenes is not None and not isinstance(scenes, list):
        errors.append("scene_plan must be a list")
    elif isinstance(scenes, list):
        if len(scenes) < 2:
            errors.append("scene_plan must contain at least 2 scenes")
        for idx, scene in enumerate(scenes, start=1):
            if not isinstance(scene, dict):
                errors.append(f"scene_plan[{idx}] must be an object")
                continue
            for field in DIRECTOR_SCENE_REQUIRED_FIELDS:
                if _is_blank(scene.get(field)):
                    errors.append(f"scene_plan[{idx}] missing {field}")

    forbidden = plan.get("forbidden_moves")
    if forbidden is not None and not isinstance(forbidden, list):
        errors.append("forbidden_moves must be a list")

    return errors

def call_director(context: str, outline: str) -> DirectorResult:
    """调用 Director Agent 生成章节戏剧设计。"""
    user_prompt = f"## 上下文\n\n{context}\n\n## 章节大纲\n\n{outline}"
    print("  [director] 设计章节戏剧结构中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("director"),
        user_prompt=user_prompt,
        temperature=0.4,
        max_tokens=3000,
        json_mode=True,
    )
    try:
        data = _parse_json_response(raw)
    except ValueError:
        print("  [director] ⚠️ JSON 解析失败，重试...")
        raw = _call_llm(
            system_prompt=_load_agent_prompt("director") + "\n\n请务必输出合法 JSON。",
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=3000,
            json_mode=False,
        )
        data = _parse_json_response(raw)

    print(f"  [director] 核心事件: {data.get('core_event', '未提供')}")
    validation_errors = validate_director_plan(data)
    if validation_errors:
        raise RuntimeError("Director 输出不符合章节设计合同:\n" + "\n".join(f"- {e}" for e in validation_errors[:20]))
    return DirectorResult(plan=data, raw_json=data)


def _format_user_feedback_block(user_feedback: Optional[str]) -> str:
    """Return a current-chapter-only user feedback block for agent prompts."""
    if not user_feedback or not str(user_feedback).strip():
        return ""
    feedback = str(user_feedback).strip()
    return (
        "\n\n## 用户本章修改判定\n\n"
        f"{feedback}\n\n"
        "使用规则：这只作为当前章节的写作/评审/修订判定依据；"
        "不得把它当成长期设定、后续章节大纲或 state_db 更新内容；"
        "若它与 Director 章节设计冲突，优先指出冲突并做最小必要修订，不得擅自扩写成新主线。"
    )


def call_opening_audition(context: str, outline: str, director_plan: Optional[dict] = None) -> OpeningAuditionResult:
    """生成 3 个开头竞稿并选择最强版本，返回给 Writer 作为前三百字指令。"""
    user_prompt = f"## 上下文\n\n{context}\n\n## 章节大纲\n\n{outline}"
    if director_plan:
        user_prompt += "\n\n## Director 章节设计\n\n" + json.dumps(director_plan, ensure_ascii=False, indent=2)

    print("  [opening] 开头竞稿中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("opening_audition"),
        user_prompt=user_prompt,
        temperature=0.85,
        max_tokens=3000,
        json_mode=True,
    )
    try:
        data = _parse_json_response(raw)
    except ValueError:
        raw = _call_llm(
            system_prompt=_load_agent_prompt("opening_audition") + "\n\n请务必输出合法 JSON。",
            user_prompt=user_prompt,
            temperature=0.7,
            max_tokens=3000,
            json_mode=False,
        )
        data = _parse_json_response(raw)

    candidates = _coerce_list(data.get("candidates", []))
    selected_index = _parse_score(data.get("selected_index", 1), default=1)
    if selected_index < 1:
        selected_index = 1
    if candidates and selected_index > len(candidates):
        selected_index = len(candidates)
    selected = candidates[selected_index - 1] if candidates and isinstance(candidates[selected_index - 1], dict) else {}
    selected_text = str(selected.get("text") or data.get("selected_text") or "").strip()
    writer_instruction = str(data.get("writer_instruction") or "").strip()
    if selected_text and selected_text not in writer_instruction:
        writer_instruction = (writer_instruction + "\n\n## 选中开头候选\n" + selected_text).strip()
    if not writer_instruction:
        writer_instruction = "前三百字必须执行 Director opening_hook，并强化人物压力、反常画面和读者追问。"

    result = OpeningAuditionResult(
        selected_index=selected_index,
        selected_text=selected_text,
        writer_instruction=writer_instruction,
        raw_json=data,
    )
    print(f"  [opening] 选中候选 {selected_index}: {data.get('selected_mode', '')}")
    return result


# ---------------------------------------------------------------------------
# Writer Agent
# ---------------------------------------------------------------------------

WRITER_REVISE_SUFFIX = """

---
## 上一版正文

{previous_draft}

---
## Critic 的评审反馈

{feedback}

---
## 修订要求

请基于“上一版正文”精准修订，而不是重新抽卡写一章。
- 保留已经有效的场景、情绪和细节
- 只重写 Critic 指出的问题段落，必要时局部调整前后衔接
- 不得改变章节核心事件、主角关键选择、结尾钩子
- 不得新增大纲外重大设定
- 输出修改后的完整正文（不要加解释）
"""


def _apply_text_patches(previous_draft: str, patches: list[dict]) -> tuple[str, int]:
    """按顺序应用模型返回的精确文本替换 patch。old 必须唯一匹配。"""
    revised = previous_draft
    applied = 0
    replaced_chars = 0
    for idx, item in enumerate(patches, start=1):
        old = str(item.get("old", ""))
        new = str(item.get("new", ""))
        if not old or not new:
            raise ValueError(f"patch #{idx} 缺少 old/new")
        count = revised.count(old)
        if count != 1:
            raise ValueError(f"patch #{idx} old 匹配次数={count}，需要唯一匹配")
        replaced_chars += len(old)
        revised = revised.replace(old, new, 1)
        applied += 1

    original_len = max(len(previous_draft), 1)
    if replaced_chars / original_len > 0.35:
        raise ValueError(f"patch 修改范围过大：替换原文 {replaced_chars}/{original_len} 字，疑似变相整章重写")
    if previous_draft.lstrip().startswith("# 第") and not revised.lstrip().startswith("# 第"):
        raise ValueError("patch 后章节标题丢失")
    if len(revised.strip()) < original_len * 0.75:
        raise ValueError("patch 后正文长度异常缩短")
    return revised, applied


def call_patch_reviser(
    outline: str,
    previous_draft: str,
    feedback: str,
    director_plan: Optional[dict] = None,
    user_feedback: Optional[str] = None,
) -> PatchRevisionResult:
    """调用 Patch Reviser 生成并应用局部文本 patch；失败由调用方回退完整修订。"""
    user_prompt = f"## 章节大纲\n\n{outline}"
    if director_plan:
        user_prompt += "\n\n## Director 章节设计\n\n" + json.dumps(director_plan, ensure_ascii=False, indent=2)
    user_prompt += _format_user_feedback_block(user_feedback)
    user_prompt += f"\n\n## 上一版正文\n\n{previous_draft}\n\n## Critic 反馈\n\n{feedback}"

    print("  [patch-reviser] 生成局部修订 patch 中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("patch_reviser"),
        user_prompt=user_prompt,
        temperature=0.25,
        max_tokens=5000,
        json_mode=True,
    )
    try:
        data = _parse_json_response(raw)
    except ValueError:
        print("  [patch-reviser] ⚠️ JSON 解析失败，重试...")
        raw = _call_llm(
            system_prompt=_load_agent_prompt("patch_reviser") + "\n\n请务必输出合法 JSON。",
            user_prompt=user_prompt,
            temperature=0.1,
            max_tokens=5000,
            json_mode=False,
        )
        data = _parse_json_response(raw)

    needs_full_rewrite = bool(data.get("needs_full_rewrite"))
    patches = data.get("patches", []) or []
    if needs_full_rewrite:
        print("  [patch-reviser] 建议完整重写，回退 Writer 完整修订")
        return PatchRevisionResult(previous_draft, 0, True, data)
    if not isinstance(patches, list) or not patches:
        raise ValueError("Patch Reviser 未返回可应用 patches")
    revised, applied = _apply_text_patches(previous_draft, patches[:8])
    print(f"  [patch-reviser] 已应用 {applied} 个局部 patch，{len(revised)} 字符")
    return PatchRevisionResult(revised, applied, False, data)


def call_writer(
    context: str,
    outline: str,
    director_plan: Optional[dict] = None,
    revision_feedback: Optional[str] = None,
    previous_draft: Optional[str] = None,
    user_feedback: Optional[str] = None,
) -> WriterResult:
    """
    调用 Writer Agent 生成或修改章节。

    参数:
        context: 上下文包（build_context 的输出）
        outline: 章节大纲
        director_plan: Director 输出的章节戏剧设计
        revision_feedback: 如果是修改轮次，传入 Critic 的反馈
        previous_draft: 修改轮次必须传入上一版正文，避免重新抽卡

    返回:
        WriterResult 包含生成的正文
    """
    user_prompt = f"## 上下文\n\n{context}\n\n## 章节大纲\n\n{outline}"

    if director_plan:
        user_prompt += "\n\n## Director 章节设计（唯一执行蓝图，必须优先于上下文包和原始大纲）\n\n" + json.dumps(director_plan, ensure_ascii=False, indent=2)
        user_prompt += (
            "\n\n## Writer 权限提醒\n"
            "只把 Director 章节设计写成正文；不得自行设计核心情节、时间线、出场人物、结尾钩子或新世界规则。"
            "如果上下文包/原始大纲与 Director 冲突，按 Director 执行；如果 Director 未安排，不要补。"
        )

    user_prompt += _format_user_feedback_block(user_feedback)

    if revision_feedback:
        user_prompt += WRITER_REVISE_SUFFIX.format(
            previous_draft=previous_draft or "（缺少上一版正文；请尽量按反馈保持章节核心不变）",
            feedback=revision_feedback,
        )

    print("  [writer] 生成中..." if not revision_feedback else "  [writer] 精准修订中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("writer"),
        user_prompt=user_prompt,
        temperature=0.8 if not revision_feedback else 0.55,
        max_tokens=10000,
    )
    print(f"  [writer] 完成，{len(raw)} 字符")
    return WriterResult(text=raw)


# ---------------------------------------------------------------------------
# Critic Agent
# ---------------------------------------------------------------------------


def call_critic(outline: str, draft: str, director_plan: Optional[dict] = None, user_feedback: Optional[str] = None) -> CriticResult:
    """
    调用 Critic Agent 评审初稿。

    参数:
        outline: 章节大纲 / critic_context + 章节大纲
        draft: Writer 生成的初稿
        director_plan: Director 输出的章节戏剧设计，用于审核 Writer 是否执行方案

    返回:
        CriticResult 包含评分和反馈

    异常:
        ValueError: Critic 返回的 JSON 无法解析
    """
    user_prompt = f"## 章节大纲\n\n{outline}"
    if director_plan:
        user_prompt += "\n\n## Director 章节设计\n\n" + json.dumps(director_plan, ensure_ascii=False, indent=2)
    user_prompt += _format_user_feedback_block(user_feedback)
    user_prompt += f"\n\n## 章节草稿\n\n{draft}"

    print("  [critic] 评审中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("critic"),
        user_prompt=user_prompt,
        temperature=0.3,  # 评审需要稳定
        max_tokens=3000,
        json_mode=True,
    )

    try:
        data = _parse_json_response(raw)
    except ValueError as e:
        print(f"  [critic] ⚠️ JSON 解析失败，尝试非 JSON 模式重试")
        # 重试一次，不用 json_mode
        raw = _call_llm(
            system_prompt=_load_agent_prompt("critic") + "\n\n请务必输出合法 JSON。",
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=3000,
            json_mode=False,
        )
        data = _parse_json_response(raw)

    is_ensemble_critic = False
    if isinstance(director_plan, dict):
        is_ensemble_critic = str(director_plan.get("viewpoint_mode", "")).strip() in {"群像章", "群像段落", "配角视角", "无男主章", "无男主段落"}

    score = _parse_score(data.get("score", 0))
    breakdown = data.get("breakdown", {}) if isinstance(data.get("breakdown", {}), dict) else {}
    resonance_score = _parse_score(data.get("resonance_score", breakdown.get("resonance", score)), default=score)
    agency_score = _parse_score(data.get("protagonist_agency_score", breakdown.get("protagonist_agency", score)), default=score)
    retention_score = _parse_score(data.get("retention_score", breakdown.get("retention", score)), default=score)
    loser_score_raw = data.get("loser_consequence_score", breakdown.get("loser_consequence", None))
    loser_score = _parse_score(loser_score_raw, default=10) if loser_score_raw is not None else 10
    director_adherence_score = _parse_score(data.get("director_adherence_score", breakdown.get("director_adherence", score)), default=score)
    director_logic_score = _parse_score(data.get("director_logic_score", breakdown.get("director_logic", score)), default=score)
    unplanned_plot = _coerce_list(data.get("writer_added_unplanned_plot", []))
    red_flags = _coerce_list(data.get("red_flags", []))
    weaknesses = _coerce_list(data.get("weaknesses", []))
    actionable_feedback = _coerce_list(data.get("actionable_feedback", data.get("weaknesses", [])))

    # 个人使用优先：情感共鸣、主角主动性、败方居民后果是硬门槛，避免“技术上合格但不好看”。
    if resonance_score < 7:
        score = min(score, 7)
        red_flags.append(f"情感共鸣/追更欲不足：resonance_score={resonance_score}")
    if retention_score < 7:
        score = min(score, 7)
        red_flags.append(f"读者留存不足：retention_score={retention_score}")
    if agency_score < 6 and not is_ensemble_critic:
        score = min(score, 7)
        red_flags.append(f"Protagonist主动性不足：protagonist_agency_score={agency_score}")
    elif agency_score < 6 and is_ensemble_critic:
        # 群像/无男主章节不因Protagonist缺席自动压分；改由主线服务字段审核。
        red_flags.append(f"群像章Protagonist缺席，不按 protagonist_agency_score 压分；需看群像主线功能：{agency_score}")
    if loser_score_raw is not None and loser_score < 6:
        score = min(score, 7)
        red_flags.append(f"败方居民生活后果不足：loser_consequence_score={loser_score}")
    if director_adherence_score < 7:
        score = min(score, 7)
        red_flags.append(f"正文偏离 Director 章节设计：director_adherence_score={director_adherence_score}")
    if director_logic_score < 7:
        score = min(score, 7)
        red_flags.append(f"Director 方案逻辑需回退重做：director_logic_score={director_logic_score}")
    if unplanned_plot:
        score = min(score, 6)
        red_flags.append("Writer 擅自添加 Director 未安排情节：" + ", ".join(str(x) for x in unplanned_plot[:5]))

    # Critic 必须给可执行问题；防止“礼貌高分”直接放行。
    if not weaknesses and score >= 8:
        score = 7
        red_flags.append("Critic 未提供具体问题引用，禁止高分放行")

    # 若 Critic 明确承认关键字段缺失，也强制压分。
    required_fields = {
        "reader_care_reason": data.get("reader_care_reason"),
        "not_fair_moment": data.get("not_fair_moment"),
        "choice_cost": data.get("choice_cost"),
        "ending_hook_unresolved": data.get("ending_hook_unresolved"),
        "director_adherence": data.get("director_adherence"),
        "director_checklist": data.get("director_checklist"),
    }
    if is_ensemble_critic:
        required_fields["ensemble_mainline_function"] = data.get("ensemble_mainline_function")
    else:
        required_fields["protagonist_agency_hook"] = data.get("protagonist_agency_hook")
    retention_fields = {
        "first_300_words_hook": data.get("first_300_words_hook"),
        "mid_chapter_turn": data.get("mid_chapter_turn"),
        "must_read_to_end_reason": data.get("must_read_to_end_reason"),
        "next_chapter_pull": data.get("next_chapter_pull"),
        "memorable_image": data.get("memorable_image"),
        "skippable_paragraphs": data.get("skippable_paragraphs"),
    }
    reader_fields = {
        "reader_walkaway_point": data.get("reader_walkaway_point"),
        "reader_confusion_point": data.get("reader_confusion_point"),
        "reader_emotional_aftertaste": data.get("reader_emotional_aftertaste"),
    }
    missing = [name for name, value in required_fields.items() if _is_empty_review_value(value)]
    missing_retention = [name for name, value in retention_fields.items() if _is_empty_review_value(value)]
    missing_reader = [name for name, value in reader_fields.items() if _is_empty_review_value(value)]
    vague_retention = [
        name for name, value in retention_fields.items()
        if name != "skippable_paragraphs" and _looks_vague_review_text(value)
    ]
    vague_reader = [name for name, value in reader_fields.items() if _looks_vague_review_text(value)]
    if missing and score >= 8:
        score = 7
        red_flags.append("Critic 关键追更/主动性字段缺失：" + ", ".join(missing))
    if missing_retention and score >= 8:
        score = 7
        red_flags.append("Critic 读者留存字段缺失：" + ", ".join(missing_retention))
    if missing_reader and score >= 8:
        score = 7
        red_flags.append("Critic 读者回放字段缺失：" + ", ".join(missing_reader))
    if vague_retention or vague_reader:
        score = min(score, 7)
        vague = vague_retention + vague_reader
        red_flags.append("Critic 读者回放/留存字段过于空泛，缺少具体段落、画面、动作或代价：" + ", ".join(vague[:8]))

    skippable = _coerce_list(data.get("skippable_paragraphs", []))
    if len(skippable) >= 3:
        score = min(score, 7)
        red_flags.append("读者回放显示可跳读段落过多：" + ", ".join(str(x) for x in skippable[:3]))
    if data.get("reader_walkaway_point") and score >= 8 and not _looks_no_issue_text(data.get("reader_walkaway_point")):
        score = 7
        red_flags.append("读者回放存在明确弃读点：" + str(data.get("reader_walkaway_point"))[:120])

    result = CriticResult(
        score=score,
        passed=score >= 8,
        breakdown=breakdown,
        strengths=_coerce_list(data.get("strengths", [])),
        red_flags=red_flags,
        weaknesses=weaknesses,
        actionable_feedback=actionable_feedback,
        ai_flags=_coerce_list(data.get("ai_flags", [])),
        raw_json=data,
    )
    print(f"  [critic] 评分: {score}/10 {'✅ 通过' if result.passed else '❌ 需修改'}")
    if result.weaknesses:
        for w in result.weaknesses[:2]:
            print(f"    - {w}")
    return result


def call_reader_simulator(
    outline: str,
    draft: str,
    director_plan: Optional[dict] = None,
    user_feedback: Optional[str] = None,
) -> ReaderSimulatorResult:
    """模拟普通读者回放，专门检查追读、弃读点、兑现和理解门槛。"""
    user_prompt = f"## 章节大纲\n\n{outline}"
    if director_plan:
        user_prompt += "\n\n## Director 章节设计\n\n" + json.dumps(director_plan, ensure_ascii=False, indent=2)
    user_prompt += _format_user_feedback_block(user_feedback)
    user_prompt += f"\n\n## 章节草稿\n\n{draft}"

    print("  [reader] 普通读者模拟中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("reader_simulator"),
        user_prompt=user_prompt,
        temperature=0.25,
        max_tokens=2500,
        json_mode=True,
    )
    try:
        data = _parse_json_response(raw)
    except ValueError:
        raw = _call_llm(
            system_prompt=_load_agent_prompt("reader_simulator") + "\n\n请务必输出合法 JSON。",
            user_prompt=user_prompt,
            temperature=0.2,
            max_tokens=2500,
            json_mode=False,
        )
        data = _parse_json_response(raw)

    continue_score = _parse_score(data.get("continue_score", 0))
    payoff_score = _parse_score(data.get("payoff_score", continue_score), default=continue_score)
    confusion_score = _parse_score(data.get("confusion_score", 0), default=0)
    score = continue_score
    red_flags = _coerce_list(data.get("red_flags", []))

    if payoff_score < 7:
        score = min(score, 7)
        red_flags.append(f"本章阶段性兑现不足：payoff_score={payoff_score}")
    if confusion_score >= 7:
        score = min(score, 7)
        red_flags.append(f"读者理解门槛过高：confusion_score={confusion_score}")

    concrete_fields = {
        "first_300_words_continue": data.get("first_300_words_continue"),
        "next_chapter_pull": data.get("next_chapter_pull"),
    }
    vague = [name for name, value in concrete_fields.items() if _looks_vague_review_text(value)]
    list_fields = {
        "payoff_moments": data.get("payoff_moments"),
        "continue_reasons": data.get("continue_reasons"),
        "reader_emotion_curve": data.get("reader_emotion_curve"),
    }
    for name, value in list_fields.items():
        items = _coerce_list(value)
        if not items or all(_looks_vague_review_text(item, min_len=4) for item in items):
            vague.append(name)
    if vague:
        score = min(score, 7)
        red_flags.append("Reader Simulator 回放过于空泛，缺少具体画面/动作/代价：" + ", ".join(vague[:8]))

    drop_off = _coerce_list(data.get("drop_off_points", []))
    boring = _coerce_list(data.get("boring_segments", []))
    if len(drop_off) + len(boring) >= 3:
        score = min(score, 7)
        red_flags.append("普通读者弃读/跳读点过多：" + ", ".join(str(x) for x in (drop_off + boring)[:3]))

    result = ReaderSimulatorResult(
        score=score,
        passed=score >= 8,
        red_flags=red_flags,
        actionable_feedback=_coerce_list(data.get("actionable_feedback", [])),
        raw_json=data,
    )
    print(f"  [reader] 留存评分: {score}/10 {'✅ 通过' if result.passed else '❌ 需修改'}")
    return result


# ---------------------------------------------------------------------------
# Archivist Agent
# ---------------------------------------------------------------------------


def call_archivist(final_text: str, current_characters: dict, evidence_text: Optional[str] = None) -> ArchivistResult:
    """
    调用 Archivist Agent 提取状态变更。

    参数:
        final_text: 定稿正文（用于兼容；优先传 evidence_text 以减少输入）
        current_characters: 当前 characters.json 数据
        evidence_text: 从定稿中抽出的证据段落/摘要，避免整章输入

    返回:
        ArchivistResult 包含状态更新指令

    异常:
        ValueError: Archivist 返回的 JSON 无法解析
    """
    # 简化角色数据，只传必要信息
    chars_summary = {}
    for cid, cdata in current_characters.get("characters", {}).items():
        chars_summary[cid] = {
            "name": cdata.get("name"),
            "current_status": cdata.get("current_status"),
            "active_goals": cdata.get("active_goals"),
            "last_appeared": cdata.get("last_appeared"),
        }

    chapter_evidence = evidence_text or final_text
    user_prompt = (
        f"## 定稿章节证据\n\n{chapter_evidence}\n\n"
        f"## 当前角色状态\n\n{json.dumps(chars_summary, ensure_ascii=False, indent=2)}"
    )

    print("  [archivist] 提取状态变更中...")
    raw = _call_llm(
        system_prompt=_load_agent_prompt("archivist"),
        user_prompt=user_prompt,
        temperature=0.2,  # 档案员需要精确
        max_tokens=3000,
        json_mode=True,
    )

    try:
        data = _parse_json_response(raw)
    except ValueError:
        print("  [archivist] ⚠️ JSON 解析失败，重试...")
        raw = _call_llm(
            system_prompt=_load_agent_prompt("archivist") + "\n\n请务必输出合法 JSON。",
            user_prompt=user_prompt,
            temperature=0.1,
            max_tokens=3000,
            json_mode=False,
        )
        data = _parse_json_response(raw)

    result = ArchivistResult(
        character_updates=data.get("character_updates", {}),
        new_characters=data.get("new_characters", []),
        timeline_entry=data.get("timeline_entry"),
        foreshadowing_changes=data.get("foreshadowing_changes", []),
        combat_log=data.get("combat_log"),
        resource_changes=data.get("resource_changes"),
        raw_json=data,
    )
    print(f"  [archivist] 完成，{len(result.character_updates)} 个角色更新, "
          f"{len(result.foreshadowing_changes)} 个伏笔变更")
    return result


# ---------------------------------------------------------------------------
# 测试
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== agent_callers 模块测试 ===")
    print(f"API: {BASE_URL}")
    print(f"Model: {MODEL}")
    print(f"Key: {'已设置 ' + masked_key(API_KEY) if API_KEY else '❌ 未找到 OPENAI_API_KEY'}")

    if not API_KEY:
        print("\n已自动尝试读取：当前环境变量、项目 .env、~/.hermes/config.yaml 的当前 model.provider")
        print("如需覆盖，请在项目根目录 .env 写入：")
        print("  OPENAI_API_KEY='your-key'")
        print("  OPENAI_BASE_URL='https://api.openai.com/v1'")
        print("  NOVEL_ENGINE_MODEL='gpt-4o'")
    else:
        # 简单测试 Critic
        try:
            result = call_critic(
                outline="测试大纲：Protagonist在天空异常后等待官方解释",
                draft="# 测试\n\nProtagonist站在人群边缘，看着天上的陌生星球。他没有拍视频，只把手机塞回口袋。",
            )
            print(f"\n测试结果: {result.raw_json}")
        except Exception as e:
            print(f"测试失败: {e}")
