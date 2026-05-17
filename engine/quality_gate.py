"""quality_gate.py — 小说章节基础质量硬检查。

本模块只保留跨章节/跨项目都成立的机械检查：格式、长度、摘要混入、
高频 AI 词、术语密度、认知边界、流水账/解释堆叠等。

具体世界观、某一幕、某个角色弧线、某章旧设定的判断应交给
Director/Critic 或项目独立的 canon 文档，避免把章节级规则写进引擎造成污染。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


# ---------------------------------------------------------------------------
# 加载外部配置
# ---------------------------------------------------------------------------

def _load_quality_rules() -> dict:
    """从 canon/quality_rules.json 加载质量规则配置。"""
    config_path = Path(__file__).parent.parent / "canon" / "quality_rules.json"
    if not config_path.exists():
        # 降级为空配置，避免阻断流程
        return {
            "forbidden_words": [],
            "tech_terms": [],
            "non_tech_character_terms": [],
            "non_tech_character_markers": [],
            "passive_process_patterns": [],
            "agency_anchors": [],
            "exposition_terms": [],
            "setting_carrier_anchors": [],
            "weak_ending_patterns": [],
            "project_canon_forbidden_terms": [],
            "project_canon_required_hints": []
        }
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


_RULES = _load_quality_rules()

FORBIDDEN_WORDS = _RULES["forbidden_words"]
TECH_TERMS = _RULES["tech_terms"]
NON_TECH_CHARACTER_TERMS = _RULES["non_tech_character_terms"]
NON_TECH_CHARACTER_MARKERS = _RULES["non_tech_character_markers"]
PASSIVE_PROCESS_PATTERNS = _RULES["passive_process_patterns"]
AGENCY_ANCHORS = _RULES["agency_anchors"]
EXPOSITION_TERMS = _RULES["exposition_terms"]
SETTING_CARRIER_ANCHORS = _RULES["setting_carrier_anchors"]
WEAK_ENDING_PATTERNS = _RULES["weak_ending_patterns"]
PROJECT_CANON_FORBIDDEN_TERMS = _RULES["project_canon_forbidden_terms"]
PROJECT_CANON_REQUIRED_HINTS = _RULES["project_canon_required_hints"]


@dataclass
class QualityIssue:
    severity: str  # error | warning
    code: str
    message: str

    @property
    def level(self) -> str:
        """Backward-compatible alias used by older tests/scripts."""
        return self.severity


def _line_no(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def has_errors(issues: list[QualityIssue]) -> bool:
    return any(i.severity == "error" for i in issues)


def _body_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text.strip()))


def _has_any(text: str, terms: list[str]) -> bool:
    return any(term in text for term in terms)


def check_chapter_text(
    text: str,
    elapsed_days_since_anomaly: int | None = None,
    phase: str | None = None,
    first_act_strict: bool | None = None,
) -> list[QualityIssue]:
    """检查单章正文。

    后三个参数保留为兼容旧调用；通用质量门不再根据特定故事阶段判定 canon。
    特定世界观/章节残留应由 Critic 对照 Director 与项目 canon 审核。
    """
    del elapsed_days_since_anomaly, phase, first_act_strict

    issues: list[QualityIssue] = []
    stripped = text.strip()

    for term in PROJECT_CANON_FORBIDDEN_TERMS:
        idx = text.find(term)
        if idx >= 0:
            issues.append(QualityIssue("error", "PROJECT_CANON_FORBIDDEN_RESIDUE", f"第一卷废弃/污染设定 `{term}` 出现在第 {_line_no(text, idx)} 行"))

    if ("Dawn计划" in text or "官方" in text or "联合国" in text) and not any(h in text for h in PROJECT_CANON_REQUIRED_HINTS):
        issues.append(QualityIssue("warning", "PROJECT_CANON_ORG_AMBIGUITY", "地球侧宏观组织疑似使用旧口径；当前 canon 应优先使用虚构的地球联合应急署/Dawn前线"))

    if not stripped.startswith("# 第"):
        issues.append(QualityIssue("error", "MISSING_CHAPTER_TITLE", "正文必须以 `# 第X章 标题` 开头"))

    body_len = _body_len(stripped)
    if body_len < 1800:
        issues.append(QualityIssue("error", "CHAPTER_TOO_SHORT", f"正文有效长度过短：{body_len} 字，疑似未完整成章"))
    elif body_len < 2800:
        issues.append(QualityIssue("warning", "CHAPTER_SHORT", f"正文有效长度偏短：{body_len} 字，建议 3000-5000 字"))

    summary_markers = ["# Ch.", "— 章节摘要", "## 摘要", "## 关键事件", "## 出场角色"]
    if any(marker in text[:800] for marker in summary_markers):
        issues.append(QualityIssue("error", "SUMMARY_MARKER_IN_BODY", "正文开头疑似混入章节摘要格式"))

    for word in FORBIDDEN_WORDS:
        idx = text.find(word)
        if idx >= 0:
            issues.append(QualityIssue("error", "FORBIDDEN_WORD", f"禁用词 `{word}` 出现在第 {_line_no(text, idx)} 行"))

    english_words = re.findall(r"[A-Za-z]{3,}", text)
    if len(english_words) > 20:
        issues.append(QualityIssue("warning", "ENGLISH_DENSITY", f"英文词数量偏高：{len(english_words)} 个"))

    term_hits = []
    for term in TECH_TERMS:
        count = text.count(term)
        if count:
            term_hits.extend([term] * count)
    if len(term_hits) > 12:
        issues.append(QualityIssue("warning", "TECH_TERM_DENSITY", f"专业词密度偏高：{len(term_hits)} 次；示例：{', '.join(sorted(set(term_hits))[:8])}"))

    lines = text.splitlines()
    for start in range(0, max(0, len(lines) - 11)):
        window = "\n".join(lines[start:start + 12])
        hits = sum(window.count(term) for term in TECH_TERMS)
        if hits >= 8:
            issues.append(QualityIssue("warning", "TECH_BLOCK", f"第 {start + 1}-{start + 12} 行专业词连续堆叠：{hits} 次"))
            break

    # 粗略检查非专业角色附近出现明显技术词。具体人物身份仍交给 Critic 判断。
    for marker in NON_TECH_CHARACTER_MARKERS:
        for m in re.finditer(re.escape(marker), text):
            window = text[max(0, m.start() - 120):m.end() + 240]
            bad = [term for term in NON_TECH_CHARACTER_TERMS if term in window]
            if bad:
                issues.append(QualityIssue("error", "CHARACTER_KNOWLEDGE_MISMATCH", f"非专业亲友/普通人相关段落出现疑似认知越界术语：{', '.join(bad)}"))
                return issues

    # 通用被动流程提醒：不绑定角色名，只提示“被流程推着走”的风险。
    passive_hits = [pat for pat in PASSIVE_PROCESS_PATTERNS if pat in text]
    agency_hits = [anchor for anchor in AGENCY_ANCHORS if anchor in text]
    if len(passive_hits) >= 3 and not agency_hits:
        issues.append(QualityIssue("warning", "PASSIVE_PROTAGONIST_OR_SCENE", "正文多次出现被动流程词：" + ", ".join(passive_hits[:8]) + "；检查主角是否缺少主动选择/反抗/代价"))

    # 设定说明风险：只提示“缺少载体”，不判断具体世界观正确性。
    if _has_any(text, EXPOSITION_TERMS) and not _has_any(text, SETTING_CARRIER_ANCHORS):
        issues.append(QualityIssue("warning", "MISSING_SETTING_CARRIER", "正文包含较多规则/制度/项目/机制类表达，检查设定是否挂载到物件、损失、误会、麻烦或身体动作上"))

    # 开头风险：只看是否像背景说明，不强制某种关系钩子。
    opening_sample = "\n".join([line for line in text.splitlines() if line.strip()][1:18])
    if len(opening_sample) > 300:
        narrative_verbs = ["推", "拉", "跑", "砸", "喊", "问", "停", "摔", "抓", "按", "拧", "敲", "挤", "退", "哭", "笑", "骂"]
        if sum(opening_sample.count(t) for t in EXPOSITION_TERMS) >= 4 and not _has_any(opening_sample, narrative_verbs):
            issues.append(QualityIssue("warning", "OPENING_EXPOSITION_RISK", "开头疑似规则/背景先行，缺少动作、冲突或具体画面"))

    if _has_any(text[-600:], WEAK_ENDING_PATTERNS):
        issues.append(QualityIssue("warning", "WEAK_CLOSED_ENDING", "章末疑似收束过稳；检查是否留下未解决问题、代价或下一章拉力"))

    return issues


def check_repo_layout(repo_root: Path) -> list[QualityIssue]:
    """检查仓库目录约定。"""
    issues: list[QualityIssue] = []
    chapters_dir = repo_root / "chapters"
    if chapters_dir.exists():
        mixed = sorted(p.name for p in chapters_dir.glob("*summary*"))
        if mixed:
            issues.append(QualityIssue("warning", "SUMMARY_IN_CHAPTERS", "chapters/ 中混入摘要文件：" + ", ".join(mixed[:10])))
    return issues


def format_issues(issues: list[QualityIssue]) -> str:
    if not issues:
        return "质量硬检查通过"
    return "\n".join(f"[{i.severity.upper()}] {i.code}: {i.message}" for i in issues)
