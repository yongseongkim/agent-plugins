"""pdf-analysis 스크립트가 공유하는 페이지 명세·크롭 검증·macOS Swift PDFKit 실행 유틸리티."""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PDFKIT_TOOL = SCRIPT_DIR / "pdfkit_tool.swift"


def parse_page_spec(spec: str, page_count: int | None = None) -> list[int]:
    """'1,3,5-8' 형식의 1-based 페이지 명세를 중복 제거된 정수 목록으로 파싱한다."""
    if not spec or not spec.strip():
        raise ValueError("Page specification cannot be empty")
    pages: list[int] = []
    seen: set[int] = set()
    for raw_part in spec.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "-" in part:
            pieces = part.split("-", 1)
            try:
                start = int(pieces[0].strip())
                end = int(pieces[1].strip())
            except ValueError as exc:
                raise ValueError(f"Invalid page range '{part}'") from exc
            if start < 1 or end < start:
                raise ValueError(f"Invalid page range '{part}' (must satisfy 1 <= start <= end)")
            seq = range(start, end + 1)
        else:
            try:
                num = int(part)
            except ValueError as exc:
                raise ValueError(f"Invalid page number '{part}'") from exc
            if num < 1:
                raise ValueError(f"Page number must be >= 1, got {num}")
            seq = [num]
        for num in seq:
            if page_count is not None and num > page_count:
                raise ValueError(f"Page {num} exceeds document page count ({page_count})")
            if num not in seen:
                seen.add(num)
                pages.append(num)
    if not pages:
        raise ValueError("No pages parsed from specification")
    return pages


def parse_crop(value: str | dict[str, Any] | None) -> dict[str, float] | None:
    """정규화 크롭 영역(좌상단 기준 0..1) x,y,width,height를 파싱·검증한다."""
    if value is None:
        return None
    if isinstance(value, dict):
        parts = [value.get(key) for key in ("x", "y", "width", "height")]
    elif isinstance(value, str):
        raw = [part.strip() for part in value.split(",")]
        if len(raw) != 4:
            raise ValueError("Use --crop x,y,width,height with four normalized 0..1 values")
        try:
            parts = [float(part) for part in raw]
        except ValueError as exc:
            raise ValueError("Use numeric 0..1 values for --crop x,y,width,height") from exc
    else:
        raise TypeError("Use --crop x,y,width,height with four normalized 0..1 values")

    if len(parts) != 4 or any(
        not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in parts
    ):
        raise ValueError("Use finite 0..1 values for --crop x,y,width,height")
    x, y, width, height = (float(v) for v in parts)
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 + 1e-9 or y + height > 1 + 1e-9:
        raise ValueError("Crop box must stay inside normalized 0..1 page bounds with positive width and height")
    return {"x": x, "y": y, "width": width, "height": height}


def run_pdfkit_swift(*args: str) -> subprocess.CompletedProcess[str]:
    """macOS Swift PDFKit 헬퍼를 임시 모듈 캐시 경로로 실행한다."""
    if sys.platform != "darwin" or not shutil.which("swift") or not PDFKIT_TOOL.is_file():
        raise FileNotFoundError("macOS Swift PDFKit helper unavailable")
    cache_dir = Path(tempfile.gettempdir()) / "pdf-analysis-swift-module-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["CLANG_MODULE_CACHE_PATH"] = str(cache_dir)
    env["SWIFT_MODULECACHE_PATH"] = str(cache_dir)
    return subprocess.run(
        ["swift", "-module-cache-path", str(cache_dir), str(PDFKIT_TOOL), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
