import io
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/generate-icon/skills/generate-icon/scripts"


def _paeth_predictor(a, b, c):
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def make_png(width, height, rgba_pixels, *, filter_type=0, color_type=6):
    """Build a valid 8-bit PNG in memory without external libraries."""
    if color_type == 6:
        bpp = 4
        rows = [
            bytes(channel for r, g, b, a in rgba_pixels[y * width:(y + 1) * width] for channel in (r, g, b, a))
            for y in range(height)
        ]
    elif color_type == 2:
        bpp = 3
        rows = [
            bytes(channel for r, g, b, _ in rgba_pixels[y * width:(y + 1) * width] for channel in (r, g, b))
            for y in range(height)
        ]
    else:
        raise ValueError(f"Unsupported test color_type: {color_type}")

    raw = bytearray()
    prev = bytes(width * bpp)
    for row in rows:
        raw.append(filter_type)
        if filter_type == 0:
            raw.extend(row)
        elif filter_type == 1:
            for i, value in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                raw.append((value - left) & 0xFF)
        elif filter_type == 2:
            for i, value in enumerate(row):
                raw.append((value - prev[i]) & 0xFF)
        elif filter_type == 3:
            for i, value in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                raw.append((value - ((left + prev[i]) // 2)) & 0xFF)
        elif filter_type == 4:
            for i, value in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                up_left = prev[i - bpp] if i >= bpp else 0
                raw.append((value - _paeth_predictor(left, up, up_left)) & 0xFF)
        else:
            raise ValueError(f"Unsupported filter_type: {filter_type}")
        prev = row

    def chunk(tag, payload):
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw)))
        + chunk(b"IEND", b"")
    )


def make_centered_square_png(size, *, bg=(255, 255, 255, 255), fg=(16, 185, 129, 255), ratio=0.62, filter_type=0):
    margin = round(size * (1.0 - ratio) / 2.0)
    end = size - margin
    pixels = []
    for y in range(size):
        for x in range(size):
            if margin <= x < end and margin <= y < end:
                pixels.append(fg)
            else:
                pixels.append(bg)
    return make_png(size, size, pixels, filter_type=filter_type)


def make_transparent_symbol_png(size, *, fg=(16, 185, 129, 255), inset=1):
    pixels = []
    for y in range(size):
        for x in range(size):
            # Rounded-corner look: leave the 4 corner pixels transparent while filling tightly.
            in_bounds = inset <= x < size - inset and inset <= y < size - inset
            is_corner = (x in (0, size - 1)) and (y in (0, size - 1))
            if in_bounds and not is_corner:
                pixels.append(fg)
            else:
                pixels.append((0, 0, 0, 0))
    return make_png(size, size, pixels)


SAMPLE_SYMBOL_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <defs>
    <linearGradient id="brand" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#10B981"/>
      <stop offset="100%" stop-color="#0EA5E9"/>
    </linearGradient>
    <linearGradient id="brand2" x1="0" y1="64" x2="64" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0EA5E9"/>
      <stop offset="100%" stop-color="#6366F1"/>
    </linearGradient>
  </defs>
  <path d="M8 16C8 11.58 11.58 8 16 8H48C52.42 8 56 11.58 56 16V48C56 52.42 52.42 56 48 56H16C11.58 56 8 52.42 8 48V16Z M24 20V44L44 32L24 20Z" fill="url(#brand)" fill-rule="evenodd"/>
  <circle cx="50" cy="14" r="4" fill="url(#brand2)"/>
