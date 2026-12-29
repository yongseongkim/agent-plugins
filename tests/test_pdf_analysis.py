from __future__ import annotations

import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "plugins/pdf-analysis/skills/pdf-analysis/scripts"
HAS_MACOS_PDFKIT = sys.platform == "darwin" and bool(shutil.which("swift"))


def load_script(name: str):
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"pdf_analysis_{name}", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def run_cli(script_name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / f"{script_name}.py"), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def make_minimal_pdf(
    pages_text: list[str],
    *,
    title: str = "Test PDF",
    rotations: list[int] | None = None,
    crop_boxes: list[tuple[int, int, int, int] | None] | None = None,
) -> bytes:
    """외부 라이브러리 없이 유효한 다중 페이지 PDF 바이트를 생성한다."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []
    # 각 페이지가 /Parent로 참조할 object ID가 먼저 필요하므로 Pages 루트 슬롯을 비워 두고 페이지 생성 뒤에 채운다.
    pages_root_id = add_obj(b"")

    for idx, text in enumerate(pages_text):
        lines = text.splitlines() if text else []
        ops = ["BT", "/F1 11 Tf", "16 TL", "54 720 Td"]
        for i, line in enumerate(lines):
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"({escaped}) Tj" if i == 0 else f"T* ({escaped}) Tj")
        ops.append("ET")
        stream = ("\n".join(ops) + "\n").encode("latin-1") if lines else b""
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream"
        )
        extras = ""
        if rotations and idx < len(rotations) and rotations[idx]:
            extras += f" /Rotate {rotations[idx]}"
        if crop_boxes and idx < len(crop_boxes) and crop_boxes[idx] is not None:
            x0, y0, x1, y1 = crop_boxes[idx]
            extras += f" /CropBox [{x0} {y0} {x1} {y1}]"
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_root_id} 0 R "
                f"/MediaBox [0 0 612 792]{extras} "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_root_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_root_id} 0 R >>".encode("ascii"))
    info_id = add_obj(
        f"<< /Title ({title}) /Author (QA Team) /CreationDate (D:20260315090000Z) >>".encode("ascii")
    )

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)


def png_dimensions(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", f"Not a PNG file: {path}"
    width, height = struct.unpack(">II", raw[16:24])
    return width, height


class PdfEvidenceAndParsingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence_mod = load_script("pdf_evidence")
        cls.sheet_mod = load_script("contact_sheet")
        cls.inspect_mod = load_script("inspect_pages")

    def test_parses_dates_page_specs_and_crop_bounds(self):
        self.assertEqual(self.evidence_mod.parse_pdf_date("D:20260315090000Z"), "2026-03-15T09:00:00Z")
        self.assertEqual(self.evidence_mod.parse_pdf_date("D:20260315090000+09'00'"), "2026-03-15T00:00:00Z")
        self.assertEqual(self.evidence_mod.parse_pdf_date("2026-03-15T08:30:00"), "2026-03-15T08:30:00")
        self.assertEqual(self.evidence_mod.parse_pdf_date("2026-03-15T08:30:00.5Z"), "2026-03-15T08:30:00Z")

        self.assertEqual(self.sheet_mod.parse_page_spec("1, 3-5, 4", page_count=10), [1, 3, 4, 5])
        with self.assertRaises(ValueError):
            self.sheet_mod.parse_page_spec("0,1")
        with self.assertRaises(ValueError):
            self.sheet_mod.parse_page_spec("5-2")
        with self.assertRaises(ValueError):
            self.sheet_mod.parse_page_spec("11", page_count=10)

        crop = self.inspect_mod.parse_crop("0.1,0.2,0.5,0.4")
        self.assertEqual(crop, {"x": 0.1, "y": 0.2, "width": 0.5, "height": 0.4})
        for bad in ("0.8,0.2,0.5,0.4", "-0.1,0,0.5,0.5", "0,0,0,0.5", "0.1,0.2,0.3"):
            with self.assertRaises(ValueError):
                self.inspect_mod.parse_crop(bad)

    def test_build_evidence_document_classifies_scanned_pages_and_extracts_links(self):
        raw_extract = {
            "pageCount": 2,
            "metadata": {"title": "Ops Report", "author": "Analyst", "creationDate": "D:20260301120000Z"},
            "outline": [{"title": "Summary", "page": 1, "level": 1}],
            "pages": [
                {
                    "page": 1,
                    "widthPt": 612.0,
                    "heightPt": 792.0,
                    "text": "Q4 operating margin reached 19.2%. Source: https://example.com/q4-data",
                    "charCount": 60,
                    "links": [],
                },
                {
                    "page": 2,
                    "widthPt": 612.0,
                    "heightPt": 792.0,
                    "text": "Fig. 1",
                    "charCount": 5,
                    "links": [],
                },
            ],
        }
        doc = self.evidence_mod.build_evidence_document(
            pdf_id="ops-q4",
            file_name="ops-q4.pdf",
            file_bytes=b"%PDF-1.4\nfixture",
            raw_extract=raw_extract,
            extractor="fixture",
            scanned_threshold=20,
        )
        self.assertEqual(doc["pageCount"], 2)
        self.assertEqual(doc["metadata"]["publishedAt"], "2026-03-01T12:00:00Z")
        self.assertEqual(doc["coverage"]["textPages"], 1)
        self.assertEqual(doc["coverage"]["scannedPages"], [2])
        self.assertEqual(doc["links"], ["https://example.com/q4-data"])

    @unittest.skipUnless(HAS_MACOS_PDFKIT, "requires macOS Swift PDFKit")
    def test_macos_pdfkit_extract_contact_sheet_and_crop_roundtrip(self):
        pdf_bytes = make_minimal_pdf(
            [
                "Quarterly Revenue Summary: margin reached 19.2% in Q4.\nRef https://example.com/report",
                "",
            ],
            title="Quarterly Summary",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pdf_path = root / "sample.pdf"
            run_dir = root / "run"
            pdf_path.write_bytes(pdf_bytes)

            # 1. pdf_evidence.py 추출 및 지문 재사용 확인
            first = run_cli("pdf_evidence", str(pdf_path), "--out-dir", str(run_dir), "--pdf-id", "sample-q4")
            self.assertEqual(first.returncode, 0, msg=first.stderr)
            first_out = json.loads(first.stdout)
            self.assertFalse(first_out["reused"])
            self.assertEqual(first_out["pageCount"], 2)
            self.assertEqual(first_out["scannedPages"], [2])

            evidence = json.loads((run_dir / "evidence_pages.json").read_text(encoding="utf-8"))
            self.assertIn("19.2%", evidence["pages"][0]["text"])
            self.assertIn("https://example.com/report", evidence["links"])
            self.assertEqual(evidence["metadata"]["title"], "Quarterly Summary")

            second = run_cli("pdf_evidence", str(pdf_path), "--out-dir", str(run_dir), "--pdf-id", "sample-q4")
            self.assertEqual(second.returncode, 0, msg=second.stderr)
            self.assertTrue(json.loads(second.stdout)["reused"])

            # 2. contact_sheet.py 격자 시트 생성
            sheet_dir = run_dir / "visual/sheets"
            sheet_res = run_cli(
                "contact_sheet",
                str(pdf_path),
                "--pages",
                "1-2",
                "--cols",
                "2",
                "--rows",
                "1",
                "--out",
                str(sheet_dir),
            )
            self.assertEqual(sheet_res.returncode, 0, msg=sheet_res.stderr)
            sheets_manifest = json.loads((sheet_dir / "sheets.json").read_text(encoding="utf-8"))
            self.assertEqual(len(sheets_manifest["sheets"]), 1)
            sheet_png = sheet_dir / sheets_manifest["sheets"][0]["image"]
            sw, sh = png_dimensions(sheet_png)
            self.assertGreater(sw, 400)
            self.assertGreater(sh, 100)

            # 3. inspect_pages.py 원본 페이지 및 크롭 영역 고해상도 렌더링 비교
            full_dir = run_dir / "visual/full"
            crop_dir = run_dir / "visual/crop"
            full_res = run_cli(
                "inspect_pages",
                str(pdf_path),
                "--pages",
                "1",
                "--dpi",
                "144",
                "--question",
                "Check full page layout",
                "--out",
                str(full_dir),
            )
            self.assertEqual(full_res.returncode, 0, msg=full_res.stderr)
            full_manifest = json.loads((full_dir / "pages.json").read_text(encoding="utf-8"))
            fw, fh = png_dimensions(full_dir / full_manifest["pages"][0]["image"])

            crop_res = run_cli(
                "inspect_pages",
                str(pdf_path),
                "--pages",
                "1",
                "--dpi",
                "144",
                "--crop",
                "0.1,0.1,0.5,0.5",
                "--question",
                "Zoom into top-left text",
                "--out",
                str(crop_dir),
            )
            self.assertEqual(crop_res.returncode, 0, msg=crop_res.stderr)
            crop_manifest = json.loads((crop_dir / "pages.json").read_text(encoding="utf-8"))
            cw, ch = png_dimensions(crop_dir / crop_manifest["pages"][0]["image"])
            self.assertAlmostEqual(cw / fw, 0.5, delta=0.02)
            self.assertAlmostEqual(ch / fh, 0.5, delta=0.02)

    @unittest.skipUnless(HAS_MACOS_PDFKIT, "requires macOS Swift PDFKit")
    def test_macos_pdfkit_handles_rotated_cropbox_and_rejects_locked_pdf(self):
        # 1쪽: 90도 회전(가로 792x612), 2쪽: 작은 CropBox(500x600)
        pdf_bytes = make_minimal_pdf(
            ["Rotated landscape slide with sufficient text for extraction.", "Cropped page text content."],
            rotations=[90, 0],
            crop_boxes=[None, (56, 96, 556, 696)],
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            pdf_path = root / "rotated_crop.pdf"
            run_dir = root / "run"
            pdf_path.write_bytes(pdf_bytes)

            ev_res = run_cli("pdf_evidence", str(pdf_path), "--out-dir", str(run_dir))
            self.assertEqual(ev_res.returncode, 0, msg=ev_res.stderr)
            ev = json.loads((run_dir / "evidence_pages.json").read_text(encoding="utf-8"))
            # 90도 회전 페이지는 표시 폭(792) > 높이(612), 2쪽은 CropBox(500x600)로 보고돼야 한다.
            self.assertEqual((ev["pages"][0]["widthPt"], ev["pages"][0]["heightPt"]), (792.0, 612.0))
            self.assertEqual((ev["pages"][1]["widthPt"], ev["pages"][1]["heightPt"]), (500.0, 600.0))

            render_dir = run_dir / "visual/render"
            ren_res = run_cli(
                "inspect_pages",
                str(pdf_path),
                "--pages",
                "1,2",
                "--dpi",
                "72",
                "--question",
                "Check rotated and cropped output dimensions",
                "--out",
                str(render_dir),
            )
            self.assertEqual(ren_res.returncode, 0, msg=ren_res.stderr)
            ren_manifest = json.loads((render_dir / "pages.json").read_text(encoding="utf-8"))
            p1_w, p1_h = png_dimensions(render_dir / ren_manifest["pages"][0]["image"])
            p2_w, p2_h = png_dimensions(render_dir / ren_manifest["pages"][1]["image"])
            self.assertGreater(p1_w, p1_h)
            self.assertAlmostEqual(p1_w / p1_h, 792 / 612, delta=0.02)
            self.assertAlmostEqual(p2_w / p2_h, 500 / 600, delta=0.02)

            # 암호 잠금 PDF를 실제 PDFKit으로 생성해 pdf_evidence·inspect_pages가 명시 실패하는지 검증한다.
            locked_pdf = root / "locked.pdf"
            cache_dir = Path(tempfile.gettempdir()) / "pdf-analysis-swift-module-cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            lock_swift = (
                "import Foundation; import PDFKit; "
                f'let doc = PDFDocument(url: URL(fileURLWithPath: "{pdf_path}"))!; '
                f'doc.write(to: URL(fileURLWithPath: "{locked_pdf}"), withOptions: ['
                '.userPasswordOption: "secret", .ownerPasswordOption: "secret"])'
            )
            lock_res = subprocess.run(
                ["swift", "-module-cache-path", str(cache_dir), "-e", lock_swift],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(lock_res.returncode, 0, msg=lock_res.stderr)

            locked_ev = run_cli("pdf_evidence", str(locked_pdf))
            self.assertNotEqual(locked_ev.returncode, 0)
            self.assertIn("password-locked", locked_ev.stderr.lower())

            locked_ren = run_cli(
                "inspect_pages",
                str(locked_pdf),
                "--pages",
                "1",
                "--question",
                "Try locked page",
                "--out",
                str(root / "locked-out"),
            )
            self.assertNotEqual(locked_ren.returncode, 0)
            self.assertIn("password-locked", locked_ren.stderr.lower())


class PdfVerifyMarkdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("verify_markdown")

    def test_valid_citations_pass_and_invalid_ranges_or_lists_fail(self):
        good_md = """# Report Summary

1. Executive summary reports 19.2% margin [p.1-2].
2. Regional chart confirms EMEA 21.4% [p.4].
3. Code example `[p.99]` is ignored.

```text
[p.120] inside fenced block is ignored
```
"""
        ok_report = self.mod.verify_markdown(good_md, page_count=10, expected_count=3)
        self.assertTrue(ok_report["ok"], msg=ok_report)
        self.assertEqual(ok_report["stats"]["pageCitations"], 2)

        bad_md = """# Bad Summary

1. Invalid zero page [p.0].
2. Reversed range [p.8-5].
4. Exceeds page count [p.12].
"""
        bad_report = self.mod.verify_markdown(bad_md, page_count=10, expected_count=4)
        self.assertFalse(bad_report["ok"])
        codes = {issue["code"] for issue in bad_report["issues"]}
        self.assertIn("invalid-page-citation", codes)
        self.assertIn("reversed-page-range", codes)
        self.assertIn("page-exceeds-count", codes)
        self.assertIn("list-index-gap", codes)
        self.assertIn("expected-count-mismatch", codes)


if __name__ == "__main__":
    unittest.main()
