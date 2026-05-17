"""
main_orchestrator.py — 主控调度器

职责：
  实现 generate_chapter() 完整流程：
    1. 读大纲
    2. 构建上下文
    3. Writer 生成初稿
    4. Critic 评审循环（while attempts < 3）
    5. 定稿
    6. Archivist 提取状态变更
    7. 保存正文 + 更新 state_db

用法：
  python -m engine.main_orchestrator --chapter 6
  python -m engine.main_orchestrator --chapter 6 --outline "节拍B6：探索森林..."
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# 模块导入
from engine.state_manager import (
    build_context,
    load_characters,
    load_plot_timeline,
    apply_state_updates,
    save_characters,
    save_plot_timeline,
)
from engine.agent_callers import (
    call_director,
    call_opening_audition,
    call_writer,
    call_patch_reviser,
    call_critic,
    call_reader_simulator,
    call_archivist,
    CriticResult,
)
from engine.reader_expectations import (
    format_reader_expectations_for_context,
    load_reader_expectations,
    save_reader_expectations,
    update_reader_expectations,
)
from engine.quality_gate import check_chapter_text, check_repo_layout, format_issues, has_errors
from engine.state_validator import validate_state_updates, format_state_validation


# ---------------------------------------------------------------------------
# 路径常量
# ---------------------------------------------------------------------------

CHAPTERS_DIR = Path(__file__).parent.parent / "chapters"
SUMMARY_DIR = Path(__file__).parent.parent / "summary"
PLOT_DIR = Path(__file__).parent.parent / "plot"
REPO_ROOT = Path(__file__).parent.parent


# ---------------------------------------------------------------------------
# 大纲读取
# ---------------------------------------------------------------------------

def _extract_chapter_section(content: str, chapter_number: int) -> Optional[str]:
    """从 act 文件中精准提取单章段落，避免整份 act 被塞给 Writer。"""
    patterns = [
        rf"(?im)^##+\s*Ch\.?\s*{chapter_number:03d}\b.*$",
        rf"(?im)^##+\s*Ch\.?\s*{chapter_number}\b.*$",
        rf"(?im)^##+\s*第\s*{chapter_number}\s*章\b.*$",
        rf"(?im)^[-*]\s*\*\*Ch\.?\s*{chapter_number:03d}\b.*$",
        rf"(?im)^[-*]\s*\*\*Ch\.?\s*{chapter_number}\b.*$",
    ]
    starts = []
    for pat in patterns:
        match = re.search(pat, content)
        if match:
            starts.append(match.start())
    if not starts:
        return None

    start = min(starts)
    next_heading = re.search(r"(?m)^##+\s*(?:Ch\.?\s*\d+|第\s*\d+\s*章)\b|^[-*]\s*\*\*Ch\.?\s*\d+\b", content[start + 1:])
    end = start + 1 + next_heading.start() if next_heading else len(content)
    section = content[start:end].strip()
    return section or None


def read_outline(chapter_number: int) -> str:
    """
    从 plot/ 目录读取对应章节的节拍大纲。

    搜索策略：
      1. 遍历 plot/vol*/act*.md
      2. 找到包含该章节号的标题/条目
      3. 只提取该章节段落，不返回整个 act 文件

    如果找不到，返回通用大纲。
    """
    vol_dirs = sorted(PLOT_DIR.glob("vol*"))

    for vol_dir in vol_dirs:
        act_files = sorted(vol_dir.glob("act*.md"))
        for act_file in act_files:
            try:
                content = act_file.read_text(encoding="utf-8")
                section = _extract_chapter_section(content, chapter_number)
                if section:
                    print(f"  [outline] 命中 {act_file.relative_to(REPO_ROOT)}，已提取单章节拍")
                    return section
            except Exception:
                continue

    return f"（未找到第 {chapter_number} 章的详细大纲，请手动提供）"


# ---------------------------------------------------------------------------
# 正文保存
# ---------------------------------------------------------------------------

def save_chapter(chapter_number: int, text: str, volume: int = 1) -> Path:
    """保存正文到 chapters/ 目录。"""
    CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"vol{volume}-ch{chapter_number:03d}.md"
    filepath = CHAPTERS_DIR / filename
    filepath.write_text(text, encoding="utf-8")
    print(f"  [save] 正文已保存: {filepath.name} ({len(text)} 字符)")
    return filepath


def save_summary(chapter_number: int, timeline_entry: dict, volume: int = 1) -> Path:
    """保存章节摘要到 summary/ 目录。"""
    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"vol{volume}-ch{chapter_number:03d}.md"
    filepath = SUMMARY_DIR / filename

    title = timeline_entry.get("title", f"第{chapter_number}章")
    synopsis = timeline_entry.get("synopsis", "")
    events = timeline_entry.get("key_events", [])
    chars = timeline_entry.get("characters_present", [])

    content = f"# Ch.{chapter_number} {title} — 章节摘要\n\n"
    content += f"## 摘要\n{synopsis}\n\n"
    if events:
        content += f"## 关键事件\n" + "\n".join(f"- {e}" for e in events) + "\n\n"
    if chars:
        content += f"## 出场角色\n" + ", ".join(chars) + "\n"

    filepath.write_text(content, encoding="utf-8")
    print(f"  [save] 摘要已保存: {filepath.name}")
    return filepath


def extract_chapter_title(text: str, chapter_number: int) -> str:
    """从正文首行提取章节标题，用于提交信息。"""
    chinese_nums = {
        1: "一", 2: "二", 3: "三", 4: "四", 5: "五",
        6: "六", 7: "七", 8: "八", 9: "九", 10: "十",
    }
    prefixes = [
        f"# 第{chapter_number}章 ",
        f"# 第{chapter_number} 章 ",
    ]
    if chapter_number in chinese_nums:
        cn = chinese_nums[chapter_number]
        prefixes.extend([f"# 第{cn}章 ", f"# 第{cn} 章 "])

    for line in text.splitlines():
        line = line.strip()
        for prefix in prefixes:
            if line.startswith(prefix):
                return line.replace(prefix, "", 1).strip()
    return f"第{chapter_number}章"


def _run_git(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """在仓库根目录执行 git 命令。"""
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"git {' '.join(args)} 失败: {detail}")
    return result


def push_generated_outputs(
    chapter_number: int,
    volume: int,
    chapter_text: str,
) -> None:
    """仅将本章正文提交并推送到 GitHub。"""
    filename_base = f"vol{volume}-ch{chapter_number:03d}"
    chapter_path = CHAPTERS_DIR / f"{filename_base}.md"

    if not chapter_path.exists():
        print(f"  [git] 正文不存在: {chapter_path.relative_to(REPO_ROOT)}，跳过推送")
        return

    staged = [str(chapter_path.relative_to(REPO_ROOT))]
    _run_git(["add", "--", *staged])

    status = _run_git(["status", "--short", "--", *staged], check=False)
    if not status.stdout.strip():
        print("  [git] 正文没有变更，跳过提交")
        return

    title = extract_chapter_title(chapter_text, chapter_number)
    commit_message = f"feat: 更新第{chapter_number}章《{title}》"
    _run_git(["commit", "-m", commit_message])
    _run_git(["push", "origin", "HEAD"])
    print("  [git] 已提交并推送正文到 origin/HEAD")


# ---------------------------------------------------------------------------
# 主控循环
# ---------------------------------------------------------------------------

def _format_feedback_item(item) -> str:
    """把 Critic 的对象/字符串反馈格式化给 Writer，避免直接输出 dict 字符串。"""
    if isinstance(item, dict):
        parts = []
        for key in ("quote", "roast", "problem", "fix"):
            if item.get(key):
                parts.append(f"{key}: {item[key]}")
        return " | ".join(parts) if parts else json.dumps(item, ensure_ascii=False)
    return str(item)


def _extract_story_clock_quality_kwargs(*contexts: str) -> dict:
    """从 context 的 STORY CLOCK 文本中提取 Quality Gate 需要的时间参数。"""
    merged = "\n".join(c for c in contexts if c)
    kwargs = {}
    elapsed_match = re.search(r"距首次天空异常[：:]\s*(\d+)\s*天", merged)
    if elapsed_match:
        kwargs["elapsed_days_since_anomaly"] = int(elapsed_match.group(1))
    phase_match = re.search(r"当前阶段[：:]\s*([^\n]+)", merged)
    if phase_match:
        kwargs["phase"] = phase_match.group(1).strip()
    return kwargs


def _critic_flags_director_logic(critique: CriticResult) -> bool:
    """Critic 明确认为 Director 方案逻辑有问题时，返回 True。"""
    raw = critique.raw_json if isinstance(critique.raw_json, dict) else {}
    candidates = [
        raw.get("director_logic_score"),
        raw.get("director_logic"),
        critique.breakdown.get("director_logic") if isinstance(critique.breakdown, dict) else None,
    ]
    for value in candidates:
        try:
            if value is not None and float(value) < 7:
                return True
        except (TypeError, ValueError):
            pass
    haystack = "\n".join(str(x) for x in [*critique.red_flags, *critique.weaknesses, *critique.actionable_feedback])
    return "Director" in haystack and any(k in haystack for k in ["逻辑", "回退", "重做", "重跑"])


def _rerun_director_for_logic_fix(director_context: str, outline: str) -> dict:
    """Director 方案被 Critic 判定为逻辑错误时，重新生成执行蓝图。"""
    print("  🔁 Critic 判定 Director 方案逻辑有误，回退重跑 Director...")
    director_result = call_director(
        director_context + "\n\n## 回退原因\n上一版 Director 方案被 Critic 判定为逻辑错误。请重新设计，不要修补旧方案。",
        outline,
    )
    return director_result.plan


def _run_quality_gate(final_text: str, quality_kwargs: dict) -> list:
    return check_chapter_text(final_text, **quality_kwargs) + check_repo_layout(REPO_ROOT)


def run_opening_audition_step(writer_context: str, outline: str, director_plan: Optional[dict]) -> Optional[dict]:
    """Run opening audition and attach the selected candidate to Director plan."""
    if not director_plan:
        return director_plan
    try:
        opening_result = call_opening_audition(writer_context, outline, director_plan=director_plan)
    except Exception as e:
        print(f"  ⚠️ Opening Audition 失败，使用 Director opening_hook 继续: {e}")
        return director_plan
    enriched_plan = dict(director_plan)
    enriched_plan["opening_audition"] = {
        "selected_index": opening_result.selected_index,
        "selected_text": opening_result.selected_text,
        "writer_instruction": opening_result.writer_instruction,
    }
    return enriched_plan


def run_reader_simulator_step(
    critic_context: str,
    outline: str,
    final_text: str,
    director_plan: Optional[dict],
    user_feedback: Optional[str] = None,
):
    """Run reader simulator with a consistent prompt wrapper."""
    try:
        return call_reader_simulator(
            f"{critic_context}\n\n## 读者模拟用章节大纲\n{outline}",
            final_text,
            director_plan=director_plan,
            user_feedback=user_feedback,
        )
    except Exception as e:
        print(f"  ⚠️ Reader Simulator 失败，使用 Critic 结果继续: {e}")
        return None


def update_reader_ledger_step(
    reader_ledger: dict,
    chapter_number: int,
    director_plan: Optional[dict],
    reader_report: dict,
) -> dict:
    """Update and persist reader expectation ledger."""
    updated = update_reader_expectations(
        reader_ledger,
        chapter_number=chapter_number,
        director_plan=director_plan or {},
        reader_report=reader_report,
    )
    save_reader_expectations(updated)
    return updated


def _build_archivist_evidence(final_text: str, chapter_number: int, outline: str) -> str:
    """从定稿中抽取 Archivist 需要的证据段落，减少整章输入。"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", final_text) if p.strip()]
    title = paragraphs[0] if paragraphs and paragraphs[0].startswith("#") else f"# 第{chapter_number}章"
    keywords = [
        "来到", "回到", "离开", "走进", "位置", "受伤", "划伤", "流血", "恢复",
        "拿起", "捡起", "丢", "损坏", "消耗", "弹", "枪", "装备", "获得",
        "决定", "目标", "答应", "拒绝", "告诉", "隐瞒", "知道", "秘密",
        "关系", "信任", "怀疑", "冲突", "战斗", "袭击", "伏笔", "线索",
    ]
    selected = []
    for p in paragraphs:
        if p == title:
            continue
        if any(k in p for k in keywords):
            selected.append(p)
        if len(selected) >= 18:
            break
    if len(selected) < 6:
        selected.extend([p for p in paragraphs[1:8] if p not in selected])
    tail = paragraphs[-3:] if len(paragraphs) > 3 else []
    for p in tail:
        if p not in selected and p != title:
            selected.append(p)
    evidence = [
        title,
        f"章节号: {chapter_number}",
        "## 章节大纲",
        outline,
        "## 状态变更证据段落",
        *selected[:24],
    ]
    text = "\n\n".join(evidence)
    return text[:12000]


