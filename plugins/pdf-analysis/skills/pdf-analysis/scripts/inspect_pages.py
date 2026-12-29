#!/usr/bin/env python3
"""특정 PDF 페이지 또는 정규화 크롭 영역(0..1)을 고해상도 PNG로 추출해 pages.json을 기록한다."""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import math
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
parse_crop = _PDF_COMMON.parse_crop
parse_page_spec = _PDF_COMMON.parse_page_spec


def _render_with_fitz(
    pdf: Path,
    pages: list[int],
    dpi: float,
    out_dir: Path,
    crop: dict[str, float] | None,
) -> dict[str, Any]:
    fitz = importlib.import_module("fitz")
    rendered: list[dict[str, Any]] = []
    with fitz.open(str(pdf)) as doc:
        if getattr(doc, "needs_pass", False):
            raise RuntimeError(f"PDF is password-locked or encrypted: {pdf}")
        page_count = len(doc)
        for num in pages:
            if num > page_count:
                raise ValueError(f"Page {num} exceeds document page count ({page_count})")
            page = doc[num - 1]
            clip = None
            if crop is not None:
                r = page.rect
                clip = fitz.Rect(
                    r.x0 + r.width * crop["x"],
                    r.y0 + r.height * crop["y"],
                    r.x0 + r.width * (crop["x"] + crop["width"]),
                    r.y0 + r.height * (crop["y"] + crop["height"]),
                )
            pix = page.get_pixmap(dpi=round(dpi), clip=clip, alpha=False)
            suffix = "-crop" if crop is not None else ""
            filename = f"page-{num:04d}{suffix}.png"
            pix.save(str(out_dir / filename))
            rendered.append({
                "page": num,
                "image": filename,
                "widthPx": pix.width,
                "heightPx": pix.height,
                "dpi": dpi,
                "crop": crop,
            })
    return {"pageCount": page_count, "dpi": dpi, "crop": crop, "pages": rendered}


def inspect_pages(
    pdf_path: Path,
    *,
    page_spec: str,
    question: str,
    out_dir: Path,
    dpi: float = 220.0,
    crop: str | dict[str, Any] | None = None,
) -> dict[str, Any]:
    """지정한 PDF 페이지(또는 크롭 영역)를 고해상도 PNG로 저장하고 pages.json을 반환한다."""
    pdf = pdf_path.resolve(strict=True)
    if not question.strip():
        raise ValueError("Specify --question describing what the rendered pages should verify")
    if not math.isfinite(dpi) or dpi < 36 or dpi > 600:
        raise ValueError("--dpi must be between 36 and 600")
    crop_box = parse_crop(crop)
    pages = parse_page_spec(page_spec)
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] | None = None
    errors: list[str] = []

    try:
        swift_args = [
            "render",
            str(pdf),
            str(out_dir),
            ",".join(str(p) for p in pages),
            str(dpi),
        ]
        if crop_box is not None:
            swift_args.append(f"{crop_box['x']},{crop_box['y']},{crop_box['width']},{crop_box['height']}")
        res = _PDF_COMMON.run_pdfkit_swift(*swift_args)
        if res.returncode == 0:
            manifest = json.loads(res.stdout)
        else:
            err = res.stderr.strip()
            if "password-locked" in err.lower() or "encrypted" in err.lower():
                raise RuntimeError(err)
            errors.append(f"pdfkit: {err}")
    except FileNotFoundError as exc:
        errors.append(f"pdfkit: {exc}")

    if manifest is None:
        try:
            manifest = _render_with_fitz(pdf, pages, dpi, out_dir, crop_box)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            errors.append(f"fitz: {exc}")

    if manifest is None:
        raise RuntimeError("No working PDF page renderer available (" + "; ".join(errors) + ")")

    manifest["pdf"] = str(pdf)
    manifest["question"] = question.strip()
    (out_dir / "pages.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf_path", type=Path, help="Path to local PDF document")
    parser.add_argument("--pages", required=True, help="1-based page list/ranges such as '4,9' or '10-12'")
    parser.add_argument("--question", required=True, help="Concrete visual question to answer from these pages")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for PNGs and pages.json")
    parser.add_argument("--dpi", type=float, default=220.0, help="Render DPI (36..600, default: 220)")
    parser.add_argument("--crop", help="Optional normalized top-left crop x,y,width,height in 0..1")
    args = parser.parse_args()

    try:
        manifest = inspect_pages(
            args.pdf_path,
            page_spec=args.pages,
            question=args.question,
            out_dir=args.out,
            dpi=args.dpi,
            crop=args.crop,
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    sys.stdout.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
