#!/usr/bin/env python3
"""X 요약 Markdown의 post #N·x:<statusId>·상태 링크 인용, 번호 목록 연속성, 시크릿 혼입을 감사한다."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}(?:[ \t]+|$)")
HR_RE = re.compile(r"^[ \t]{0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
ORDERED_ITEM_RE = re.compile(r"^([ \t]*)(\d+)([.)])[ \t]+")
BULLET_ITEM_RE = re.compile(r"^([ \t]*)[-*+][ \t]+")

# GitHub PR/이슈 표기([#23])와 혼동하지 않도록 post 접두어가 있는 인용(post #N, [post #N])만 검사한다.
POST_INDEX_RE = re.compile(r"\bpost\s*#(\d+)\b", re.IGNORECASE)
STATUS_TOKEN_RE = re.compile(r"\bx:(\d{5,})\b")
STATUS_URL_RE = re.compile(r"https?://(?:(?:www|mobile)\.)?(?:x|twitter)\.com/[^/\s)]+/status(?:es)?/(\d{5,})", re.IGNORECASE)

SECRET_PATTERNS = (
    ("x-cookie-token", re.compile(r"\b(?:auth_token|ct0)\s*=\s*[0-9a-fA-F]{16,}")),
    ("bearer-token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


def expand_indent(prefix: str) -> int:
    return len(prefix.replace("\t", "    "))


def mask_inline_code(line: str) -> str:
    out = list(line)
    index = 0
    length = len(line)
    while index < length:
        if line[index] != "`":
            index += 1
            continue
        tick_end = index
        while tick_end < length and line[tick_end] == "`":
            tick_end += 1
        delim = line[index:tick_end]
        close = line.find(delim, tick_end)
        if close == -1:
            index = tick_end
            continue
        for pos in range(index, close + len(delim)):
            out[pos] = " "
        index = close + len(delim)
    return "".join(out)


def load_evidence_bounds(evidence_path: Path | None) -> tuple[int | None, set[str] | None]:
    if evidence_path is None:
        return None, None
    data = json.loads(evidence_path.read_text(encoding="utf-8"))
    coverage = data.get("coverage") or {}
    post_count = coverage.get("postCount")
    if post_count is None and isinstance(data.get("posts"), list):
        post_count = len(data["posts"])
    known_ids: set[str] = set()
    for sid in coverage.get("knownStatusIds") or []:
        known_ids.add(str(sid))
    for post in data.get("posts") or []:
        if isinstance(post, dict) and post.get("statusId"):
            known_ids.add(str(post["statusId"]))
            qp = post.get("quotedPost")
            if isinstance(qp, dict) and qp.get("statusId"):
                known_ids.add(str(qp["statusId"]))
    return (int(post_count) if post_count is not None else None), (known_ids or None)


def verify_markdown(
    text: str,
    *,
    post_count: int | None = None,
    known_status_ids: set[str] | None = None,
    expected_count: int | None = None,
) -> dict[str, Any]:
    if post_count is not None and post_count < 1:
        raise ValueError("post_count must be >= 1")
    if expected_count is not None and expected_count < 1:
        raise ValueError("expected_count must be >= 1")

    issues: list[dict[str, Any]] = []
    post_citations = 0
    status_citations = 0
    top_sequences: list[dict[str, Any]] = []
    fence_char: str | None = None
    fence_len = 0
    list_stack: list[dict[str, Any]] = []

    def finalize_top(entry: dict[str, Any]) -> None:
        top_sequences.append({
            "startLine": entry["startLine"],
            "start": entry["start"],
            "end": entry["last"],
            "count": entry["count"],
            "clean": entry["clean"],
        })

    def pop_list_entry() -> None:
        entry = list_stack.pop()
        if not list_stack:
            finalize_top(entry)

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        # 시크릿·쿠키 노출은 코드 블록 안팎을 가리지 않고 검사한다.
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(raw_line):
                issues.append({
                    "line": line_no,
                    "code": "secret-detected",
                    "message": f"Potential credential or cookie token ({kind}) detected",
                })

        fence_match = FENCE_RE.match(raw_line)
        if fence_match:
            marker = fence_match.group(1)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not raw_line[fence_match.end():].strip():
                fence_char, fence_len = None, 0
            continue
        if fence_char is not None:
            continue

        clean_line = mask_inline_code(raw_line)

        # 1. post #N / [post #N] 범위 검사
        for match in POST_INDEX_RE.finditer(clean_line):
            post_citations += 1
            num = int(match.group(1))
            if num < 1:
                issues.append({
                    "line": line_no,
                    "code": "invalid-post-index",
                    "message": f"Post citation '{match.group(0)}' must be >= 1",
                })
            elif post_count is not None and num > post_count:
                issues.append({
                    "line": line_no,
                    "code": "post-index-exceeds-count",
                    "message": f"Post citation '{match.group(0)}' exceeds thread postCount ({post_count})",
                })

        # 2. x:<statusId> 및 X status URL 존재 여부 검사
        for regex in (STATUS_TOKEN_RE, STATUS_URL_RE):
            for match in regex.finditer(clean_line):
                status_citations += 1
                sid = match.group(1)
                if known_status_ids is not None and sid not in known_status_ids:
                    issues.append({
                        "line": line_no,
                        "code": "unknown-status-id",
                        "message": f"Cited status ID '{sid}' does not appear in evidence_thread.json",
                    })

        # 3. 번호 목록 연속성 검사
        if not raw_line.strip():
            continue
        if HEADING_RE.match(raw_line) or HR_RE.match(raw_line):
            while len(list_stack) > 1:
                list_stack.pop()
            if list_stack:
                list_stack[0]["broken"] = True
            continue

        ordered = ORDERED_ITEM_RE.match(raw_line)
        if ordered:
            indent = expand_indent(ordered.group(1))
            num = int(ordered.group(2))
            while list_stack and list_stack[-1]["indent"] > indent:
                pop_list_entry()

            if list_stack and list_stack[-1]["indent"] == indent:
                entry = list_stack[-1]
                is_top = len(list_stack) == 1
                if not entry["broken"]:
                    expected = entry["last"] + 1
                    if num == expected:
                        entry["last"] = num
                        entry["count"] += 1
                    elif num > expected:
                        issues.append({
                            "line": line_no,
                            "code": "list-index-gap",
                            "message": f"Numbered list skipped {expected}..{num - 1} (got {num})",
                        })
                        entry["last"] = num
                        entry["count"] += 1
                        entry["clean"] = False
                    elif num == entry["last"]:
                        issues.append({
                            "line": line_no,
                            "code": "list-index-duplicate",
                            "message": f"Duplicate list index {num} (expected {expected})",
                        })
                        entry["clean"] = False
                    else:
                        issues.append({
                            "line": line_no,
                            "code": "list-index-order",
                            "message": f"List index decreased from {entry['last']} to {num} without a section break",
                        })
                        entry["last"] = num
                        entry["clean"] = False
                elif num == 1:
                    if is_top:
                        finalize_top(entry)
                    list_stack[-1] = {
                        "indent": indent,
                        "startLine": line_no,
                        "start": 1,
                        "last": 1,
                        "count": 1,
                        "broken": False,
                        "clean": True,
                    }
                elif num == entry["last"] + 1:
                    entry["last"] = num
                    entry["count"] += 1
                    entry["broken"] = False
                elif num > entry["last"] + 1:
                    issues.append({
                        "line": line_no,
                        "code": "list-index-gap",
                        "message": f"Continued list jumped from {entry['last']} to {num}",
                    })
                    entry["last"] = num
                    entry["count"] += 1
                    entry["broken"] = False
                    entry["clean"] = False
                else:
                    issues.append({
                        "line": line_no,
                        "code": "list-unexpected-start",
                        "message": f"New list starts at {num} instead of 1",
                    })
                    if is_top:
                        finalize_top(entry)
                    list_stack[-1] = {
                        "indent": indent,
                        "startLine": line_no,
                        "start": num,
                        "last": num,
                        "count": 1,
                        "broken": False,
                        "clean": False,
                    }
            else:
                clean = num == 1
                if not clean:
                    issues.append({
                        "line": line_no,
                        "code": "list-unexpected-start",
                        "message": f"Numbered list starts at {num} instead of 1",
                    })
                list_stack.append({
                    "indent": indent,
                    "startLine": line_no,
                    "start": num,
                    "last": num,
                    "count": 1,
                    "broken": False,
                    "clean": clean,
                })
            continue

        bullet = BULLET_ITEM_RE.match(raw_line)
        line_indent = expand_indent(
            bullet.group(1) if bullet else raw_line[: len(raw_line) - len(raw_line.lstrip(" \t"))]
        )
        while len(list_stack) > 1 and list_stack[-1]["indent"] >= line_indent:
            list_stack.pop()
        if list_stack and line_indent <= list_stack[-1]["indent"]:
            list_stack[-1]["broken"] = True

    if list_stack:
        finalize_top(list_stack[0])

    if expected_count is not None:
        matched = any(
            seq["start"] == 1 and seq["end"] == expected_count and seq["count"] == expected_count and seq["clean"]
            for seq in top_sequences
        )
        if not matched:
            found = ", ".join(f"{s['start']}..{s['end']} ({s['count']} items)" for s in top_sequences) or "none"
            issues.append({
                "line": 0,
                "code": "expected-count-mismatch",
                "message": f"Expected a continuous 1..{expected_count} numbered list, found: {found}",
            })

    return {
        "ok": not issues,
        "postCount": post_count,
        "stats": {
            "postCitations": post_citations,
            "statusCitations": status_citations,
            "numberedSequences": [
                {k: seq[k] for k in ("startLine", "start", "end", "count")}
                for seq in top_sequences
            ],
        },
        "issues": issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("markdown", type=Path, help="Markdown summary file to audit")
    parser.add_argument("--evidence", type=Path, help="evidence_thread.json containing postCount and knownStatusIds")
    parser.add_argument("--posts", type=int, help="Override thread postCount when --evidence is omitted")
    parser.add_argument("--expected-count", type=int, help="Expected item count for a continuous 1..N list")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON report")
    args = parser.parse_args()

    try:
        text = args.markdown.read_text(encoding="utf-8")
        ev_count, known_ids = load_evidence_bounds(args.evidence)
        post_count = args.posts if args.posts is not None else ev_count
        report = verify_markdown(
            text,
            post_count=post_count,
            known_status_ids=known_ids,
            expected_count=args.expected_count,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"{exc}\n")

    if args.as_json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    elif report["ok"]:
        seqs = ", ".join(f"{s['start']}..{s['end']}" for s in report["stats"]["numberedSequences"]) or "none"
        print(
            f"OK: {report['stats']['postCitations']} post citations, "
            f"{report['stats']['statusCitations']} status ID citations, lists [{seqs}]"
        )
    else:
        for issue in report["issues"]:
            prefix = f"line {issue['line']}" if issue["line"] else "document"
            print(f"{prefix}: [{issue['code']}] {issue['message']}")
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
