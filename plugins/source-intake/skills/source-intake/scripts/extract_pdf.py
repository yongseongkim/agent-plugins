#!/usr/bin/env python3
"""로컬 PDF에서 페이지별 텍스트([p.N])와 메타데이터를 추출해 pdf:<sha256_16> 초안을 생성한다."""
from __future__ import annotations

import argparse
import importlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    SCHEMA_VERSION,
    build_objective_summary,
    extract_urls,
    normalize_markdown,
    normalize_url,
    parse_any_date,
    sha256_hex,
    sha256_text,
    utc_now_iso,
    write_intake_bundle,
)

FALLBACK_GUIDANCE = (
    "No local PDF text parser (pypdf, PyPDF2, PyMuPDF/fitz, pdfplumber, or pdftotext) is available. "
    "Read the PDF pages directly with the agent's document reader, record page text under [p.N] headings "
    "in content.md, fill visualEvidence[] for charts/tables, and run validate_source_item.py."
)


def _extract_with_pypdf(pdf_path: Path, module_name: str) -> tuple[list[str], dict[str, Any]]:
    mod = importlib.import_module(module_name)
    reader = mod.PdfReader(str(pdf_path))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    raw_meta = reader.metadata or {}
    meta = {
        "title": raw_meta.get("/Title") or getattr(raw_meta, "title", None),
        "author": raw_meta.get("/Author") or getattr(raw_meta, "author", None),
        "publishedAt": raw_meta.get("/CreationDate") or raw_meta.get("/ModDate"),
    }
    return pages, meta


def _extract_with_fitz(pdf_path: Path) -> tuple[list[str], dict[str, Any]]:
    fitz = importlib.import_module("fitz")
    with fitz.open(str(pdf_path)) as doc:
        pages = [(page.get_text("text") or "").strip() for page in doc]
        raw_meta = doc.metadata or {}
        meta = {
            "title": raw_meta.get("title"),
            "author": raw_meta.get("author"),
            "publishedAt": raw_meta.get("creationDate") or raw_meta.get("modDate"),
        }
    return pages, meta


def _extract_with_pdfplumber(pdf_path: Path) -> tuple[list[str], dict[str, Any]]:
    pdfplumber = importlib.import_module("pdfplumber")
    with pdfplumber.open(str(pdf_path)) as pdf:
        pages = [(page.extract_text() or "").strip() for page in pdf.pages]
        raw_meta = pdf.metadata or {}
        meta = {
            "title": raw_meta.get("Title"),
            "author": raw_meta.get("Author"),
            "publishedAt": raw_meta.get("CreationDate") or raw_meta.get("ModDate"),
        }
    return pages, meta


