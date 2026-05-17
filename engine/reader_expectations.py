"""reader_expectations.py — 读者期待账本。

这个模块记录的不是世界事实，而是读者心理账：哪些问题仍在吊着，哪些
期待已经兑现，哪些段落可能造成弃读。它用于给 Director/Writer/Critic
补充“追读连续性”，避免长篇只维护事实连续性却丢掉商业阅读动力。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).parent.parent
STATE_DIR = REPO_ROOT / "state_db"
READER_EXPECTATIONS_FILE = STATE_DIR / "reader_expectations.json"


def _coerce_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def default_reader_expectations() -> dict:
    return {
        "open_loops": [],
        "recent_payoffs": [],
        "reader_risks": [],
    }


def load_reader_expectations() -> dict:
    if not READER_EXPECTATIONS_FILE.exists():
        return default_reader_expectations()
    try:
        data = json.loads(READER_EXPECTATIONS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default_reader_expectations()
    if not isinstance(data, dict):
        return default_reader_expectations()
    base = default_reader_expectations()
    base.update(data)
    return base


def save_reader_expectations(data: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    READER_EXPECTATIONS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _loop_id(chapter_number: int, index: int) -> str:
    return f"ch{chapter_number:03d}-loop-{index}"


def _make_loop(question: str, chapter_number: int, urgency: int = 7) -> dict:
    return {
        "id": _loop_id(chapter_number, abs(hash(question)) % 10000),
        "question": question.strip(),
        "source_chapter": chapter_number,
        "urgency": max(1, min(10, int(urgency))),
        "status": "open",
    }


def update_reader_expectations(
    ledger: dict,
    chapter_number: int,
    director_plan: dict | None,
    reader_report: dict | None,
) -> dict:
    """Update reader-facing expectation ledger after a chapter draft.

    Keeps the ledger compact: at most 8 open loops, 12 recent payoffs, 8 risks.
    """
    updated = default_reader_expectations()
    updated.update(ledger or {})
    reader_report = reader_report or {}
    director_plan = director_plan or {}

    open_loops = [loop for loop in _coerce_list(updated.get("open_loops")) if isinstance(loop, dict)]
    recent_payoffs = [p for p in _coerce_list(updated.get("recent_payoffs")) if isinstance(p, dict)]
    reader_risks = [r for r in _coerce_list(updated.get("reader_risks")) if isinstance(r, dict)]

    for moment in _coerce_list(reader_report.get("payoff_moments")):
        if not moment:
            continue
        recent_payoffs.append({"chapter": chapter_number, "moment": str(moment).strip()})

    story_editor = director_plan.get("story_editor_brief") if isinstance(director_plan, dict) else {}
    if not isinstance(story_editor, dict):
        story_editor = {}
    questions = [
        story_editor.get("reader_retention_question"),
        reader_report.get("next_chapter_pull"),
        story_editor.get("next_chapter_pull"),
    ]
    for question in questions:
        if question:
            open_loops.append(_make_loop(str(question), chapter_number))

    for risk in _coerce_list(reader_report.get("drop_off_points")) + _coerce_list(reader_report.get("boring_segments")) + _coerce_list(reader_report.get("confusing_terms")):
        if risk:
            reader_risks.append({"chapter": chapter_number, "risk": str(risk).strip()})

    # Deduplicate loops by question, keeping newer entries and highest urgency.
    deduped: dict[str, dict] = {}
    for loop in open_loops:
        question = str(loop.get("question", "")).strip()
        if not question:
            continue
        loop.setdefault("source_chapter", 0)
        loop.setdefault("urgency", 5)
        loop.setdefault("status", "open")
        if question not in deduped or int(loop.get("source_chapter", 0)) >= int(deduped[question].get("source_chapter", 0)):
            deduped[question] = loop
    loops = sorted(deduped.values(), key=lambda x: (int(x.get("urgency", 5)), int(x.get("source_chapter", 0))), reverse=True)[:8]

    updated["open_loops"] = loops
    updated["recent_payoffs"] = recent_payoffs[-12:]
    updated["reader_risks"] = reader_risks[-8:]
    return updated


def format_reader_expectations_for_context(ledger: dict | None) -> str:
    ledger = ledger or default_reader_expectations()
    lines = ["## READER EXPECTATION LEDGER"]
    loops = _coerce_list(ledger.get("open_loops"))[:8]
    payoffs = _coerce_list(ledger.get("recent_payoffs"))[-6:]
    risks = _coerce_list(ledger.get("reader_risks"))[-4:]
    if loops:
        lines.append("### 未偿还期待")
        for loop in loops:
            if isinstance(loop, dict):
                lines.append(f"- Ch.{loop.get('source_chapter', '?')} / urgency {loop.get('urgency', '?')}: {loop.get('question', '')}")
    if payoffs:
        lines.append("### 近期兑现")
        for payoff in payoffs:
            if isinstance(payoff, dict):
                lines.append(f"- Ch.{payoff.get('chapter', '?')}: {payoff.get('moment', '')}")
    if risks:
        lines.append("### 近期弃读风险")
        for risk in risks:
            if isinstance(risk, dict):
                lines.append(f"- Ch.{risk.get('chapter', '?')}: {risk.get('risk', '')}")
    return "\n".join(lines)
