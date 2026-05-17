"""
manual_agent_bridge.py — 手动/Hermes 接管 LLM 调用的文件桥

用途：当用户希望用“当前正在和 Hermes 对话的模型”来跑小说引擎时，
引擎不能直接反向调用当前会话上下文；因此用文件桥把每一次 Agent 请求
导出为 request_XXX.md/json，等待当前 Hermes 会话写入 response_XXX.md。
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

_COUNTER = 0


def manual_bridge_enabled() -> bool:
    return bool(os.environ.get("NOVEL_ENGINE_MANUAL_AGENT_DIR"))


def _next_request_id() -> str:
    global _COUNTER
    _COUNTER += 1
    return f"{_COUNTER:03d}"


def _role_hint(system_prompt: str) -> str:
    text = system_prompt.lower()
    if "director" in text or "章节设计" in system_prompt:
        return "director"
    if "patch" in text or "局部修订" in system_prompt:
        return "patch_reviser"
    if "critic" in text or "评审" in system_prompt:
        return "critic"
    if "archivist" in text or "状态" in system_prompt:
        return "archivist"
    if "writer" in text or "正文" in system_prompt:
        return "writer"
    return "agent"


def _write_request_files(
    bridge_dir: Path,
    request_id: str,
    role: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    json_mode: bool,
) -> Path:
    payload = {
        "request_id": request_id,
        "role": role,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "json_mode": json_mode,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "response_files": [
            f"response_{request_id}.md",
            f"response_{request_id}.txt",
            f"response_{request_id}.json",
            f"request_{request_id}.response.md",
        ],
    }
    json_path = bridge_dir / f"request_{request_id}_{role}.json"
    md_path = bridge_dir / f"request_{request_id}_{role}.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(
        "\n".join(
            [
                f"# Manual Agent Request {request_id} — {role}",
                "",
                "把你的输出写入以下任一文件，然后引擎会继续：",
                f"- `{bridge_dir / f'response_{request_id}.md'}`",
                f"- `{bridge_dir / f'response_{request_id}.json'}`",
                "",
                f"json_mode: {json_mode}",
                f"temperature: {temperature}",
                f"max_tokens: {max_tokens}",
                "",
                "## System Prompt",
                "",
                system_prompt,
                "",
                "## User Prompt",
                "",
                user_prompt,
                "",
            ]
        ),
        encoding="utf-8",
    )
    return md_path


def _candidate_response_paths(bridge_dir: Path, request_id: str) -> list[Path]:
    return [
        bridge_dir / f"response_{request_id}.md",
        bridge_dir / f"response_{request_id}.txt",
        bridge_dir / f"response_{request_id}.json",
        bridge_dir / f"request_{request_id}.response.md",
    ]


def call_manual_agent(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 8000,
    json_mode: bool = False,
) -> Optional[str]:
    """若启用手动桥，则导出请求并等待 response 文件；否则返回 None。"""
    bridge_dir_raw = os.environ.get("NOVEL_ENGINE_MANUAL_AGENT_DIR")
    if not bridge_dir_raw:
        return None

    bridge_dir = Path(bridge_dir_raw).expanduser().resolve()
    bridge_dir.mkdir(parents=True, exist_ok=True)
    request_id = _next_request_id()
    role = _role_hint(system_prompt)
    request_path = _write_request_files(
        bridge_dir,
        request_id,
        role,
        system_prompt,
        user_prompt,
        temperature,
        max_tokens,
        json_mode,
    )

    timeout = int(os.environ.get("NOVEL_ENGINE_MANUAL_AGENT_TIMEOUT", "3600"))
    poll_interval = float(os.environ.get("NOVEL_ENGINE_MANUAL_AGENT_POLL", "1.0"))
    print(f"  [manual-agent] 已导出 {role} 请求: {request_path}")
    print(f"  [manual-agent] 等待 response_{request_id}.md/json/txt（timeout={timeout}s）...")

    deadline = time.time() + timeout
    response_paths = _candidate_response_paths(bridge_dir, request_id)
    while time.time() < deadline:
        for path in response_paths:
            if not path.exists():
                continue
            content = path.read_text(encoding="utf-8").strip()
            if content:
                print(f"  [manual-agent] 已读取响应: {path.name} ({len(content)} 字符)")
                return content
        time.sleep(poll_interval)

    raise RuntimeError(f"Manual Agent 等待超时：请写入 {response_paths[0]}")
