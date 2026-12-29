#!/usr/bin/env python3
"""PDF 요약 Markdown의 [p.N]·[p.N-M] 페이지 인용 범위와 번호 목록 연속성을 감사한다."""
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
PAGE_CITATION_RE = re.compile(r"\[pp?\.\s*(\d+)(?:\s*(?:-|–|—|~)\s*(?:p\.\s*)?(\d+))?\]", re.IGNORECASE)


def expand_indent(prefix: str) -> int:
    return len(prefix.replace("\t", "    "))


def mask_inline_code(line: str) -> str:
    """인라인 코드 구간을 공백으로 치환해 코드 안의 예시 인용을 오탐하지 않는다."""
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


def load_page_count(pages: int | None = None, evidence_path: Path | None = None) -> int | None:
    if pages is not None and evidence_path is not None:
        raise ValueError("Specify at most one of --pages or --evidence")
    if pages is not None:
        if pages < 1:
            raise ValueError("--pages must be >= 1")
        return pages
    if evidence_path is not None:
        data = json.loads(evidence_path.read_text(encoding="utf-8"))
        count = data.get("pageCount")
        if not isinstance(count, int) or count < 1:
            raise ValueError(f"Missing valid integer pageCount in {evidence_path}")
        return count
    return None


def verify_markdown(
    text: str,
    *,
    page_count: int | None = None,
    expected_count: int | None = None,
) -> dict[str, Any]:
    if page_count is not None and page_count < 1:
        raise ValueError("page_count must be >= 1")
    if expected_count is not None and expected_count < 1:
        raise ValueError("expected_count must be >= 1")

    issues: list[dict[str, Any]] = []
    citations = 0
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

        # 1. [p.N] / [p.N-M] 페이지 인용 검사
        clean_line = mask_inline_code(raw_line)
        for match in PAGE_CITATION_RE.finditer(clean_line):
            citations += 1
            start_page = int(match.group(1))
            end_page = int(match.group(2)) if match.group(2) is not None else None
            token = match.group(0)
            if start_page < 1 or (end_page is not None and end_page < 1):
                issues.append({
                    "line": line_no,
                    "code": "invalid-page-citation",
                    "message": f"Page citation '{token}' must use 1-based page numbers",
                })
                continue
            if end_page is not None and end_page < start_page:
                issues.append({
                    "line": line_no,
                    "code": "reversed-page-range",
                    "message": f"Page range '{token}' ends before it starts",
                })
            if page_count is not None:
                if start_page > page_count:
                    issues.append({
                        "line": line_no,
                        "code": "page-exceeds-count",
                        "message": f"Citation '{token}' references page {start_page} beyond pageCount ({page_count})",
                    })
                elif end_page is not None and end_page > page_count:
                    issues.append({
                        "line": line_no,
                        "code": "page-exceeds-count",
                        "message": f"Citation '{token}' references page {end_page} beyond pageCount ({page_count})",
                    })

        # 2. 번호 목록 연속성 검사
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
        "pageCount": page_count,
        "stats": {
            "pageCitations": citations,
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
    parser.add_argument("--pages", type=int, help="Total page count of the source PDF")
    parser.add_argument("--evidence", type=Path, help="evidence_pages.json containing pageCount")
    parser.add_argument("--expected-count", type=int, help="Expected item count for a continuous 1..N list")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON report")
    args = parser.parse_args()

    try:
        text = args.markdown.read_text(encoding="utf-8")
        page_count = load_page_count(args.pages, args.evidence)
        report = verify_markdown(text, page_count=page_count, expected_count=args.expected_count)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"{exc}\n")

    if args.as_json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    elif report["ok"]:
        seqs = ", ".join(f"{s['start']}..{s['end']}" for s in report["stats"]["numberedSequences"]) or "none"
        print(f"OK: {report['stats']['pageCitations']} page citations, lists [{seqs}]")
    else:
        for issue in report["issues"]:
            prefix = f"line {issue['line']}" if issue["line"] else "document"
            print(f"{prefix}: [{issue['code']}] {issue['message']}")
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
