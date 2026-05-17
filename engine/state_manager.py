"""
state_manager.py — 状态管理与动态上下文组装

职责：
  1. 读写 state_db/ 下的 JSON 文件
  2. build_context(): 根据大纲动态组装 ≤8k token 上下文包
"""

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional



# ---------------------------------------------------------------------------
# 上下文污染检测
# ---------------------------------------------------------------------------

# 通用污染检测只保留“明显像工程/元数据/调试痕迹”的词。
# 具体某章旧设定、某条废弃剧情、某个角色禁区不要写进引擎；应放在
# 项目 canon/outline 或 Critic 对照 Director 的审核里，避免引擎自身污染后文。
CONTEXT_POLLUTION_PATTERNS = [
    "git log", "GitHub仓库", "README", "SHA256", "buffer overflow", "Traceback",
    "import ", "def ", "class ", "pytest", "RuntimeError", "TODO:", "FIXME:",
]

NEGATION_MARKERS = ["不", "不得", "不要", "不能", "禁止", "不是", "没有", "无", "旧", "废弃", "改为", "不再", "避免"]


def _line_has_negation_context(line: str, term: str) -> bool:
    idx = line.find(term)
    if idx < 0:
        return False
    window = line[max(0, idx - 24): idx + len(term) + 24]
    return any(marker in window for marker in NEGATION_MARKERS)


def find_context_pollution(text: str) -> list[str]:
    """返回疑似把代码/元数据/调试痕迹喂进故事上下文的命中。"""
    hits: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for term in CONTEXT_POLLUTION_PATTERNS:
            if term in line and not _line_has_negation_context(line, term):
                hits.append(f"{term}@{lineno}: {line[:120]}")
    return hits


def find_stale_context_residue(text: str) -> list[str]:
    """Backward-compatible alias. Prefer find_context_pollution()."""
    return find_context_pollution(text)


def assert_clean_context(context: str, target: str = "unknown") -> None:
    hits = find_context_pollution(context)
    if hits:
        sample = "；".join(hits[:8])
        raise RuntimeError(f"上下文污染检测失败({target})：{sample}")

# ---------------------------------------------------------------------------
# 路径常量
# ---------------------------------------------------------------------------

STATE_DB_DIR = Path(__file__).parent.parent / "state_db"
CHARACTERS_FILE = STATE_DB_DIR / "characters.json"
WORLD_LORE_FILE = STATE_DB_DIR / "world_lore.json"
PLOT_TIMELINE_FILE = STATE_DB_DIR / "plot_timeline.json"


# ---------------------------------------------------------------------------
# JSON 读写
# ---------------------------------------------------------------------------

@lru_cache(maxsize=32)
def load_json(filepath: Path) -> dict:
    """读取 JSON 文件，返回 dict。文件不存在则返回空 dict。
    
    使用 LRU 缓存避免同一文件被重复读取。
    注意：filepath 必须是 Path 对象（可哈希）。
    """
    if not filepath.exists():
        return {}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"JSON 解析失败: {filepath} — {e}")


def save_json(filepath: Path, data: dict) -> None:
    """写入 JSON 文件，自动创建目录。写入后清除该文件的缓存。"""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  [state] 已写入 {filepath.name} ({filepath.stat().st_size} bytes)")
    # 清除缓存，确保下次读取到最新数据
    load_json.cache_clear()


def load_characters() -> dict:
    return load_json(CHARACTERS_FILE)


def load_world_lore() -> dict:
    return load_json(WORLD_LORE_FILE)


def load_plot_timeline() -> dict:
    return load_json(PLOT_TIMELINE_FILE)


def save_characters(data: dict) -> None:
    save_json(CHARACTERS_FILE, data)


def save_world_lore(data: dict) -> None:
    save_json(WORLD_LORE_FILE, data)


def save_plot_timeline(data: dict) -> None:
    save_json(PLOT_TIMELINE_FILE, data)


