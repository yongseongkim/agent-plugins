#!/usr/bin/env python3
"""주석, 한국어 문구, Markdown 문서를 처음 편집할 때 edit-korean-dev-prose 스킬을 읽으라고 알리는 훅.

Antigravity(hooks.json)와 Claude Code(hooks/claude-hooks.json)가 함께 호출한다.
Claude Code는 파일을 수정한 뒤 additionalContext로 알린다.
Antigravity는 PostToolUse에서 모델에 안내 문구를 돌려줄 수 없어서,
첫 편집을 한 번 거부하고 그 사유로 스킬 경로를 알린다.
그전에 SKILL.md를 읽었으면 첫 편집을 거부하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SKILL_SUFFIX = "skills/edit-korean-dev-prose/SKILL.md"
SKILL_PATH = PLUGIN_ROOT / SKILL_SUFFIX
MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdx"}

# URL의 https://를 주석으로 오인하지 않도록 공백 뒤의 //만 줄 끝 주석으로 본다.
COMMENT_PATTERN = re.compile(r"(^|\s)(//|/\*)|^\s*(\*|#|--|<!--)")
HANGUL_PATTERN = re.compile(r"[가-힣]")
SAFE_KEY_PATTERN = re.compile(r"[^A-Za-z0-9_.-]+")


@dataclass(frozen=True)
class HookInput:
    client: str
    event_name: str
    key: str
    path: str
    old_text: str
    new_text: str
    artifact_dir: str


def prose_lines(text: str) -> set[str]:
    return {
        line.strip()
        for line in text.splitlines()
        if COMMENT_PATTERN.search(line) or HANGUL_PATTERN.search(line)
    }


def resolve_path(raw_path: str, cwd: str) -> str:
    if not raw_path or os.path.isabs(raw_path):
        return raw_path
    return os.path.join(cwd or os.getcwd(), raw_path)


def parse_event(raw: dict[str, Any]) -> HookInput:
    cwd = raw.get("cwd") or ""
    tool_call = raw.get("toolCall")
    if isinstance(tool_call, dict):
        args = tool_call.get("args") or {}
        edits = args.get("Edits") or [args]
        new_text = args.get("Content") or "\n".join(edit.get("Replacement") or "" for edit in edits)
        old_text = "\n".join(edit.get("Target") or "" for edit in edits)
        return HookInput(
            client="antigravity",
            event_name=raw.get("hookEventName") or "",
            key=str(raw.get("conversationId") or ""),
            path=resolve_path(args.get("Path") or "", cwd),
            old_text=old_text,
            new_text=new_text,
            artifact_dir=raw.get("artifactDirectoryPath") or "",
        )

    tool_input = raw.get("tool_input") or {}
    session_id = raw.get("session_id") or ""
    agent_id = raw.get("agent_id") or "main"
    edits = tool_input.get("edits") or [tool_input]
    new_text = tool_input.get("content") or "\n".join(edit.get("new_string") or "" for edit in edits)
    old_text = "\n".join(edit.get("old_string") or "" for edit in edits)
    return HookInput(
        client="claude",
        event_name=raw.get("hook_event_name") or "",
        key=f"{session_id}-{agent_id}" if session_id else "",
        path=resolve_path(tool_input.get("file_path") or "", cwd),
        old_text=old_text,
        new_text=new_text,
        artifact_dir="",
    )


def marker_path_for(key: str) -> Path | None:
    if not key:
        return None
    safe_key = SAFE_KEY_PATTERN.sub("_", key)
    return Path(tempfile.gettempdir()) / "korean-dev-prose-hook" / safe_key


def is_under_dir(file_path: str, directory: str) -> bool:
    if not file_path or not directory:
        return False
    try:
        return Path(file_path).resolve().is_relative_to(Path(directory).resolve())
    except OSError:
        return False


def has_new_prose(event: HookInput) -> bool:
    if Path(event.path).suffix.lower() in MARKDOWN_SUFFIXES:
        return True
    return bool(prose_lines(event.new_text) - prose_lines(event.old_text))


def emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def handle(event: HookInput) -> dict[str, Any] | None:
    marker = marker_path_for(event.key)

    if event.client == "claude" and event.event_name == "SessionStart":
        if marker and marker.exists():
            marker.unlink()
        return None

    if event.client == "antigravity" and event.event_name == "PostToolUse":
        if marker and Path(event.path).as_posix().endswith(SKILL_SUFFIX):
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        return {}

    if not marker or marker.exists() or is_under_dir(event.path, event.artifact_dir) or not has_new_prose(event):
        return {"decision": "allow"} if event.client == "antigravity" else None

    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()

    if event.client == "antigravity":
        return {
            "decision": "deny",
            "reason": (
                f"주석, 문서, 한국어 문구를 쓰기 전에 {SKILL_PATH} 내용이 지금 컨텍스트에 없다면 "
                "먼저 읽고 그 기준에 맞춰 다시 쓴다."
            ),
        }

    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": (
                f"주석, 문서, 한국어 문구를 수정했다. {SKILL_PATH} 내용이 지금 컨텍스트에 없다면 "
                "읽고 방금 수정한 내용과 앞으로 쓸 주석·문서를 그 기준에 맞춘다."
            ),
        }
    }


def main() -> int:
    raw = json.load(sys.stdin)
    response = handle(parse_event(raw))
    if response is not None:
        emit_json(response)
    return 0


if __name__ == "__main__":
    sys.exit(main())