</svg>
"""


class GenerateIconScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))

    def test_scope_svg_ids_rewrites_all_references_without_partial_prefix_corruption(self):
        import _icon_common

        scoped = _icon_common.scope_svg_ids(SAMPLE_SYMBOL_SVG, "v0_")
        self.assertIn('id="v0_brand"', scoped)
        self.assertIn('id="v0_brand2"', scoped)
        self.assertIn('url(#v0_brand)', scoped)
        self.assertIn('url(#v0_brand2)', scoped)
        self.assertNotIn('id="brand"', scoped)
        self.assertNotIn('url(#brand)', scoped)
        self.assertNotIn('v0_brand22', scoped)

    def test_build_app_icon_svg_preserves_root_attributes_and_centers_safe_area(self):
        import _icon_common

        wrapped = _icon_common.build_app_icon_svg(SAMPLE_SYMBOL_SVG, bg_color="#ffffff", safe_ratio=0.62)
        root = ET.fromstring(wrapped)
        self.assertEqual(root.attrib["viewBox"], "0 0 100 100")

        children = list(root)
        self.assertEqual(children[0].tag.split("}")[-1], "rect")
        self.assertEqual(children[0].attrib["fill"], "#FFFFFF")
        self.assertEqual(children[0].attrib["width"], "100")
        self.assertEqual(children[0].attrib["height"], "100")

        inner = children[1]
        self.assertEqual(inner.tag.split("}")[-1], "svg")
        self.assertEqual(inner.attrib["viewBox"], "0 0 64 64")
        self.assertEqual(inner.attrib["fill"], "none")
        self.assertAlmostEqual(float(inner.attrib["x"]), 19.0, places=3)
        self.assertAlmostEqual(float(inner.attrib["y"]), 19.0, places=3)
        self.assertAlmostEqual(float(inner.attrib["width"]), 62.0, places=3)
        self.assertAlmostEqual(float(inner.attrib["height"]), 62.0, places=3)

        wrapped_html = _icon_common.wrap_svg_as_html(wrapped, 192, 192, background="#FFFFFF")
        self.assertIn("width:192px;height:192px", wrapped_html)
        self.assertIn("body>svg{display:block;width:192px;height:192px;}", wrapped_html)

    def test_render_sheet_html_only_scopes_ids_uniquely_across_variants_and_contexts(self):
        import render_sheet

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            a_svg = tmp_dir / "a.svg"
            b_svg = tmp_dir / "b.svg"
            a_svg.write_text(SAMPLE_SYMBOL_SVG, encoding="utf-8")
            b_svg.write_text(SAMPLE_SYMBOL_SVG, encoding="utf-8")
            out_html = tmp_dir / "sheet.html"

            rc = render_sheet.main([
                "--title", "Round 1 <Test>",
                "--brand", "Highlight & Co",
                "--app-bg", "#FFFFFF",
                "--html-only",
                "--out", str(out_html),
                f"A:Hero:{a_svg}",
                f"B:Spark:{b_svg}",
            ])
            self.assertEqual(rc, 0)
            html_text = out_html.read_text(encoding="utf-8")
            self.assertIn("Round 1 &lt;Test&gt;", html_text)
            self.assertIn("Highlight &amp; Co", html_text)
            # Every rendered SVG instance must have distinct IDs so gradients never collide.
            import re
            ids = re.findall(r'\bid="([^"]+)"', html_text)
            self.assertGreaterEqual(len(ids), 16)
            self.assertEqual(len(ids), len(set(ids)))

    def test_svg_audit_catches_mask_filter_background_rect_and_passes_clean_symbol(self):
        import verify_icons

        clean = verify_icons.audit_svg(SAMPLE_SYMBOL_SVG, surface="symbol")
        self.assertEqual(clean.errors, [])
        self.assertEqual(sorted(clean.info["defsIds"]), ["brand", "brand2"])

        with_mask = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <defs><mask id="m"><rect width="64" height="64" fill="#fff"/></mask></defs>
          <rect width="64" height="64" fill="#10B981" mask="url(#m)"/>
        </svg>"""
        masked = verify_icons.audit_svg(with_mask, surface="symbol")
        self.assertTrue(any("mask" in e.lower() for e in masked.errors))

        with_filter = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <defs><filter id="s"><feDropShadow dx="0" dy="2" stdDeviation="2"/></filter></defs>
          <circle cx="32" cy="32" r="24" fill="#10B981" filter="url(#s)"/>
        </svg>"""
        filtered = verify_icons.audit_svg(with_filter, surface="symbol")
        self.assertTrue(any("filter" in e.lower() or "shadow" in e.lower() for e in filtered.errors))

        with_bg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <rect x="0" y="0" width="64" height="64" fill="#FFFFFF"/>
          <circle cx="32" cy="32" r="20" fill="#10B981"/>
        </svg>"""
        bg_res = verify_icons.audit_svg(with_bg, surface="symbol")
        self.assertTrue(any("background" in e.lower() or "rect" in e.lower() for e in bg_res.errors))

        with_white_overlay = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <circle cx="32" cy="32" r="26" fill="#10B981"/>
          <path d="M24 20V44L44 32Z" fill="#FFFFFF"/>
        </svg>"""
        warn_res = verify_icons.audit_svg(with_white_overlay, surface="symbol")
        self.assertEqual(warn_res.errors, [])
        self.assertTrue(any("white" in w.lower() or "#ffffff" in w.lower() for w in warn_res.warnings))

        allowed_res = verify_icons.audit_svg(with_white_overlay, surface="symbol", allow_white_fill=True)
        self.assertEqual(allowed_res.warnings, [])

    def test_png_decoder_handles_all_five_png_filters_and_detects_surface_violations(self):
        import verify_icons

        for filter_type in range(5):
            with self.subTest(filter_type=filter_type):
                png = make_centered_square_png(64, filter_type=filter_type)
                decoded = verify_icons.decode_png(png)
                self.assertEqual((decoded.width, decoded.height), (64, 64))
                res = verify_icons.audit_png(png, expected_size=(64, 64), mode="app", bg_color="#FFFFFF")
                self.assertEqual(res.errors, [])
                self.assertEqual(res.warnings, [])

        # Transparent corners on an app icon must fail.
        trans_app = make_transparent_symbol_png(180)
        bad_app = verify_icons.audit_png(trans_app, expected_size=(180, 180), mode="app", bg_color="#FFFFFF")
        self.assertTrue(bad_app.errors)

        # Clipped content touching pixel 0 must fail on app icons.
        clipped = make_centered_square_png(180, ratio=1.0)
        clipped_res = verify_icons.audit_png(clipped, expected_size=(180, 180), mode="app", bg_color="#FFFFFF")
        self.assertTrue(clipped_res.errors)

        # Padded app icon mistakenly placed into transparent favicon must fail corner alpha check.
        opaque_fav = make_centered_square_png(48, bg=(255, 255, 255, 255))
        bad_fav = verify_icons.audit_png(opaque_fav, expected_size=(48, 48), mode="transparent")
        self.assertTrue(bad_fav.errors)

    def test_export_web_icons_and_verify_web_roundtrip_for_standard_and_nextjs_layouts(self):
        import export_web_icons
        import verify_icons

        def fake_renderer(html_text, out_png, width, height, *, scale=1, transparent=True, browser=None):
            if transparent:
                data = make_transparent_symbol_png(width)
            else:
                data = make_centered_square_png(width, bg=(255, 255, 255, 255), ratio=0.62)
            out_png.parent.mkdir(parents=True, exist_ok=True)
            out_png.write_bytes(data)
            return out_png

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            symbol = tmp_dir / "symbol.svg"
            symbol.write_text(SAMPLE_SYMBOL_SVG, encoding="utf-8")

            std_dir = tmp_dir / "public"
            export_web_icons.export_web_icons(
                symbol_path=symbol,
                layout="standard",
                out_dir=std_dir,
                renderer=fake_renderer,
            )
            std_audit = verify_icons.audit_web_project(std_dir, layout="standard", app_bg="#FFFFFF")
            self.assertEqual(std_audit.errors, [])
            self.assertEqual(std_audit.warnings, [])

            # Re-running with symbol pointing to the exported favicon.svg must remain idempotent.
            export_web_icons.export_web_icons(
                symbol_path=std_dir / "favicon.svg",
                layout="standard",
                out_dir=std_dir,
                renderer=fake_renderer,
            )
            self.assertEqual(verify_icons.audit_web_project(std_dir, layout="standard").errors, [])

            next_root = tmp_dir / "next-app"
            export_web_icons.export_web_icons(
                symbol_path=symbol,
                layout="nextjs",
                project_root=next_root,
                renderer=fake_renderer,
            )
            next_audit = verify_icons.audit_web_project(next_root, layout="nextjs", app_bg="#FFFFFF")
            self.assertEqual(next_audit.errors, [])
            self.assertEqual(next_audit.warnings, [])

    def test_ico_audit_detects_missing_sizes(self):
        import export_web_icons
        import verify_icons

        ico_bytes = export_web_icons.pack_png_ico([
            (16, make_transparent_symbol_png(16)),
            (32, make_transparent_symbol_png(32)),
        ])
        res = verify_icons.audit_ico(ico_bytes, required_sizes=(16, 32, 48))
        self.assertTrue(any("48" in e for e in res.errors))

    def test_android_audit_validates_viewport_monochrome_and_mipmap_dimensions(self):
        import verify_icons

        with tempfile.TemporaryDirectory() as tmp:
            res_dir = Path(tmp) / "res"
            (res_dir / "drawable").mkdir(parents=True)
            (res_dir / "mipmap-anydpi-v26").mkdir(parents=True)
            (res_dir / "mipmap-xxxhdpi").mkdir(parents=True)

            (res_dir / "drawable/ic_launcher_foreground.xml").write_text(
                """<vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="108dp" android:height="108dp"
                    android:viewportWidth="108" android:viewportHeight="108">
                    <path android:fillColor="#10B981" android:fillType="evenOdd"
                          android:pathData="M24,24 H84 V84 H24 Z M42,36 L70,54 L42,72 Z"/>
                </vector>""",
                encoding="utf-8",
            )
            (res_dir / "drawable/ic_launcher_monochrome.xml").write_text(
                """<vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="108dp" android:height="108dp"
                    android:viewportWidth="108" android:viewportHeight="108">
                    <path android:fillColor="#000000" android:fillType="evenOdd"
                          android:pathData="M24,24 H84 V84 H24 Z M42,36 L70,54 L42,72 Z"/>
                </vector>""",
                encoding="utf-8",
            )
            (res_dir / "mipmap-anydpi-v26/ic_launcher.xml").write_text(
                """<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
                    <background android:drawable="@color/ic_launcher_background"/>
                    <foreground android:drawable="@drawable/ic_launcher_foreground"/>
                    <monochrome android:drawable="@drawable/ic_launcher_monochrome"/>
                </adaptive-icon>""",
                encoding="utf-8",
            )
            (res_dir / "mipmap-xxxhdpi/ic_launcher.png").write_bytes(make_centered_square_png(192))

            ok = verify_icons.audit_android_res(res_dir)
            self.assertEqual(ok.errors, [])
            self.assertEqual(ok.warnings, [])

            # White cover path in monochrome icon must fail; wrong mipmap size must fail.
            (res_dir / "drawable/ic_launcher_monochrome.xml").write_text(
                """<vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="108dp" android:height="108dp"
                    android:viewportWidth="108" android:viewportHeight="108">
                    <path android:fillColor="#000000" android:pathData="M24,24 H84 V84 H24 Z"/>
                    <path android:fillColor="#FFFFFF" android:pathData="M42,36 L70,54 L42,72 Z"/>
                </vector>""",
                encoding="utf-8",
            )
            (res_dir / "mipmap-xxxhdpi/ic_launcher.png").write_bytes(make_centered_square_png(144))

            bad = verify_icons.audit_android_res(res_dir)
            self.assertTrue(any("monochrome" in e.lower() for e in bad.errors))
            self.assertTrue(any("192x192" in e for e in bad.errors))

    def test_verify_icons_cli_exit_codes_json_and_extra_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            thin_svg = tmp_dir / "thin.svg"
            thin_svg.write_text(
                """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
                  <g fill="#10B981"><circle cx="50" cy="50" r="40"/></g>
                  <path d="M35 35 L65 50 L35 65 Z" fill="#FFFFFF"/>
                  <line x1="20" y1="20" x2="80" y2="80" stroke="#0F172A" stroke-width="1"/>
                </svg>""",
                encoding="utf-8",
            )
            res = subprocess.run(
                [sys.executable, str(SCRIPTS / "verify_icons.py"), "--json", "svg", str(thin_svg)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["errors"], [])
            self.assertEqual(len(payload["warnings"]), 2)

            strict_res = subprocess.run(
                [sys.executable, str(SCRIPTS / "verify_icons.py"), "--strict", "svg", str(thin_svg)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(strict_res.returncode, 1)

            dup_svg = tmp_dir / "dup.svg"
            dup_svg.write_text(
                """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
                  <defs>
                    <linearGradient id="g"><stop offset="0%" stop-color="#10B981"/></linearGradient>
                    <linearGradient id="g"><stop offset="0%" stop-color="#0EA5E9"/></linearGradient>
                  </defs>
                  <circle cx="32" cy="32" r="24" fill="url(#g)"/>
                </svg>""",
                encoding="utf-8",
            )
            dup_res = subprocess.run(
                [sys.executable, str(SCRIPTS / "verify_icons.py"), "svg", str(dup_svg)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(dup_res.returncode, 1)
            self.assertIn("Duplicate", dup_res.stdout)

    def test_png_decoder_supports_rgb_and_flags_off_center_app_icon(self):
        import verify_icons

        rgb_png = make_png(
            64,
            64,
            [
                (16, 185, 129, 255) if (12 <= x < 52 and 12 <= y < 52) else (255, 255, 255, 255)
                for y in range(64)
                for x in range(64)
            ],
            color_type=2,
        )
        ok = verify_icons.audit_png(rgb_png, expected_size=(64, 64), mode="app", bg_color="#FFFFFF")
        self.assertEqual(ok.errors, [])
        self.assertEqual(ok.warnings, [])

        # Shifted far to the left should trigger off-center warning.
        shifted_png = make_png(
            100,
            100,
            [
                (16, 185, 129, 255) if (6 <= x < 56 and 25 <= y < 75) else (255, 255, 255, 255)
                for y in range(100)
                for x in range(100)
            ],
        )
        warn = verify_icons.audit_png(shifted_png, expected_size=(100, 100), mode="app", bg_color="#FFFFFF")
        self.assertEqual(warn.errors, [])
        self.assertTrue(any("off-center" in w.lower() for w in warn.warnings))


if __name__ == "__main__":
    unittest.main()