# ---------------------------------------------------------------------------
# 实体提取：从大纲文本中识别角色名和地点
# ---------------------------------------------------------------------------

def _extract_entities(outline: str, characters_data: dict) -> tuple[list[str], list[str]]:
    """
    从大纲文本中提取出场角色 ID 和地点关键词。

    匹配逻辑：
      - 遍历 characters.json 中每个角色的 id 和 name
      - 如果大纲文本中包含该 name 或 id → 标记为出场角色
      - 地点：从大纲的 "在哪" 字段提取
    """
    chars = characters_data.get("characters", {})
    present_char_ids: list[str] = []
    mentioned_names: list[str] = []

    outline_lower = outline.lower()

    for char_id, char_info in chars.items():
        char_name = char_info.get("name", "")
        # 匹配 name（中文名）或 id（英文 id）
        if char_name and char_name in outline:
            present_char_ids.append(char_id)
            mentioned_names.append(char_name)
        elif char_id in outline_lower:
            present_char_ids.append(char_id)
            mentioned_names.append(char_id)

    # 提取地点：找 "在哪" 或 "位置" 后面的内容
    locations: list[str] = []
    loc_match = re.search(r"(?:在哪|位置|地点)[：:]\s*(.+?)(?:\n|$)", outline)
    if loc_match:
        locations.append(loc_match.group(1).strip())

    # 如果没有匹配到任何角色，默认包含主角
    if not present_char_ids:
        for char_id, char_info in chars.items():
            if char_info.get("role") == "主角":
                present_char_ids.append(char_id)
                mentioned_names.append(char_info.get("name", char_id))
                break

    return present_char_ids, locations


# ---------------------------------------------------------------------------
# 角色卡片格式化
# ---------------------------------------------------------------------------

def _format_character_card(char_id: str, char_data: dict, include_secrets: bool = True) -> str:
    """将单个角色数据格式化为紧凑的文本卡片。

    Writer 不接收 hidden_secrets，避免把未来设定/禁区词写进正文；
    Director/Critic 可接收用于设计和审核。
    """
    lines = [f"### {char_data.get('name', char_id)}"]

    # 基础信息
    status = char_data.get("current_status", {})
    status_parts = []
    if status.get("health"):
        status_parts.append(f"健康:{status['health']}")
    if status.get("location"):
        status_parts.append(f"位置:{status['location']}")
    if status.get("mood"):
        status_parts.append(f"情绪:{status['mood']}")
    if status_parts:
        lines.append("状态: " + " | ".join(status_parts))

    # 装备
    equipment = status.get("equipment", [])
    if equipment:
        lines.append("装备: " + ", ".join(equipment))

    # 目标
    goals = char_data.get("active_goals", [])
    if goals:
        lines.append("目标: " + " / ".join(goals))

    # 性格（仅主角和重要角色）
    personality = char_data.get("personality")
    if personality:
        lines.append(f"性格: {personality}")

    # 技能
    skills = char_data.get("skills", {})
    if skills:
        skill_str = ", ".join(f"{k}({v})" for k, v in skills.items())
        lines.append(f"技能: {skill_str}")

    # 秘密（Writer 不接收，避免剧透/旧禁区词泄漏进正文）
    secrets = char_data.get("hidden_secrets", [])
    if include_secrets and secrets:
        lines.append("秘密: " + " / ".join(secrets))

    # 与出场角色的关系
    relationships = char_data.get("relationships", {})
    if relationships:
        rel_strs = []
        for rel_id, rel_info in relationships.items():
            rel_type = rel_info.get("type", "")
            note = rel_info.get("note", "")
            rel_strs.append(f"{rel_id}({rel_type}:{note})" if note else f"{rel_id}({rel_type})")
        lines.append("关系: " + ", ".join(rel_strs))

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 世界规则过滤
# ---------------------------------------------------------------------------

