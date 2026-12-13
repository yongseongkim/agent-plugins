#!/usr/bin/env python3
"""ASCII 시스템 구조 다이어그램의 열 정렬, 한글 폭, 줄 폭, 화살표 범례, 시크릿 노출을 검사한다.

Python 3.9 이상 표준 라이브러리만 사용하는 단독 스크립트이며,
korean-dev-prose 플러그인의 벤더링 검증기로도 그대로 배포한다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


DEFAULT_MAX_WIDTH = 88
DEFAULT_MAX_LINES = 48
MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdx"}
RAW_DIAGRAM_SUFFIXES = {".txt", ".ascii", ".diagram"}
DIAGRAM_FENCE_LANGS = {"", "text", "txt", "ascii", "diagram", "plaintext"}

FENCE_OPEN_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`~]*)\s*$")
DIAGRAM_SIGNAL_RE = re.compile(
    r"(\+[-=]{2,}\+|┌─{2,}┐|-->|<--|<->|==>|(?<![-<+])->(?!>)|^\s*[|│].*[|│]\s*$)",
    re.MULTILINE,
)

# 화살표 본문과 인라인 라벨 판별 패턴
BARE_ARROW_RE = re.compile(r"(?<![A-Za-z0-9\]])(?:--+>|<--+|<-+>|=+>|(?<![-<+])->(?!>)|(?<!<)<-(?![->]))")
INLINE_LABEL_ARROW_RE = re.compile(
    r"(?:"
    r"--[A-Za-z0-9_./:가-힣 \[\]-]{1,32}-->"
    r"|<--[A-Za-z0-9_./:가-힣 \[\]-]{1,32}--"
    r"|<-[A-Za-z0-9_./:가-힣 \[\]-]{1,32}->"
    r"|-\[[A-Za-z0-9_./:가-힣 -]{1,32}\]->"
    r"|==\[[A-Za-z0-9_./:가-힣 -]{1,32}\]==>"
    r"|---\[[A-Za-z0-9_./:가-힣 -]{1,32}\]---"
    r")"
)
IN_BLOCK_LEGEND_RE = re.compile(
    r"(?im)^\s*(?:legend|edges|connections|key|범례|화살표)\s*[:：]"
    r"|(?:-->|<--|<->|==>)\s*(?::|는|은)"
)
AFTER_CONTEXT_LEGEND_RE = re.compile(
    r"(?i)(?:^|\b)(?:legend|arrows?)(?:\s*:|\b)"
    r"|(?:화살표|범례|-->|<--|<->)"
)

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}"),
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:@/\"'`]+:[^\s:@/\"'`]+@", re.IGNORECASE),
)
SECRET_ASSIGN_RE = re.compile(
    r"(?i)(?<![a-z])(?:api[_-]?key|secret|token|passw(?:or)?d|private[_-]?key|client[_-]?secret)"
    r"[\w-]*[\"']?\s*[:=]\s*([\"'`])([^\"'`\s]{8,})\1"
)
SAFE_PLACEHOLDER_RE = re.compile(
    r"^(?:\$\{?[A-Za-z_]|process\.env\.|os\.environ|import\.meta\.|<[^>]+>|\[secret removed\]|example|dummy|placeholder)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    line: int
    message: str
    source: str


@dataclass(frozen=True)
class DiagramBlock:
    source: str
    start_line: int
    content: str
    context_after: str


@dataclass
class OpenBox:
    left: int
    right: int
    style: str
    open_line: int


def char_width(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    return sum(char_width(ch) for ch in text)


def line_columns(line: str) -> tuple[dict[int, str], list[tuple[int, int, str]]]:
    """각 문자의 시각적 열 위치(0-based) 맵과 (열, 폭, 문자) 목록을 만든다."""
    col_map: dict[int, str] = {}
    positions: list[tuple[int, int, str]] = []
    col = 0
    for ch in line:
        w = char_width(ch)
        col_map[col] = ch
        positions.append((col, w, ch))
        col += w
    return col_map, positions


def _find_horizontal_segments(
    line: str,
    positions: list[tuple[int, int, str]],
) -> list[tuple[int, int, str, str]]:
    """줄 안에서 박스 상·하단 선분 `(left_col, right_col, style, kind)`를 찾는다.

    kind는 'ascii-bar', 'unicode-top', 'unicode-bottom', 'unicode-mid' 중 하나다.
    """
    segments: list[tuple[int, int, str, str]] = []
    n = len(positions)
    i = 0
    while i < n:
        col_i, _, ch = positions[i]
        if ch == "+":
            j = i + 1
            while j < n and positions[j][2] in ("-", "="):
                j += 1
            if j - i >= 3 and j < n and positions[j][2] == "+":
                segments.append((col_i, positions[j][0], "ascii", "ascii-bar"))
                # 인접 세그먼트가 +를 공유할 수 있으므로 j부터 다시 검사한다.
                i = j
                continue
        elif ch in ("┌", "└", "├"):
            end_ch = {"┌": "┐", "└": "┘", "├": "┤"}[ch]
            kind = {"┌": "unicode-top", "└": "unicode-bottom", "├": "unicode-mid"}[ch]
            j = i + 1
            while j < n and positions[j][2] in ("─", "━", "═"):
                j += 1
            if j - i >= 3 and j < n and positions[j][2] == end_ch:
                segments.append((col_i, positions[j][0], "unicode", kind))
                i = j + 1
                continue
        i += 1
    return segments


def _has_wall_at(col_map: dict[int, str], col: int, style: str) -> bool:
    wall = "|" if style == "ascii" else "│"
    return col_map.get(col) == wall


def _nearest_wall_col(
    positions: list[tuple[int, int, str]],
    target_col: int,
    min_col: int,
    style: str,
) -> int | None:
    wall = "|" if style == "ascii" else "│"
    candidates = [col for col, _, ch in positions if ch == wall and col > min_col]
    if not candidates:
        return None
    return min(candidates, key=lambda c: abs(c - target_col))


def _check_secrets(line: str) -> bool:
    for pattern in SECRET_PATTERNS:
        if pattern.search(line):
            return True
    for match in SECRET_ASSIGN_RE.finditer(line):
        value = match.group(2)
        if not SAFE_PLACEHOLDER_RE.match(value):
            return True
    return False


def _has_wide_in_span(positions: list[tuple[int, int, str]], left: int, right: int) -> bool:
    return any(width == 2 for col, width, _ in positions if left < col < right)


def verify_diagram(
    text: str,
    *,
    source: str = "<stdin>",
    start_line: int = 1,
    context_after: str = "",
    max_width: int = DEFAULT_MAX_WIDTH,
    max_lines: int = DEFAULT_MAX_LINES,
    allow_wide_in_boxes: bool = False,
) -> list[Finding]:
    """단일 ASCII 다이어그램 문자열을 검사해 발견 사항 목록을 반환한다."""
    findings: list[Finding] = []
    lines = text.splitlines()

    if len(lines) > max_lines:
        findings.append(
            Finding(
                severity="warning",
                code="diagram-too-tall",
                line=start_line,
                message=(
                    f"다이어그램이 {len(lines)}줄로 상한({max_lines}줄)을 넘는다. "
                    "컨테이너 지도(Level 1)와 드릴다운(Level 2)으로 분리한다."
                ),
                source=source,
            )
        )

    parsed = [line_columns(line) for line in lines]
    open_boxes: list[OpenBox] = []

    for idx, line in enumerate(lines):
        lineno = start_line + idx
        col_map, positions = parsed[idx]
        next_col_map = parsed[idx + 1][0] if idx + 1 < len(lines) else {}

        if "\t" in line:
            findings.append(
                Finding(
                    severity="error",
                    code="tab-character",
                    line=lineno,
                    message="다이어그램 안의 탭 문자는 편집기마다 열이 어긋나므로 공백으로 바꾼다.",
                    source=source,
                )
            )

        width = display_width(line)
        if width > max_width:
            findings.append(
                Finding(
                    severity="error",
                    code="line-too-wide",
                    line=lineno,
                    message=f"줄 폭이 {width}칸으로 상한({max_width}칸)을 넘는다.",
                    source=source,
                )
            )

        if _check_secrets(line):
            findings.append(
                Finding(
                    severity="error",
                    code="secret-detected",
                    line=lineno,
                    message="다이어그램에 시크릿·토큰·인증정보가 노출돼 있다. 환경 변수 키 이름만 남긴다.",
                    source=source,
                )
            )

        segments = _find_horizontal_segments(line, positions)
        seg_by_left: dict[int, list[tuple[int, int, str, str]]] = {}
        for seg in segments:
            seg_by_left.setdefault(seg[0], []).append(seg)

        # 1. 현재 열려 있는 상자들을 이번 줄에서 닫거나 본문 변 정렬을 검사한다.
        still_open: list[OpenBox] = []
        consumed_segments: set[tuple[int, int, str, str]] = set()
        for box in open_boxes:
            matching_segs = [
                seg
                for seg in seg_by_left.get(box.left, [])
                if seg[2] == box.style
                and (
                    (box.style == "ascii" and seg[3] == "ascii-bar")
                    or (box.style == "unicode" and seg[3] in ("unicode-bottom", "unicode-mid"))
                )
            ]
            exact_seg = next((seg for seg in matching_segs if seg[1] == box.right), None)
            if exact_seg is not None:
                consumed_segments.add(exact_seg)
                # 헤더 구분선처럼 아래 줄에도 같은 좌측 변이 이어지면 상자를 유지한다.
                if exact_seg[3] == "unicode-mid" or (
                    exact_seg[3] == "ascii-bar" and _has_wall_at(next_col_map, box.left, box.style)
                ):
                    still_open.append(box)
                continue

            if matching_segs:
                wrong_seg = matching_segs[0]
                consumed_segments.add(wrong_seg)
                findings.append(
                    Finding(
                        severity="error",
                        code="box-border-mismatch",
                        line=lineno,
                        message=(
                            f"{box.open_line}번 줄 상자의 하단 변 끝 열({wrong_seg[1]})이 "
                            f"상단 변({box.right})과 맞지 않는다."
                        ),
                        source=source,
                    )
                )
                continue

            # 본문 줄: 좌측 변과 우측 변이 열 위치에 정확히 있는지 확인한다.
            left_ok = _has_wall_at(col_map, box.left, box.style)
            right_ok = _has_wall_at(col_map, box.right, box.style)
            wall_right = box.right if right_ok else _nearest_wall_col(positions, box.right, box.left, box.style)

            if not allow_wide_in_boxes and wall_right is not None:
                if _has_wide_in_span(positions, box.left, wall_right):
                    findings.append(
                        Finding(
                            severity="error",
                            code="wide-char-in-aligned-box",
                            line=lineno,
                            message=(
                                "열을 맞추는 상자 안에 2칸 폭 문자(한글·전각)가 들어 있다. "
                                "상자 안에는 코드 이름·영어만 두고 한글 설명은 그림 아래 범례에 둔다."
                            ),
                            source=source,
                        )
                    )

            if not left_ok or not right_ok:
                actual_desc = f"열 {wall_right}" if wall_right is not None else "없음"
                findings.append(
                    Finding(
                        severity="error",
                        code="box-border-mismatch",
                        line=lineno,
                        message=(
                            f"{box.open_line}번 줄 상자의 세로 변이 열 [{box.left}, {box.right}]에 "
                            f"맞지 않는다(실제 우측 변: {actual_desc})."
                        ),
                        source=source,
                    )
                )
                # 상자가 아예 끊어진 경우(좌측 변조차 없으면) 더 이상 따라가지 않는다.
                if left_ok:
                    still_open.append(box)
                continue

            still_open.append(box)

        open_boxes = still_open

        # 2. 이번 줄에서 새로 열리는 상자를 등록한다.
        for seg in segments:
            if seg in consumed_segments:
                continue
            left_col, right_col, style, kind = seg
            if style == "unicode" and kind == "unicode-top":
                open_boxes.append(OpenBox(left=left_col, right=right_col, style=style, open_line=lineno))
            elif style == "ascii" and kind == "ascii-bar":
                # 바로 아래 줄의 좌측 모서리에 '|'가 있어야 연결선(+----+----+)이 아닌 진짜 상자다.
                if _has_wall_at(next_col_map, left_col, "ascii"):
                    open_boxes.append(OpenBox(left=left_col, right=right_col, style=style, open_line=lineno))

    for box in open_boxes:
        findings.append(
            Finding(
                severity="error",
                code="unclosed-box",
                line=box.open_line,
                message=f"{box.open_line}번 줄에서 열린 상자([{box.left}, {box.right}])가 닫히지 않았다.",
                source=source,
            )
        )

    # 화살표가 있는데 인라인 라벨도 없고 범례 설명도 없으면 경고한다.
    has_arrows = bool(BARE_ARROW_RE.search(text))
    has_inline_labels = bool(INLINE_LABEL_ARROW_RE.search(text))
    has_legend = bool(IN_BLOCK_LEGEND_RE.search(text) or AFTER_CONTEXT_LEGEND_RE.search(context_after))
    if has_arrows and not has_inline_labels and not has_legend:
        findings.append(
            Finding(
                severity="warning",
                code="unlabelled-arrow",
                line=start_line,
                message=(
                    "화살표(`-->` 등)의 의미가 드러나지 않는다. "
                    "`--HTTPS-->`처럼 라벨을 붙이거나 그림 아래에 범례를 적는다."
                ),
                source=source,
            )
        )

    return findings


def extract_markdown_diagrams(markdown_text: str, source: str = "<stdin>") -> list[DiagramBlock]:
    """Markdown 문서에서 ASCII 다이어그램으로 보이는 펜스 코드 블록을 추출한다."""
    lines = markdown_text.splitlines()
    blocks: list[DiagramBlock] = []
    i = 0
    while i < len(lines):
        match = FENCE_OPEN_RE.match(lines[i])
        if not match:
            i += 1
            continue
        fence = match.group(2)
        lang = match.group(3).lower()
        fence_char = fence[0]
        fence_len = len(fence)
        body_start = i + 1
        j = body_start
        while j < len(lines):
            stripped = lines[j].strip()
            if stripped.startswith(fence_char * fence_len) and set(stripped) == {fence_char}:
                break
            j += 1
        content = "\n".join(lines[body_start:j])
        if lang in DIAGRAM_FENCE_LANGS and DIAGRAM_SIGNAL_RE.search(content):
            # 닫힌 펜스 직후 최대 6개의 비어 있지 않은 줄을 범례 문맥으로 수집한다.
            after_lines: list[str] = []
            k = j + 1
            while k < len(lines) and len(after_lines) < 6:
                if lines[k].startswith("#"):
                    break
                if lines[k].strip():
                    after_lines.append(lines[k])
                k += 1
            blocks.append(
                DiagramBlock(
                    source=source,
                    start_line=body_start + 1,
                    content=content,
                    context_after="\n".join(after_lines),
                )
            )
        i = j + 1
    return blocks


def collect_target_files(paths: Iterable[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and child.suffix.lower() in (MARKDOWN_SUFFIXES | RAW_DIAGRAM_SUFFIXES):
                    files.append(child)
    return files


def verify_paths(
    paths: Iterable[Path],
    *,
    max_width: int = DEFAULT_MAX_WIDTH,
    max_lines: int = DEFAULT_MAX_LINES,
    allow_wide_in_boxes: bool = False,
) -> tuple[int, list[Finding]]:
    diagrams_checked = 0
    all_findings: list[Finding] = []
    for file_path in collect_target_files(paths):
        text = file_path.read_text(encoding="utf-8")
        if file_path.suffix.lower() in MARKDOWN_SUFFIXES:
            blocks = extract_markdown_diagrams(text, source=str(file_path))
            for block in blocks:
                diagrams_checked += 1
                all_findings.extend(
                    verify_diagram(
                        block.content,
                        source=block.source,
                        start_line=block.start_line,
                        context_after=block.context_after,
                        max_width=max_width,
                        max_lines=max_lines,
                        allow_wide_in_boxes=allow_wide_in_boxes,
                    )
                )
        else:
            diagrams_checked += 1
            all_findings.extend(
                verify_diagram(
                    text,
                    source=str(file_path),
                    start_line=1,
                    max_width=max_width,
                    max_lines=max_lines,
                    allow_wide_in_boxes=allow_wide_in_boxes,
                )
            )
    return diagrams_checked, all_findings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ASCII 시스템 구조 다이어그램의 열 정렬, 한글 폭, 줄 폭, 범례, 시크릿을 검사한다."
    )
    parser.add_argument("paths", nargs="*", help="검사할 Markdown·텍스트 파일 또는 디렉터리 경로")
    parser.add_argument("--stdin", action="store_true", help="표준 입력에서 단일 ASCII 다이어그램을 읽는다.")
    parser.add_argument("--max-width", type=int, default=DEFAULT_MAX_WIDTH, help="허용할 최대 줄 폭(기본 88칸)")
    parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES, help="경고 기준 최대 줄 수(기본 48줄)")
    parser.add_argument(
        "--allow-wide-in-boxes",
        action="store_true",
        help="정렬된 상자 안의 한글·전각 문자를 허용한다(열 정렬 검사는 계속 수행).",
    )
    parser.add_argument("--strict", action="store_true", help="경고(warning)도 실패(exit 1)로 처리한다.")
    parser.add_argument("--json", action="store_true", help="결과를 JSON으로 출력한다.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.stdin and not args.paths:
        print("검사할 파일 경로 또는 --stdin을 지정해야 한다.", file=sys.stderr)
        return 2

    if args.stdin:
        text = sys.stdin.read()
        diagrams_checked = 1
        findings = verify_diagram(
            text,
            source="<stdin>",
            max_width=args.max_width,
            max_lines=args.max_lines,
            allow_wide_in_boxes=args.allow_wide_in_boxes,
        )
    else:
        missing = [p for p in args.paths if not Path(p).exists()]
        if missing:
            print(f"경로를 찾을 수 없다: {', '.join(missing)}", file=sys.stderr)
            return 2
        diagrams_checked, findings = verify_paths(
            [Path(p) for p in args.paths],
            max_width=args.max_width,
            max_lines=args.max_lines,
            allow_wide_in_boxes=args.allow_wide_in_boxes,
        )

    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]
    failed = bool(errors) or (args.strict and bool(warnings))

    if args.json:
        payload = {
            "diagrams_checked": diagrams_checked,
            "errors": len(errors),
            "warnings": len(warnings),
            "ok": not failed,
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for finding in findings:
            print(f"{finding.source}:{finding.line}: [{finding.severity}] {finding.code}: {finding.message}")
        status = "FAIL" if failed else "OK"
        print(f"{status}: diagrams={diagrams_checked}, errors={len(errors)}, warnings={len(warnings)}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