def _extract_with_pdftotext(pdf_path: Path) -> tuple[list[str], dict[str, Any]]:
    exe = shutil.which("pdftotext")
    if not exe:
        raise FileNotFoundError("pdftotext not found")
    res = subprocess.run(
        [exe, "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "pdftotext failed")
    raw_pages = res.stdout.split("\x0c")
    if raw_pages and not raw_pages[-1].strip():
        raw_pages = raw_pages[:-1]
    pages = [page.strip() for page in raw_pages]
    return pages, {}


def extract_pdf_pages(pdf_path: Path, *, force_fallback: bool = False) -> tuple[list[str] | None, dict[str, Any], str | None]:
    """설치된 경량 PDF 파서를 순서대로 시도해 (페이지 텍스트 목록, 메타데이터, 파서명)을 반환한다."""
    if force_fallback:
        return None, {}, None

    attempts = (
        ("pypdf", lambda: _extract_with_pypdf(pdf_path, "pypdf")),
        ("PyPDF2", lambda: _extract_with_pypdf(pdf_path, "PyPDF2")),
        ("fitz", lambda: _extract_with_fitz(pdf_path)),
        ("pdfplumber", lambda: _extract_with_pdfplumber(pdf_path)),
        ("pdftotext", lambda: _extract_with_pdftotext(pdf_path)),
    )
    for name, loader in attempts:
        try:
            pages, meta = loader()
            return pages, meta, name
        except (ImportError, FileNotFoundError):
            continue
        except (OSError, RuntimeError, ValueError) as exc:
            # 특정 파서가 PDF 구문을 읽지 못하면 오류를 알리고 다음 파서로 넘긴다.
            sys.stderr.write(f"warning: PDF extractor '{name}' failed: {exc}\n")
            continue
    return None, {}, None


def build_pdf_intake(
    *,
    file_name: str,
    file_bytes: bytes,
    pages: list[str] | None,
    pdf_metadata: dict[str, Any] | None = None,
    extractor: str | None = None,
    canonical_url: str | None = None,
    publisher: str | None = None,
    language: str | None = None,
    fetched_at: str | None = None,
) -> tuple[dict[str, Any], str, bool]:
    """PDF 바이트와 페이지별 텍스트(또는 폴백 상태)로 source_item.json 초안과 content.md를 생성한다."""
    pdf_sha = sha256_hex(file_bytes)
    source_key = f"pdf:{pdf_sha[:16]}"
    resolved_url = normalize_url(canonical_url) if canonical_url else None
    meta = pdf_metadata or {}

    raw_title = str(meta.get("title") or "").strip()
    title = raw_title or Path(file_name).stem.replace("_", " ").replace("-", " ").strip() or file_name
    author = str(meta.get("author") or "").strip() or None
    published_at = parse_any_date(meta.get("publishedAt"))

    fallback_required = pages is None
    sections: list[dict[str, Any]] = []
    unverified: list[str] = []
    md_lines = [f"# {title}", "", f"- Source file: `{file_name}`"]
    if resolved_url:
        md_lines.append(f"- Canonical URL: {resolved_url}")
    if author:
        md_lines.append(f"- Author: {author}")
    if published_at:
        md_lines.append(f"- Published: {published_at}")
    md_lines.append("")

    all_text_parts: list[str] = []
    if pages is None:
        unverified.append(FALLBACK_GUIDANCE)
        md_lines.extend([
            "## Extraction Fallback Required",
            "",
            FALLBACK_GUIDANCE,
            "",
        ])
        page_count: int | None = None
    else:
        page_count = len(pages)
        for page_num, raw_text in enumerate(pages, start=1):
            cleaned = re.sub(r"\r\n?", "\n", raw_text or "").strip()
            md_lines.append(f"## [p.{page_num}]")
            md_lines.append("")
            if cleaned:
                md_lines.append(cleaned)
                all_text_parts.append(cleaned)
                first_summary = build_objective_summary([cleaned], fallback=cleaned[:240], max_sentences=2)
                sections.append({
                    "location": f"p.{page_num}",
                    "heading": f"Page {page_num}",
                    "summary": first_summary,
                    "evidence": [f"p.{page_num}"],
                })
            else:
                note = f"p.{page_num}: No embedded text extracted; inspect page directly for scanned text, charts, or tables."
                unverified.append(note)
                md_lines.append(f"_{note}_")
            md_lines.append("")

        if page_count == 0:
            unverified.append("PDF reported 0 pages; inspect the file directly.")
        elif not all_text_parts:
            fallback_required = True
            unverified.append(
                "All PDF pages lacked extractable embedded text; read pages directly with a document reader."
            )
        else:
            unverified.append(
                "Charts, tables, and embedded figures in PDF pages require direct visual inspection before citing visual numbers."
            )

    content_md = normalize_markdown("\n".join(md_lines))
    links = extract_urls("\n".join(all_text_parts), exclude=[resolved_url] if resolved_url else ())

    if sections:
        summary = build_objective_summary(
            [sec["summary"] for sec in sections[:3]],
            fallback=f"Extracted text from {file_name} ({page_count} pages).",
            max_sentences=4,
        )
    else:
        summary = f"Draft intake record for local PDF '{file_name}'. Direct page inspection is required to populate factual content."

    source_item: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "sourceKey": source_key,
        "sourceType": "pdf_report",
        "canonicalUrl": resolved_url,
        "title": title,
        "author": author,
        "channelOrPublisher": publisher.strip() if publisher else None,
        "publishedAt": published_at,
        "fetchedAt": fetched_at or utc_now_iso(),
        "language": language.strip().lower() if language else None,
        "contentFile": "content.md",
        "payloadSha256": sha256_text(content_md),
        "summary": summary,
        "sections": sections,
        "visualEvidence": [],
        "claims": [],
        "links": links,
        "unverified": unverified,
        "sourceMeta": {
            "pdf": {
                "pageCount": page_count,
                "fileName": file_name,
                "extractor": extractor,
            }
        },
    }
    return source_item, content_md, fallback_required


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf_path", type=Path, help="Path to local PDF file")
    parser.add_argument("--canonical-url", help="Optional public URL where the PDF was published")
    parser.add_argument("--publisher", help="Optional publisher or organization name")
    parser.add_argument("--language", help="Optional ISO language code (e.g. ko, en)")
    parser.add_argument("--out-dir", type=Path, help="Directory to write source_item.json and content.md")
    parser.add_argument("--force-fallback", action="store_true", help="Skip local PDF parsers and emit fallback draft")
    args = parser.parse_args()

    if not args.pdf_path.is_file():
        parser.exit(2, f"PDF file not found: {args.pdf_path}\n")

    try:
        file_bytes = args.pdf_path.read_bytes()
        pages, pdf_meta, extractor = extract_pdf_pages(args.pdf_path, force_fallback=args.force_fallback)
        source_item, content_md, fallback_required = build_pdf_intake(
            file_name=args.pdf_path.name,
            file_bytes=file_bytes,
            pages=pages,
            pdf_metadata=pdf_meta,
            extractor=extractor,
            canonical_url=args.canonical_url,
            publisher=args.publisher,
            language=args.language,
        )
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    if args.out_dir:
        item_path, content_path = write_intake_bundle(args.out_dir, source_item, content_md)
        result = {
            "ok": True,
            "sourceKey": source_item["sourceKey"],
            "extractor": extractor,
            "pageCount": source_item["sourceMeta"]["pdf"]["pageCount"],
            "fallbackRequired": fallback_required,
            "guidance": FALLBACK_GUIDANCE if fallback_required else None,
            "sourceItem": str(item_path),
            "contentFile": str(content_path),
        }
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    else:
        payload = {
            "fallbackRequired": fallback_required,
            "guidance": FALLBACK_GUIDANCE if fallback_required else None,
            "sourceItem": source_item,
        }
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
