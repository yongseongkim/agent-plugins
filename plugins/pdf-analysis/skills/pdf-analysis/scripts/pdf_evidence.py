#!/usr/bin/env python3
"""PDF 파일의 페이지별 텍스트, 목차(outline), 링크, 메타데이터를 evidence_pages.json으로 정규화한다."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_pdf_common():
    spec = importlib.util.spec_from_file_location("_pdf_analysis_common", SCRIPT_DIR / "_pdf_common.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_PDF_COMMON = _load_pdf_common()

URL_RE = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
PDF_DATE_RE = re.compile(
    r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(Z|[+-]\d{2}'?\d{2}'?)?"
)
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATETIME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$"
)


def parse_pdf_date(value: Any) -> str | None:
    """PDF CreationDate(D:YYYYMMDD...) 또는 ISO-8601 문자열을 정규화한다."""
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if ISO_DATE_RE.fullmatch(raw):
        return raw
    iso_match = ISO_DATETIME_RE.fullmatch(raw)
    if iso_match:
        date_part, time_part, frac_part, tz_part = iso_match.groups()
        frac = f".{frac_part[:6].ljust(6, '0')}" if frac_part else ""
        tz_str = "+00:00" if tz_part == "Z" else (f"{tz_part[:3]}:{tz_part[3:]}" if tz_part and len(tz_part) == 5 else (tz_part or ""))
        try:
            dt = datetime.fromisoformat(f"{date_part}T{time_part}{frac}{tz_str}")
        except ValueError:
            return None
        if tz_part:
            return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        return dt.replace(microsecond=0).isoformat()
    match = PDF_DATE_RE.match(raw)
    if not match:
        return None
    year = match.group(1)
    month = match.group(2) or "01"
    day = match.group(3) or "01"
    hour = match.group(4)
    minute = match.group(5) or "00"
    second = match.group(6) or "00"
    tz_raw = match.group(7)
    if hour is None:
        return f"{year}-{month}-{day}"
    tz_str = "+00:00"
    if tz_raw and tz_raw != "Z":
        cleaned = tz_raw.replace("'", "")
        if len(cleaned) == 5:
            tz_str = f"{cleaned[:3]}:{cleaned[3:]}"
    try:
        dt = datetime.fromisoformat(f"{year}-{month}-{day}T{hour}:{minute}:{second}{tz_str}")
    except ValueError:
        return None
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def extract_urls(text: str) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for match in URL_RE.finditer(text or ""):
        candidate = match.group(0).rstrip(".,;:!?)")
        parts = urlsplit(candidate)
        if parts.scheme in {"http", "https"} and parts.hostname and candidate not in seen:
            seen.add(candidate)
            urls.append(candidate)
    return urls


class EncryptedPdfError(RuntimeError):
    """암호로 잠겨 있어 비인증 열람이 불가한 PDF일 때 발생한다."""


def _extract_with_pdfkit(pdf_path: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        out_json = Path(tmpdir) / "extract.json"
        res = _PDF_COMMON.run_pdfkit_swift("extract", str(pdf_path), str(out_json))
        if res.returncode != 0:
            err = res.stderr.strip() or "pdfkit_tool.swift extract failed"
            if "password-locked" in err.lower() or "encrypted" in err.lower():
                raise EncryptedPdfError(err)
            raise RuntimeError(err)
        return json.loads(out_json.read_text(encoding="utf-8"))


def _extract_with_pypdf(pdf_path: Path, module_name: str) -> dict[str, Any]:
    mod = importlib.import_module(module_name)
    reader = mod.PdfReader(str(pdf_path))
    if getattr(reader, "is_encrypted", False):
        decrypted = False
        try:
            decrypted = bool(reader.decrypt(""))
        except (OSError, RuntimeError, TypeError, ValueError):
            decrypted = False
        if not decrypted:
            raise EncryptedPdfError(f"PDF is password-locked or encrypted: {pdf_path}")
    raw_meta = reader.metadata or {}
    pages: list[dict[str, Any]] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        box = page.mediabox
        pages.append({
            "page": idx,
            "widthPt": float(box.width),
            "heightPt": float(box.height),
            "text": text,
            "charCount": len(text),
            "links": extract_urls(text),
        })
    return {
        "pageCount": len(pages),
        "metadata": {
            "title": raw_meta.get("/Title"),
            "author": raw_meta.get("/Author"),
            "subject": raw_meta.get("/Subject"),
            "creator": raw_meta.get("/Creator"),
            "creationDate": raw_meta.get("/CreationDate"),
            "modificationDate": raw_meta.get("/ModDate"),
        },
        "outline": [],
        "pages": pages,
    }


def _extract_with_fitz(pdf_path: Path) -> dict[str, Any]:
    fitz = importlib.import_module("fitz")
    with fitz.open(str(pdf_path)) as doc:
        if getattr(doc, "needs_pass", False):
            raise EncryptedPdfError(f"PDF is password-locked or encrypted: {pdf_path}")
        raw_meta = doc.metadata or {}
        outline = [
            {"title": str(title).strip(), "page": int(page_num) if page_num > 0 else None, "level": int(level)}
            for level, title, page_num in (doc.get_toc() or [])
            if str(title).strip()
        ]
        pages: list[dict[str, Any]] = []
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            rect = page.rect
            annot_links = [
                link["uri"]
                for link in page.get_links()
                if isinstance(link.get("uri"), str) and link["uri"].startswith(("http://", "https://"))
            ]
            combined_links = list(dict.fromkeys(annot_links + extract_urls(text)))
            pages.append({
                "page": idx,
                "widthPt": float(rect.width),
                "heightPt": float(rect.height),
                "text": text,
                "charCount": len(text),
                "links": combined_links,
            })
    return {
        "pageCount": len(pages),
        "metadata": {
            "title": raw_meta.get("title"),
            "author": raw_meta.get("author"),
            "subject": raw_meta.get("subject"),
            "creator": raw_meta.get("creator"),
            "creationDate": raw_meta.get("creationDate"),
            "modificationDate": raw_meta.get("modDate"),
        },
        "outline": outline,
        "pages": pages,
    }


def _extract_with_pdftotext(pdf_path: Path) -> dict[str, Any]:
    exe = shutil.which("pdftotext")
    if not exe:
        raise FileNotFoundError("pdftotext not found")
    res = subprocess.run([exe, "-layout", str(pdf_path), "-"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "pdftotext failed")
    raw_pages = res.stdout.split("\x0c")
    if raw_pages and not raw_pages[-1].strip():
        raw_pages = raw_pages[:-1]
    pages = []
    for idx, chunk in enumerate(raw_pages, start=1):
        text = chunk.strip()
        pages.append({
            "page": idx,
            "widthPt": None,
            "heightPt": None,
            "text": text,
            "charCount": len(text),
            "links": extract_urls(text),
        })
    return {"pageCount": len(pages), "metadata": {}, "outline": [], "pages": pages}


def extract_raw_pdf(pdf_path: Path, force_extractor: str | None = None) -> tuple[dict[str, Any], str]:
    """설치된 PDF 백엔드 중 하나를 사용해 원시 페이지 데이터를 추출한다."""
    backends = [
        ("fitz", lambda: _extract_with_fitz(pdf_path)),
        ("pdfkit", lambda: _extract_with_pdfkit(pdf_path)),
        ("pypdf", lambda: _extract_with_pypdf(pdf_path, "pypdf")),
        ("PyPDF2", lambda: _extract_with_pypdf(pdf_path, "PyPDF2")),
        ("pdftotext", lambda: _extract_with_pdftotext(pdf_path)),
    ]
    if force_extractor:
        backends = [(name, fn) for name, fn in backends if name == force_extractor]
        if not backends:
            raise ValueError(f"Unknown extractor '{force_extractor}'")

    errors: list[str] = []
    for name, loader in backends:
        try:
            return loader(), name
        except EncryptedPdfError:
            raise
        except (ImportError, FileNotFoundError) as exc:
            errors.append(f"{name}: {exc}")
            continue
        except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{name}: {exc}")
            continue
    raise RuntimeError("No working PDF extractor available (" + "; ".join(errors) + ")")


def build_evidence_document(
    *,
    pdf_id: str,
    file_name: str,
    file_bytes: bytes,
    raw_extract: dict[str, Any],
    extractor: str,
    scanned_threshold: int = 40,
) -> dict[str, Any]:
    """원시 PDF 추출 결과를 evidence_pages.json 표준 구조로 정규화한다."""
    fingerprint = hashlib.sha256(file_bytes).hexdigest()
    raw_meta = raw_extract.get("metadata") or {}
    published_at = parse_pdf_date(raw_meta.get("creationDate") or raw_meta.get("modificationDate"))
    metadata = {
        "title": (str(raw_meta.get("title") or "").strip() or None),
        "author": (str(raw_meta.get("author") or "").strip() or None),
        "subject": (str(raw_meta.get("subject") or "").strip() or None),
        "creator": (str(raw_meta.get("creator") or "").strip() or None),
        "publishedAt": published_at,
    }

    pages: list[dict[str, Any]] = []
    scanned_pages: list[int] = []
    text_pages = 0
    all_links: list[str] = []
    seen_links: set[str] = set()

    for entry in raw_extract.get("pages") or []:
        page_num = int(entry["page"])
        text = str(entry.get("text") or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        char_count = len(re.sub(r"\s+", "", text))
        status = "text" if char_count >= scanned_threshold else "empty-or-scanned"
        if status == "text":
            text_pages += 1
        else:
            scanned_pages.append(page_num)

        page_links = list(dict.fromkeys(list(entry.get("links") or []) + extract_urls(text)))
        for link in page_links:
            if link not in seen_links:
                seen_links.add(link)
                all_links.append(link)

        pages.append({
            "page": page_num,
            "widthPt": entry.get("widthPt"),
            "heightPt": entry.get("heightPt"),
            "status": status,
            "charCount": char_count,
            "text": text,
            "links": page_links,
        })

    outline = list(raw_extract.get("outline") or [])
    page_count = int(raw_extract.get("pageCount") or len(pages))

    return {
        "pdfId": pdf_id,
        "fileName": file_name,
        "inputFingerprint": fingerprint,
        "extractor": extractor,
        "pageCount": page_count,
        "metadata": metadata,
        "outline": outline,
        "coverage": {
            "pageCount": page_count,
            "textPages": text_pages,
            "scannedPages": scanned_pages,
            "outlineCount": len(outline),
            "scannedThresholdChars": scanned_threshold,
        },
        "links": all_links,
        "pages": pages,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf_path", type=Path, help="Path to local PDF document")
    parser.add_argument("--out-dir", type=Path, help="Working directory to write evidence_pages.json (default: stdout)")
    parser.add_argument("--pdf-id", help="Stable identifier for this PDF (default: filename stem)")
    parser.add_argument(
        "--scanned-threshold",
        type=int,
        default=40,
        help="Minimum non-whitespace characters for a page to be classified as text (default: 40)",
    )
    parser.add_argument("--extractor", help="Force a specific extractor (fitz, pdfkit, pypdf, PyPDF2, pdftotext)")
    parser.add_argument("--force", action="store_true", help="Rebuild evidence_pages.json even if fingerprint matches")
    args = parser.parse_args()

    if not args.pdf_path.is_file():
        parser.exit(2, f"PDF file not found: {args.pdf_path}\n")
    if args.scanned_threshold < 0:
        parser.exit(2, "--scanned-threshold must be nonnegative\n")

    pdf_id = (args.pdf_id or args.pdf_path.stem).strip() or "document"
    file_bytes = args.pdf_path.read_bytes()
    fingerprint = hashlib.sha256(file_bytes).hexdigest()

    if args.out_dir and not args.force:
        existing_path = args.out_dir / "evidence_pages.json"
        if existing_path.is_file():
            try:
                existing = json.loads(existing_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                existing = None
            if (
                isinstance(existing, dict)
                and existing.get("pdfId") == pdf_id
                and existing.get("inputFingerprint") == fingerprint
            ):
                sys.stdout.write(
                    json.dumps(
                        {
                            "ok": True,
                            "reused": True,
                            "pdfId": pdf_id,
                            "pageCount": existing.get("pageCount"),
                            "evidenceFile": str(existing_path),
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n"
                )
                return

    try:
        raw_extract, extractor = extract_raw_pdf(args.pdf_path, force_extractor=args.extractor)
        evidence = build_evidence_document(
            pdf_id=pdf_id,
            file_name=args.pdf_path.name,
            file_bytes=file_bytes,
            raw_extract=raw_extract,
            extractor=extractor,
            scanned_threshold=args.scanned_threshold,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out_path = args.out_dir / "evidence_pages.json"
        out_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sys.stdout.write(
            json.dumps(
                {
                    "ok": True,
                    "reused": False,
                    "pdfId": pdf_id,
                    "extractor": extractor,
                    "pageCount": evidence["pageCount"],
                    "textPages": evidence["coverage"]["textPages"],
                    "scannedPages": evidence["coverage"]["scannedPages"],
                    "evidenceFile": str(out_path),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
    else:
        sys.stdout.write(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