def generate_chapter(
    chapter_number: int,
    outline: Optional[str] = None,
    volume: int = 1,
    max_attempts: int = 3,
    critic_threshold: int = 8,
    push_github: bool = False,
    update_state: bool = True,
    use_director: bool = True,
    strict_quality: bool = False,
    strict_state: bool = True,
    use_patch_revision: bool = True,
    use_archivist_evidence: bool = True,
    user_feedback: Optional[str] = None,
) -> str:
    """
    生成一章的完整流程。

    参数:
        chapter_number: 章节号
        outline: 章节大纲（可选，不传则从 plot/ 目录读取）
        volume: 卷号（默认 1）
        max_attempts: Critic 最大重试次数
        critic_threshold: Critic 通过阈值
        update_state: 是否运行 Archivist 并写入 state_db/summary。重写旧章时建议 False，避免污染后续状态
        use_director: 是否先运行 Director 章节设计
        strict_quality: Quality Gate 出现 error 时是否中断保存
        strict_state: State Validator 出现 error 时是否中断 state 写入
        use_patch_revision: Critic 未通过时优先使用局部 patch 修订，失败再回退完整修订
        use_archivist_evidence: Archivist 优先使用证据段落而非整章正文

    返回:
        最终定稿文本

    流程:
        1. 准备大纲
        2. 构建上下文（Context Builder）
        3. Writer 生成初稿
        4. Critic 评审循环（while attempts < max_attempts）
        5. 定稿
        6. Archivist 提取状态变更
        7. 应用更新到 state_db
        8. 保存正文和摘要
    """
    start_time = time.time()
    print(f"\n{'='*60}")
    print(f"📖 开始生成第 {chapter_number} 章")
    print(f"{'='*60}")
    if user_feedback and update_state:
        update_state = False
        print("  🧭 检测到用户本章修改判定：默认跳过 Archivist/state_db/summary 更新，避免影响后续章节")

    # ------------------------------------------------------------------
    # Step 1: 准备大纲
    # ------------------------------------------------------------------
    print(f"\n[Step 1/7] 准备大纲...")
    if outline is None:
        outline = read_outline(chapter_number)
    print(f"  大纲: {outline[:100]}..." if len(outline) > 100 else f"  大纲: {outline}")

    if update_state:
        current_chapter = load_plot_timeline().get("current_chapter", 0)
        if isinstance(current_chapter, int) and chapter_number < current_chapter:
            raise RuntimeError(
                f"当前 state_db.current_chapter={current_chapter}，拒绝用第 {chapter_number} 章更新状态；"
                "旧章润色请加 --no-state-update"
            )

    # ------------------------------------------------------------------
    # Step 2: 构建上下文
    # ------------------------------------------------------------------
    print(f"\n[Step 2/7] 构建上下文...")
    try:
        writer_context = build_context(outline, target="writer")
        director_context = build_context(outline, target="director") if use_director else writer_context
        critic_context = build_context(outline, target="critic")
        archivist_context = build_context(outline, target="archivist") if update_state else ""
        reader_ledger = load_reader_expectations()
        reader_context = format_reader_expectations_for_context(reader_ledger)
        writer_context = f"{writer_context}\n\n{reader_context}"
        director_context = f"{director_context}\n\n{reader_context}"
        critic_context = f"{critic_context}\n\n{reader_context}"
        context = writer_context  # 兼容旧变量名
        quality_kwargs = _extract_story_clock_quality_kwargs(writer_context, critic_context)
    except Exception as e:
        print(f"  ❌ 上下文构建失败: {e}")
        raise

    # ------------------------------------------------------------------
    # Step 3: Director 章节设计 + Writer 生成初稿
    # ------------------------------------------------------------------
    director_plan = None
    if use_director:
        print(f"\n[Step 3/8] Director 章节设计...")
        try:
            director_result = call_director(director_context, outline)
            director_plan = director_result.plan
        except Exception as e:
            raise RuntimeError(f"Director 调用失败，已中断；正式流程禁止降级为 Writer 直写: {e}") from e
    else:
        print(f"\n[Step 3/8] Director 已禁用，直接进入 Writer")

    print(f"\n[Step 4/8] Writer 生成初稿...")
    try:
        if director_plan:
            director_plan = run_opening_audition_step(writer_context, outline, director_plan)
        writer_result = call_writer(writer_context, outline, director_plan=director_plan, user_feedback=user_feedback)
        draft = writer_result.text
    except Exception as e:
        print(f"  ❌ Writer 调用失败: {e}")
        raise

    # ------------------------------------------------------------------
    # Step 5: Critic 评审循环
    # ------------------------------------------------------------------
    print(f"\n[Step 5/8] Critic 评审循环...")
    attempts = 0
    critique = None
    final_text = draft

    while attempts < max_attempts:
        try:
            critique = call_critic(f"{critic_context}\n\n## 评审用章节大纲\n{outline}", final_text, director_plan=director_plan, user_feedback=user_feedback)
        except Exception as e:
            print(f"  ❌ Critic 调用失败 (attempt {attempts+1}): {e}")
            attempts += 1
            if attempts >= max_attempts:
                print(f"  ⚠️ Critic 多次失败，使用当前版本")
                break
            continue

        if critique.score >= critic_threshold:
            reader_result = run_reader_simulator_step(
                critic_context,
                outline,
                final_text,
                director_plan=director_plan,
                user_feedback=user_feedback,
            )
            if reader_result is None or reader_result.passed:
                if reader_result is None:
                    print(f"  ✅ Critic 通过，Reader Simulator 跳过/失败后不阻断: score={critique.score}")
                else:
                    print(f"  ✅ Critic + Reader 通过! score={critique.score}, reader={reader_result.score}")
                break
            critique = CriticResult(
                score=min(critique.score, reader_result.score),
                passed=False,
                breakdown={**critique.breakdown, "reader_simulator": reader_result.score},
                strengths=critique.strengths,
                red_flags=[*critique.red_flags, *reader_result.red_flags],
                weaknesses=[*critique.weaknesses, *reader_result.red_flags],
                actionable_feedback=[*critique.actionable_feedback, *reader_result.actionable_feedback],
                ai_flags=critique.ai_flags,
                raw_json={**critique.raw_json, "reader_simulator": reader_result.raw_json},
            )

        # Director 方案自身有逻辑问题时，不能让 Writer 在坏蓝图上补丁；必须重跑 Director，再重写正文。
        if use_director and _critic_flags_director_logic(critique):
            try:
                director_plan = _rerun_director_for_logic_fix(director_context, outline)
                writer_result = call_writer(writer_context, outline, director_plan=director_plan, user_feedback=user_feedback)
                final_text = writer_result.text
                attempts += 1
                continue
            except Exception as e:
                print(f"  ❌ Director 回退重跑失败: {e}")
                break

        # 未通过，让 Writer 修改
        print(f"  🔄 score={critique.score} < {critic_threshold}，Writer 修改中... "
              f"(attempt {attempts+1}/{max_attempts})")

        feedback_text = "\n".join([
            "## 问题:",
            *[f"- {_format_feedback_item(w)}" for w in critique.weaknesses],
            "## 修改建议:",
            *[f"- {_format_feedback_item(f)}" for f in critique.actionable_feedback],
        ])

        try:
            if use_patch_revision:
                try:
                    patch_result = call_patch_reviser(
                        outline=outline,
                        previous_draft=final_text,
                        feedback=feedback_text,
                        director_plan=director_plan,
                        user_feedback=user_feedback,
                    )
                    if not patch_result.needs_full_rewrite and patch_result.patches_applied > 0:
                        patch_issues = check_chapter_text(patch_result.text, **quality_kwargs)
                        if has_errors(patch_issues):
                            raise RuntimeError("Patch 后 Quality Gate 出现 ERROR:\n" + format_issues(patch_issues))
                        final_text = patch_result.text
                    else:
                        raise RuntimeError("Patch Reviser 要求完整修订")
                except Exception as patch_error:
                    print(f"  ⚠️ Patch 修订失败，回退 Writer 完整修订: {patch_error}")
                    writer_result = call_writer(
                        writer_context,
                        outline,
                        director_plan=director_plan,
                        revision_feedback=feedback_text,
                        previous_draft=final_text,
                        user_feedback=user_feedback,
                    )
                    final_text = writer_result.text
            else:
                writer_result = call_writer(
                    writer_context,
                    outline,
                    director_plan=director_plan,
                    revision_feedback=feedback_text,
                    previous_draft=final_text,
                    user_feedback=user_feedback,
                )
                final_text = writer_result.text
        except Exception as e:
            print(f"  ❌ Writer 修改失败: {e}")
            # 保持上一版
            break

        attempts += 1

    # 最终检查
    if critique and critique.score < critic_threshold:
        print(f"\n  ⚠️ {max_attempts} 轮后仍未达标 (score={critique.score})，标记为需人工审核")

    # ------------------------------------------------------------------
    # Step 6: 定稿（清理 AI 标记词）
    # ------------------------------------------------------------------
    print(f"\n[Step 6/8] 定稿...")
    if critique and critique.ai_flags:
        for flag in critique.ai_flags:
            print(f"  🏷️ AI标记: {flag}")
    print(f"  正文长度: {len(final_text)} 字符")

    quality_issues = _run_quality_gate(final_text, quality_kwargs)
    if quality_issues:
        print("  ⚠️ Quality Gate 发现问题:")
        for line in format_issues(quality_issues).splitlines():
            print(f"    {line}")
        if strict_quality and has_errors(quality_issues):
            raise RuntimeError("Strict Quality Gate 未通过，已中断保存；请按 ERROR 修稿")
    else:
        print("  ✅ Quality Gate 通过")

    try:
        reader_result = run_reader_simulator_step(
            critic_context,
            outline,
            final_text,
            director_plan=director_plan,
            user_feedback=user_feedback,
        )
        if reader_result is not None:
            reader_ledger = update_reader_ledger_step(
                reader_ledger,
                chapter_number=chapter_number,
                director_plan=director_plan,
                reader_report=reader_result.raw_json,
            )
            if reader_result.red_flags:
                print("  [reader-ledger] 已记录读者风险/期待:")
                for flag in reader_result.red_flags[:3]:
                    print(f"    - {flag}")
    except Exception as e:
        print(f"  ⚠️ Reader Simulator/期待账本更新失败，继续保存正文: {e}")

    # ------------------------------------------------------------------
    # Step 7: Archivist 提取状态变更
    # ------------------------------------------------------------------
    print(f"\n[Step 7/8] Archivist 提取状态变更...")
    updates = None
    if update_state:
        try:
            characters_data = load_characters()
            evidence_text = _build_archivist_evidence(final_text, chapter_number, outline) if use_archivist_evidence else None
            if evidence_text:
                evidence_text = f"{archivist_context}\n\n{evidence_text}"
                print(f"  [archivist] 使用证据段落模式，{len(evidence_text)} 字符")
            archivist_result = call_archivist(final_text, characters_data, evidence_text=evidence_text)

            # 构建完整更新包
            updates = {
                "character_updates": archivist_result.character_updates,
                "new_characters": archivist_result.new_characters,
                "timeline_entry": archivist_result.timeline_entry,
                "foreshadowing_changes": archivist_result.foreshadowing_changes,
            }
            if archivist_result.raw_json.get("current_location"):
                updates["current_location"] = archivist_result.raw_json["current_location"]
            if archivist_result.combat_log:
                updates["combat_log"] = archivist_result.combat_log
            if archivist_result.resource_changes:
                updates["resource_changes"] = archivist_result.resource_changes

            validation = validate_state_updates(
                updates,
                chapter_number=chapter_number,
                characters_data=characters_data,
                plot_timeline=load_plot_timeline(),
            )
            print("  [state-validator] 预写入校验:")
            for line in format_state_validation(validation).splitlines():
                print(f"    {line}")
            if strict_state and not validation.ok:
                raise RuntimeError("State Validator 未通过，拒绝写入 state_db；旧章重写请用 --no-state-update")

            # 应用更新
            apply_state_updates(updates)
        except Exception as e:
            print(f"  ❌ Archivist 失败: {e}")
            print(f"  ⚠️ 状态未更新，正文已保存")
            updates = None
    else:
        print("  ⏭️ 已启用 --no-state-update：跳过 Archivist/state_db/summary 更新")

    # ------------------------------------------------------------------
    # Step 8: 保存
    # ------------------------------------------------------------------
    print(f"\n[Step 8/8] 保存...")
    try:
        save_chapter(chapter_number, final_text, volume)
        if updates and updates.get("timeline_entry"):
            save_summary(chapter_number, updates["timeline_entry"], volume)
    except Exception as e:
        print(f"  ❌ 保存失败: {e}")
        raise

    # ------------------------------------------------------------------
    # Step 9: 可选 GitHub 推送
    # ------------------------------------------------------------------
    if push_github:
        print(f"\n[Step 9/9] 提交并推送到 GitHub...")
        try:
            push_generated_outputs(chapter_number, volume, final_text)
        except Exception as e:
            print(f"  ❌ GitHub 推送失败: {e}")
            raise

    # ------------------------------------------------------------------
    # 完成
    # ------------------------------------------------------------------
    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"✅ 第 {chapter_number} 章生成完成")
    print(f"   耗时: {elapsed:.1f}s")
    if critique:
        print(f"   评分: {critique.score}/10")
    print(f"   正文: {len(final_text)} 字符")
    print(f"{'='*60}\n")

    return final_text


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Novel Engine — 章节生成器")
    parser.add_argument("--chapter", type=int, required=True, help="章节号")
    parser.add_argument("--volume", type=int, default=1, help="卷号（默认1）")
    parser.add_argument("--outline", type=str, default=None, help="章节大纲（不传则从文件读取）")
    parser.add_argument("--max-attempts", type=int, default=3, help="Critic 最大重试次数")
    parser.add_argument("--threshold", type=int, default=8, help="Critic 通过阈值")
    parser.add_argument("--push-github", action="store_true", help="完成后自动提交并推送正文到 GitHub")
    parser.add_argument(
        "--no-state-update",
        action="store_true",
        help="只重写/保存正文，跳过 Archivist、state_db 和 summary 更新；适合回修旧章",
    )
    parser.add_argument("--no-director", action="store_true", help="跳过 Director 章节设计，直接让 Writer 写作")
    parser.add_argument("--no-patch-revision", action="store_true", help="Critic 未通过时禁用局部 patch 修订，直接完整修订")
    parser.add_argument("--no-archivist-evidence", action="store_true", help="Archivist 使用整章正文，不使用证据段落裁剪")
    parser.add_argument("--user-feedback", type=str, default=None, help="用户对当前章节的修改判定；只影响本次 Writer/Critic，默认不更新 state_db")
    parser.add_argument("--user-feedback-file", type=str, default=None, help="从文件读取用户对当前章节的修改判定；只影响本次运行")
    parser.add_argument("--strict-quality", action="store_true", help="Quality Gate 出现 ERROR 时中断保存")
    parser.add_argument("--no-strict-state", action="store_true", help="State Validator 出现 ERROR 时只警告，不阻断 state_db 写入")
    parser.add_argument("--print-config", action="store_true", help="打印自动加载后的 API 配置并退出（不调用模型）")
    parser.add_argument("--manual-agent-bridge", action="store_true", help="文件桥接管模式：不调 API，把每次 Agent 请求导出，等待当前 Hermes 对话写入响应")
    parser.add_argument("--manual-agent-timeout", type=int, default=3600, help="Manual Agent Bridge 等待单次响应的秒数（默认3600）")

    args = parser.parse_args()

    # 环境检查（已自动读取环境变量、项目 .env、Hermes 当前模型配置）
    from engine.engine_config import load_engine_config, masked_key

    engine_config = load_engine_config()
    if not engine_config.get("api_key") and not args.manual_agent_bridge:
        print("❌ 未找到可用 API Key")
        print("   已尝试读取：当前环境变量、项目 .env、~/.hermes/config.yaml 的当前 model.provider")
        print("   或使用 --manual-agent-bridge 让当前 Hermes 对话手动接管每次 Agent 输出")
        print("   可选修复：在项目根目录创建 .env，写入 OPENAI_API_KEY / OPENAI_BASE_URL / NOVEL_ENGINE_MODEL")
        sys.exit(1)
    if args.manual_agent_bridge:
        bridge_dir = (REPO_ROOT / ".manual_agent_bridge" / f"ch{args.chapter:03d}-{datetime.now().strftime('%Y%m%d-%H%M%S')}").resolve()
        os.environ["NOVEL_ENGINE_MANUAL_AGENT_DIR"] = str(bridge_dir)
        os.environ.setdefault("NOVEL_ENGINE_MANUAL_AGENT_TIMEOUT", str(args.manual_agent_timeout))
        print(f"🤝 Manual Agent Bridge：{bridge_dir}")
        print("   引擎会把 Director/Writer/Critic/Archivist 请求写成文件；当前 Hermes 对话写入 response_XXX.md 后继续。")
    elif args.print_config:
        pass
    else:
        print(
            "🔌 API 配置："
            f"provider={engine_config.get('hermes_provider')} | "
            f"{engine_config.get('base_url')} | "
            f"{engine_config.get('model')} | "
            f"key={masked_key(engine_config.get('api_key', ''))}"
        )
    if args.print_config:
        if args.manual_agent_bridge:
            print("🔌 API 配置：manual-agent-bridge（不调用外部 API）")
        return

    user_feedback = args.user_feedback
    if args.user_feedback_file:
        feedback_path = Path(args.user_feedback_file).expanduser()
        if not feedback_path.is_absolute():
            feedback_path = (REPO_ROOT / feedback_path).resolve()
        user_feedback = feedback_path.read_text(encoding="utf-8").strip()

    try:
        final_text = generate_chapter(
            chapter_number=args.chapter,
            outline=args.outline,
            volume=args.volume,
            max_attempts=args.max_attempts,
            critic_threshold=args.threshold,
            push_github=args.push_github,
            update_state=not args.no_state_update,
            use_director=not args.no_director,
            strict_quality=args.strict_quality,
            strict_state=not args.no_strict_state,
            use_patch_revision=not args.no_patch_revision,
            use_archivist_evidence=not args.no_archivist_evidence,
            user_feedback=user_feedback,
        )
    except KeyboardInterrupt:
        print("\n\n⚠️ 用户中断")
        sys.exit(130)
    except Exception as e:
        print(f"\n\n❌ 生成失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
