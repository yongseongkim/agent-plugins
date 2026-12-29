#!/usr/bin/env python3
"""PDF 페이지 범위를 p.N 헤더가 붙은 격자 이미지(contact sheet)로 렌더링한다."""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_pdf_common():
    spec = importlib.util.spec_from_file_location("_pdf_analysis_common", SCRIPT_DIR / "_pdf_common.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_PDF_COMMON = _load_pdf_common()
parse_page_spec = _PDF_COMMON.parse_page_spec


def build_contact_sheets(
    pdf_path: Path,
    *,
    out_dir: Path,
    page_spec: str | None = None,
    cols: int = 2,
    rows: int = 3,
    width: int = 1600,
) -> dict[str, Any]:
    """macOS PDFKit 헬퍼로 PDF 페이지 격자 시트(sheet-001.png...)와 sheets.json을 생성한다."""
    pdf = pdf_path.resolve(strict=True)
    if cols < 1 or rows < 1:
        raise ValueError("--cols and --rows must be >= 1")
    if width < 400:
        raise ValueError("--width must be >= 400")

    if page_spec is None:
        extract_script = SCRIPT_DIR / "pdf_evidence.py"
        probe = subprocess.run(
            [sys.executable, str(extract_script), str(pdf)],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode != 0:
            raise RuntimeError(probe.stderr.strip() or "Failed to probe PDF page count")
        page_count = int(json.loads(probe.stdout)["pageCount"])
        pages = list(range(1, page_count + 1))
    else:
        pages = parse_page_spec(page_spec)

    out_dir.mkdir(parents=True, exist_ok=True)
    pages_csv = ",".join(str(p) for p in pages)
    try:
        res = _PDF_COMMON.run_pdfkit_swift(
            "sheet",
            str(pdf),
            str(out_dir),
            pages_csv,
            str(cols),
            str(rows),
            str(width),
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Contact sheet rendering currently requires macOS Swift PDFKit (pdfkit_tool.swift). "
            "On Linux, render pages with pdftoppm or inspect pages directly with a document viewer."
        ) from exc
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "pdfkit_tool.swift sheet failed")

    manifest = json.loads(res.stdout)
    manifest["pdf"] = str(pdf)
    manifest["requestedPages"] = pages
    (out_dir / "sheets.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf_path", type=Path, help="Path to local PDF document")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for sheet PNGs and sheets.json")
    parser.add_argument("--pages", help="Page range/list such as '1-12' or '1,4,7-10' (default: all pages)")
    parser.add_argument("--cols", type=int, default=2, help="Grid columns per sheet (default: 2)")
    parser.add_argument("--rows", type=int, default=3, help="Grid rows per sheet (default: 3)")
    parser.add_argument("--width", type=int, default=1600, help="Sheet width in pixels (default: 1600)")
    args = parser.parse_args()

    try:
        manifest = build_contact_sheets(
            args.pdf_path,
            out_dir=args.out,
            page_spec=args.pages,
            cols=args.cols,
            rows=args.rows,
            width=args.width,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    sys.stdout.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