def _filter_world_rules(locations: list[str], world_lore: dict) -> str:
    """根据地点关键词，提取相关的世界规则子集。"""
    lines = []

    # 基础设定（总是包含）
    setting = world_lore.get("setting", {})
    if setting:
        lines.append(f"时间: {setting.get('start_date', '未知')}")
        lines.append(f"视角: {setting.get('perspective', '未知')}")

    # 屏障规则（总是包含，因为是核心机制）
    barrier = world_lore.get("barrier", {})
    if barrier:
        props = barrier.get("properties", {})
        lines.append(f"屏障: {props.get('transparency', '')}")
        lines.append(f"物理性质: {props.get('physical', '')}")
        lines.append(f"信号: {props.get('signal', '')}")
        if props.get("adapter_logic"):
            lines.append(f"适配逻辑: {props.get('adapter_logic')}")
        if barrier.get("contact_point"):
            lines.append(f"接触点: {barrier.get('contact_point')}")
        if props.get("top_match"):
            lines.append(f"匹配: {props.get('top_match', {}).get('name', '')} "
                         f"({props.get('top_match', {}).get('match_rate', 0)*100}%)")

    # 当前活跃世界（新版 world_lore 结构）
    active_realm = world_lore.get("active_realm", {})
    if active_realm:
        lines.append(
            f"当前活跃世界: {active_realm.get('world_name', active_realm.get('world_id', '未知'))} "
            f"({active_realm.get('world_type', '')}, {active_realm.get('power_level', '')})"
        )
        dynamic = active_realm.get("current_power_dynamic", {})
        if dynamic:
            lines.append(
                "力量对比: "
                f"{dynamic.get('summary', '')}; 平衡={dynamic.get('balance', '')}; 风险={dynamic.get('risk_factor', '')}"
            )
        threats = active_realm.get("key_threats", [])
        if threats:
            lines.append("活跃威胁: " + ", ".join(
                f"{t.get('name', '')}(level {t.get('level', '?')})" for t in threats if isinstance(t, dict)
            ))

    # 竞争/观测者规则
    competition = world_lore.get("competition", {})
    if competition:
        lines.append(f"竞争机制: {competition.get('mechanism', '')}")
        if competition.get("note"):
            lines.append(f"竞争注记: {competition.get('note')}")
    observer = world_lore.get("observer", {})
    if observer:
        lines.append(f"观测者: {observer.get('nature', '')}; 规则={observer.get('rule', '')}; 动机={observer.get('motive', '')}")

    # 时间规则
    time_rules = world_lore.get("time_rules", {})
    if time_rules:
        lines.append(f"时间比例: {time_rules.get('earth_to_alien_ratio', '')}")

    # 世界列表 — 兼容旧结构，只提取当前相关的世界
    worlds = world_lore.get("worlds", [])
    for world in worlds:
        world_name = world.get("name", "")
        # 如果地点中提到了这个世界，或者世界状态是 active
        if world.get("status") == "active" or any(world_name in loc for loc in locations):
            features = ", ".join(world.get("features", []))
            lines.append(f"世界·{world_name}: {world.get('type', '')} — {features}")

    # sky barrier基地（总是包含，前期相关）
    dome = world_lore.get("dome_base", {})
    if dome:
        lines.append(f"sky barrier: {dome.get('location', '')}, {dome.get('personnel', '')}")

    spaceship = world_lore.get("spaceship", {})
    if spaceship:
        lines.append(
            f"Dawn号: {spaceship.get('origin', '')}; 容量={spaceship.get('capacity', '')}; "
            f"注意={spaceship.get('note', '')}"
        )

    resource_rules = world_lore.get("resource_layer_rules", {})
    if resource_rules:
        lines.append(f"资源层规则: {resource_rules.get('summary', '')}")
        if resource_rules.get("story_rule"):
            lines.append(f"资源层呈现: {resource_rules.get('story_rule')}")

    writing_canon = world_lore.get("writing_canon", {})
    if writing_canon:
        for key, value in writing_canon.items():
            lines.append(f"写作规范·{key}: {value}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 伏笔格式化
# ---------------------------------------------------------------------------

def _format_foreshadowing(plot_timeline: dict) -> str:
    """提取 status=open 的伏笔。"""
    foreshadows = plot_timeline.get("foreshadowing", [])
    open_items = [f for f in foreshadows if f.get("status") == "open"]
    if not open_items:
        return "（无开放伏笔）"
    lines = []
    for item in open_items:
        lines.append(f"- [{item['id']}] {item['content']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 最近章节摘要格式化
# ---------------------------------------------------------------------------

def _format_recent_chapters(plot_timeline: dict, limit: Optional[int] = None) -> str:
    """格式化最近 N 章摘要。"""
    chapters = plot_timeline.get("recent_chapters", [])
    if limit is not None:
        chapters = chapters[-limit:]
    if not chapters:
        return "（这是第一章，无前情）"
    lines = []
    for ch in chapters:
        ch_num = ch.get("chapter", "?")
        title = ch.get("title", "")
        synopsis = ch.get("synopsis", "")
        events = ", ".join(ch.get("key_events", []))
        lines.append(f"Ch.{ch_num} {title}: {synopsis}")
        if events:
            lines.append(f"  关键事件: {events}")
    return "\n".join(lines)


def _format_serial_editor_rhythm_radar(plot_timeline: dict, limit: int = 3) -> str:
    """给 Director 的连载主编雷达：提醒最近几章的节奏重复风险。

    这是设计层信号，不给 Writer，避免 Writer 越权重构剧情。
    """
    chapters = plot_timeline.get("recent_chapters", [])[-limit:]
    lines = [
        "最近章节节奏（供 Director 设计本章差异化使用）:",
    ]

    if not chapters:
        lines.append("- 无最近章节；本章必须建立清晰的第一钩子、人物可爱点和未解决问题。")
    else:
        for ch in chapters:
            ch_num = ch.get("chapter", "?")
            title = ch.get("title") or "未命名"
            synopsis = ch.get("synopsis") or "无摘要"
            key_events = ch.get("key_events") or []
            event_hint = "；".join(str(e) for e in key_events[:3]) if key_events else "无关键事件记录"
            lines.append(f"- Ch.{ch_num}《{title}》: {synopsis} | 事件: {event_hint}")

    lines.extend([
        "连续章节风险:",
        "- Director 必须避免重复上一章的开场、冲突模式和章末钩子。",
        "- 如果最近章节都是观测/查资料，本章必须加入现场行动、关系压力、代价或不可逆选择。",
        "- 如果最近章节都是被动接收信息，本章必须让Protagonist主动判断、犯错、拒绝或承担后果。",
        "- 本章 story_editor_brief 要明确：这一章相比上一章新增了什么问题、画面、情绪后遗症和下一章拉力。",
    ])
    return "\n".join(lines)


def _format_all_character_status(characters_data: dict) -> str:
    """Archivist 用：紧凑列出所有角色当前状态，避免整份 characters.json。"""
    lines = []
    for cid, cdata in characters_data.get("characters", {}).items():
        status = cdata.get("current_status", {})
        parts = [cdata.get("name", cid)]
        if status.get("location"):
            parts.append(f"位置:{status['location']}")
        if status.get("health"):
            parts.append(f"健康:{status['health']}")
        if status.get("mood"):
            parts.append(f"情绪:{status['mood']}")
        if cdata.get("active_goals"):
            parts.append("目标:" + "/".join(cdata.get("active_goals", [])[:3]))
        if cdata.get("last_appeared"):
            parts.append(f"上次:{cdata['last_appeared']}")
        lines.append(f"- {cid}: " + " | ".join(parts))
    return "\n".join(lines) or "（无角色数据）"


# ---------------------------------------------------------------------------
# 核心：build_context
# ---------------------------------------------------------------------------

@lru_cache(maxsize=16)
def build_context(outline: str, target: str = "writer") -> str:
    """
    根据大纲文本和目标 Agent，动态组装上下文包。

    流程：
      1. 加载三个 JSON
      2. 从大纲中提取出场角色和地点
      3. 过滤并格式化各模块
      4. 拼装成最终 context string

    参数:
        outline: 章节大纲文本（节拍描述）
        target: writer/director/critic/archivist，不同 Agent 获得不同粒度上下文

    返回:
        组装好的上下文字符串
        
    注意:
        使用 LRU 缓存避免同一章节重复构建上下文。
        同一章节会调用 4 次（Director/Writer/Critic/Archivist），缓存可显著提升性能。
    """
    # 加载数据
    characters_data = load_characters()
    world_lore = load_world_lore()
    plot_timeline = load_plot_timeline()

    # 提取实体
    char_ids, locations = _extract_entities(outline, characters_data)

    target = (target or "writer").lower()
    if target not in {"writer", "director", "critic", "archivist"}:
        raise ValueError(f"未知 context target: {target}")

    # 组装各模块。按 Agent 裁剪，避免把同一大包塞给所有 Agent。
    sections = []
    chars = characters_data.get("characters", {})

    if target in {"writer", "director"}:
        if target == "writer":
            sections.append("## WRITER CONTEXT — 执行用，只写正文，不重新设计剧情")
            sections.append(
                "注意: Writer 必须执行 Director 章节设计。下列故事状态只用于保持语气、角色和连续性；"
                "不得据此自行新增核心情节、时间线、出场人物、候选名单、私人追逐线、新组织或结尾钩子。"
            )
        else:
            sections.append("## DIRECTOR CONTEXT — 章节设计用")
            sections.append(
                "注意: Director 必须读取本章出场人物、人物当前状态/身份/关系、故事时间线、地点、开放伏笔和章节大纲，"
                "把粗大纲细化为 Writer 可直接执行的具体场景方案。"
            )
        sections.append("## STORY STATE")
        sections.append(f"当前位置: {plot_timeline.get('current_location', '未知')}")
        story_clock = plot_timeline.get("story_clock") or {}
        if story_clock:
            sections.append("\n## STORY CLOCK")
            sections.append(
                "\n".join([
                    f"当前时间锚: {story_clock.get('current_date_label', '未知')}",
                    f"距首次天空异常: {story_clock.get('elapsed_days_since_anomaly', '未知')} 天",
                    f"当前阶段: {story_clock.get('phase', '未知')}",
                    f"上次时间跳跃: {story_clock.get('last_time_jump', '无')}",
                    f"公众反应: {story_clock.get('public_reaction', '未知')}",
                    f"机构反应: {story_clock.get('institutional_reaction', '未知')}",
                    f"下一阶段门槛: {story_clock.get('next_phase_gate', '未知')}",
                ])
            )
        sections.append(f"\n全局摘要:\n{plot_timeline.get('global_synopsis', '无')}")
        sections.append(f"\n最近章节:\n{_format_recent_chapters(plot_timeline)}")
        if target == "director":
            sections.append("\n## SERIAL EDITOR RHYTHM RADAR")
            sections.append(_format_serial_editor_rhythm_radar(plot_timeline))

        if char_ids:
            sections.append("\n## CHARACTER CARDS")
            for cid in char_ids:
                if cid in chars:
                    sections.append(_format_character_card(cid, chars[cid], include_secrets=(target != "writer")))

        sections.append("\n## WORLD RULES")
        sections.append(_filter_world_rules(locations, world_lore))

        sections.append("\n## ACTIVE FORESHADOWING")
        sections.append(_format_foreshadowing(plot_timeline))

    elif target == "critic":
        sections.append("## REVIEW CONTEXT")
        sections.append(f"全局摘要: {plot_timeline.get('global_synopsis', '无')}")
        story_clock = plot_timeline.get("story_clock") or {}
        if story_clock:
            sections.append("\n## STORY CLOCK")
            sections.append(
                "\n".join([
                    f"当前时间锚: {story_clock.get('current_date_label', '未知')}",
                    f"距首次天空异常: {story_clock.get('elapsed_days_since_anomaly', '未知')} 天",
                    f"当前阶段: {story_clock.get('phase', '未知')}",
                    f"上次时间跳跃: {story_clock.get('last_time_jump', '无')}",
                    f"公众反应: {story_clock.get('public_reaction', '未知')}",
                    f"机构反应: {story_clock.get('institutional_reaction', '未知')}",
                    f"下一阶段门槛: {story_clock.get('next_phase_gate', '未知')}",
                ])
            )
        sections.append(f"最近章节:\n{_format_recent_chapters(plot_timeline, limit=2)}")
        sections.append("\n## HARD CONSTRAINTS")
        sections.append(_filter_world_rules(locations, world_lore))
        sections.append("\n## RELEVANT CHARACTER STATUS")
        for cid in char_ids:
            if cid in chars:
                sections.append(_format_character_card(cid, chars[cid]))

    elif target == "archivist":
        sections.append("## CURRENT STATE SNAPSHOT")
        sections.append(f"当前章节: {plot_timeline.get('current_chapter', 0)}")
        sections.append(f"当前位置: {plot_timeline.get('current_location', '未知')}")
        sections.append("\n## CHARACTER STATUS SUMMARY")
        sections.append(_format_all_character_status(characters_data))
        sections.append("\n## ACTIVE FORESHADOWING")
        sections.append(_format_foreshadowing(plot_timeline))

    sections.append("\n## CHAPTER OUTLINE")
    sections.append(outline)

    context = "\n".join(sections)
    assert_clean_context(context, target=target)

    # Token 粗略检查（1 中文字 ≈ 2 tokens）
    char_count = len(context)
    estimated_tokens = char_count * 1.5  # 粗略估计
    if estimated_tokens > 8000:
        print(f"  [context:{target}] ⚠️ 上下文约 {int(estimated_tokens)} tokens，超过 8k 限制")
    else:
        print(f"  [context:{target}] 上下文约 {int(estimated_tokens)} tokens，{char_count} 字符")

    return context


# ---------------------------------------------------------------------------
# Archivist 调用：应用状态更新
# ---------------------------------------------------------------------------

def apply_state_updates(updates: dict) -> None:
    """
    将 Archivist 输出的 JSON 更新应用到 state_db。

    参数:
        updates: Archivist 输出的 JSON dict，格式见 agents/archivist.md
    """
    # 更新 characters.json
    char_updates = updates.get("character_updates", {})
    new_characters = updates.get("new_characters", [])
    if char_updates or new_characters:
        characters_data = load_characters()
        chars = characters_data.get("characters", {})

        for item in new_characters:
            if not isinstance(item, dict):
                continue
            char_id = item.get("id")
            if not char_id:
                print("  [state] ⚠️ new_characters 中有条目缺少 id，已跳过")
                continue
            if char_id in chars:
                print(f"  [state] ⚠️ 新角色 {char_id} 已存在，跳过新增，仅保留后续 character_updates")
                continue
            char_data = {k: v for k, v in item.items() if k != "id"}
            char_data.setdefault("name", char_id)
            char_data.setdefault("role", "配角")
            chars[char_id] = char_data

        for char_id, changes in char_updates.items():
            if char_id in chars:
                # 深度合并 current_status
                if "current_status" in changes:
                    chars[char_id].setdefault("current_status", {}).update(changes["current_status"])
                # 替换 active_goals
                if "active_goals" in changes:
                    chars[char_id]["active_goals"] = changes["active_goals"]
                # 合并 relationships
                if "relationships" in changes:
                    chars[char_id].setdefault("relationships", {}).update(changes["relationships"])
                # 替换 hidden_secrets
                if "hidden_secrets" in changes:
                    chars[char_id]["hidden_secrets"] = changes["hidden_secrets"]
                # 更新 last_appeared
                if "last_appeared" in changes:
                    chars[char_id]["last_appeared"] = changes["last_appeared"]
                # 更新 arc_stage
                if "arc_stage" in changes:
                    chars[char_id]["arc_stage"] = changes["arc_stage"]
            else:
                # 新角色
                chars[char_id] = changes
        characters_data["characters"] = chars
        save_characters(characters_data)

    # 更新 plot_timeline.json
    timeline_entry = updates.get("timeline_entry")
    if timeline_entry:
        plot_data = load_plot_timeline()
        # 添加到 recent_chapters（保留最近 3 章）
        recent = plot_data.get("recent_chapters", [])
        recent.append(timeline_entry)
        if len(recent) > 3:
            recent = recent[-3:]
        plot_data["recent_chapters"] = recent
        # 更新 current_chapter
        plot_data["current_chapter"] = timeline_entry.get("chapter", plot_data.get("current_chapter", 0))
        # 更新 current_location
        if "current_location" in updates:
            plot_data["current_location"] = updates["current_location"]
        # 更新 story_clock：只合并 Archivist 明确提取出的时间证据，避免凭空推进日历。
        story_clock_update = updates.get("story_clock_update")
        if isinstance(story_clock_update, dict) and story_clock_update:
            clock = plot_data.setdefault("story_clock", {})
            clock.update({k: v for k, v in story_clock_update.items() if v is not None})
        save_plot_timeline(plot_data)

    # 更新伏笔
    foreshadow_changes = updates.get("foreshadowing_changes", [])
    if foreshadow_changes:
        plot_data = load_plot_timeline()
        foreshadows = plot_data.get("foreshadowing", [])
        for change in foreshadow_changes:
            action = change.get("action")
            if action == "new":
                foreshadows.append({
                    "id": change["id"],
                    "content": change["content"],
                    "planted_at": f"ch{updates.get('timeline_entry', {}).get('chapter', '???'):03d}",
                    "status": "open"
                })
            elif action == "advance":
                for f in foreshadows:
                    if f["id"] == change["id"]:
                        f["note"] = change.get("note", "")
            elif action == "close":
                for f in foreshadows:
                    if f["id"] == change["id"]:
                        f["status"] = "closed"
        plot_data["foreshadowing"] = foreshadows
        save_plot_timeline(plot_data)

    # 追加战斗日志
    combat_log = updates.get("combat_log")
    if combat_log:
        plot_data = load_plot_timeline()
        plot_data.setdefault("combat_logs", []).append(combat_log)
        save_plot_timeline(plot_data)

    # 追加资源变更记录
    resource_changes = updates.get("resource_changes")
    if resource_changes:
        plot_data = load_plot_timeline()
        chapter_num = updates.get("timeline_entry", {}).get("chapter", 0)
        change_record = {"chapter": chapter_num, "changes": resource_changes}
        plot_data.setdefault("resource_log", []).append(change_record)
        save_plot_timeline(plot_data)

    print("  [state] 状态更新完成")
    
    # 清除 build_context 缓存，确保下一章读到最新状态
    build_context.cache_clear()


# ---------------------------------------------------------------------------
# 测试入口
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # 测试 build_context
    test_outline = """
    节拍 B2：等待解释
    - 发生什么：Protagonist在城市异常后等待官方解释，继续处理通信维修
    - 谁：Protagonist
    - 在哪：城市街区/出租屋附近
    - 冲突：全球天空异常带来的公共恐慌与信息不足
    - 情绪：不安→克制
    """
    ctx = build_context(test_outline)
    print("\n" + "=" * 60)
    print(ctx)
