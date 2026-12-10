#!/usr/bin/env python3
"""Zero-dependency validator for SVG rules, PNG surfaces, favicon.ico, and Android icon resources."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
import zlib
from typing import Any, Sequence

from _icon_common import local_tag, parse_hex_color, parse_viewbox


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"

SHAPE_TAGS = frozenset({"path", "rect", "circle", "ellipse", "polygon", "polyline", "line"})
FILTER_TAGS = frozenset({"filter", "feDropShadow", "feGaussianBlur"})
WHITE_COLOR_TOKENS = frozenset({
    "#fff",
    "#ffffff",
    "#ffffffff",
    "white",
    "rgb(255,255,255)",
    "@android:color/white",
})

ANDROID_MIPMAP_EXPECTED = {
    "mipmap-mdpi": {"ic_launcher.png": 48, "ic_launcher_round.png": 48, "ic_launcher_foreground.png": 108},
    "mipmap-hdpi": {"ic_launcher.png": 72, "ic_launcher_round.png": 72, "ic_launcher_foreground.png": 162},
    "mipmap-xhdpi": {"ic_launcher.png": 96, "ic_launcher_round.png": 96, "ic_launcher_foreground.png": 216},
    "mipmap-xxhdpi": {"ic_launcher.png": 144, "ic_launcher_round.png": 144, "ic_launcher_foreground.png": 324},
    "mipmap-xxxhdpi": {"ic_launcher.png": 192, "ic_launcher_round.png": 192, "ic_launcher_foreground.png": 432},
}


@dataclass
class AuditResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)

    def merge(self, prefix: str, other: AuditResult) -> None:
        self.errors.extend(f"{prefix}: {msg}" for msg in other.errors)
        self.warnings.extend(f"{prefix}: {msg}" for msg in other.warnings)
        if other.info:
            self.info[prefix] = other.info


@dataclass(frozen=True)
class DecodedPng:
    width: int
    height: int
    bit_depth: int
    color_type: int
    rgba: bytes

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        idx = (y * self.width + x) * 4
        return self.rgba[idx], self.rgba[idx + 1], self.rgba[idx + 2], self.rgba[idx + 3]


@dataclass(frozen=True)
class IcoFrame:
    width: int
    height: int
    bit_count: int
    png: DecodedPng


def _normalize_color_token(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", "", raw.strip().lower())


def _extract_style_prop(element: ET.Element, name: str) -> str | None:
    if name in element.attrib:
        return element.attrib[name]
    style = element.attrib.get("style", "")
    for decl in style.split(";"):
        if ":" not in decl:
            continue
        k, v = decl.split(":", 1)
        if k.strip().lower() == name.lower():
            return v.strip()
    return None


def _parse_svg_length(raw: str | None, ref: float) -> float | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if cleaned.endswith("%"):
        try:
            return float(cleaned[:-1]) * ref / 100.0
        except ValueError:
            return None
    match = re.match(r"^([+-]?(?:\d+\.?\d*|\.\d+))", cleaned)
    return float(match.group(1)) if match else None


def audit_svg(svg_text: str, *, surface: str = "symbol", allow_white_fill: bool = False) -> AuditResult:
    result = AuditResult()
    try:
        root = ET.fromstring(svg_text)
        min_x, min_y, vb_w, vb_h = parse_viewbox(svg_text)
    except ValueError as exc:
        result.errors.append(str(exc))
        return result

    result.info["viewBox"] = [min_x, min_y, vb_w, vb_h]
    seen_ids: set[str] = set()
    duplicate_ids: set[str] = set()
    defs_ids: list[str] = []
    has_colored_shape = False
    has_bg_rect = False

    def walk(node: ET.Element, in_defs: bool, inherited_fill: str) -> None:
        nonlocal has_colored_shape, has_bg_rect
        tag = local_tag(node.tag)
        now_in_defs = in_defs or tag == "defs"

        elem_id = node.attrib.get("id")
        if elem_id:
            if elem_id in seen_ids:
                duplicate_ids.add(elem_id)
            seen_ids.add(elem_id)
            if now_in_defs:
                defs_ids.append(elem_id)

        if tag == "mask" or "mask" in node.attrib or _extract_style_prop(node, "mask"):
            result.errors.append("Disallowed <mask> or mask attribute found (use non-overlapping <path> or fill-rule='evenodd')")
        if tag in FILTER_TAGS or "filter" in node.attrib or _extract_style_prop(node, "filter"):
            result.errors.append(f"Disallowed filter/drop-shadow element or attribute found (<{tag}>)")

        own_fill = _normalize_color_token(_extract_style_prop(node, "fill"))
        effective_fill = own_fill or inherited_fill

        if not now_in_defs and tag in SHAPE_TAGS:
            opacity_raw = _extract_style_prop(node, "opacity")
            fill_opacity_raw = _extract_style_prop(node, "fill-opacity")
            opacity = 1.0
            for raw_op in (opacity_raw, fill_opacity_raw):
                if raw_op is not None:
                    try:
                        opacity *= float(raw_op)
                    except ValueError:
                        pass

            is_filled = effective_fill != "none" and opacity > 0.0
            if tag == "rect" and is_filled:
                rect_w = _parse_svg_length(node.attrib.get("width"), vb_w)
                rect_h = _parse_svg_length(node.attrib.get("height"), vb_h)
                if rect_w is not None and rect_h is not None and rect_w >= vb_w * 0.9 and rect_h >= vb_h * 0.9:
                    has_bg_rect = True
                    if surface == "symbol":
                        result.errors.append(
                            "Transparent symbol SVG contains a full-canvas background <rect> (remove outer background for web/UI surface)"
                        )

            if is_filled:
                if effective_fill in WHITE_COLOR_TOKENS:
                    if has_colored_shape and not allow_white_fill:
                        result.warnings.append(
                            "White (#FFFFFF) filled shape appears after colored shapes; verify it is an intentional dark-tab highlight and not a cover shape hiding geometry"
                        )
                else:
                    has_colored_shape = True

            stroke = _normalize_color_token(_extract_style_prop(node, "stroke"))
            stroke_w_raw = _extract_style_prop(node, "stroke-width")
            if stroke and stroke != "none" and stroke_w_raw:
                stroke_w = _parse_svg_length(stroke_w_raw, min(vb_w, vb_h))
                if stroke_w is not None and stroke_w < min(vb_w, vb_h) * 0.02:
                    result.warnings.append(
                        f"Thin stroke-width ({stroke_w_raw}) is under 2% of viewBox and may disappear at 16px"
                    )

        for child in node:
            walk(child, now_in_defs, effective_fill)

    walk(root, False, "")

    if duplicate_ids:
        result.errors.append(f"Duplicate SVG id attributes found: {', '.join(sorted(duplicate_ids))}")
    if surface == "app" and not has_bg_rect:
        result.warnings.append("App icon SVG does not contain a full-bleed background <rect>")
    result.info["defsIds"] = defs_ids
    return result


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png(data: bytes) -> DecodedPng:
    """Decode an 8-bit non-interlaced PNG (color types 0, 2, 3, 4, 6) into RGBA bytes."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("Invalid PNG signature")

    pos = 8
    width = height = bit_depth = color_type = interlace = -1
    palette: bytes = b""
    trns: bytes = b""
    idat_parts: list[bytes] = []

    while pos + 8 <= len(data):
        length, chunk_type = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 8
        chunk_data = data[pos:pos + length]
        pos += length + 4  # skip CRC
        if len(chunk_data) != length:
            raise ValueError("Truncated PNG chunk")
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, compression, flt, interlace = struct.unpack(">IIBBBBB", chunk_data)
            if compression != 0 or flt != 0:
                raise ValueError("Unsupported PNG compression or filter method")
        elif chunk_type == b"PLTE":
            palette = chunk_data
        elif chunk_type == b"tRNS":
            trns = chunk_data
        elif chunk_type == b"IDAT":
            idat_parts.append(chunk_data)
        elif chunk_type == b"IEND":
            break

    if width <= 0 or height <= 0:
        raise ValueError("Missing or invalid PNG IHDR")
    if interlace != 0:
        raise ValueError("Interlaced PNG is not supported")
    if bit_depth != 8:
        raise ValueError(f"Only 8-bit PNG is supported, got bit_depth={bit_depth}")

    channels_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if color_type not in channels_map:
        raise ValueError(f"Unsupported PNG color_type={color_type}")
    bpp = channels_map[color_type]
    stride = width * bpp

    raw = zlib.decompress(b"".join(idat_parts))
    expected_len = height * (stride + 1)
    if len(raw) != expected_len:
        raise ValueError(f"Unexpected PNG scanline buffer size: {len(raw)} != {expected_len}")

    recon = bytearray(height * stride)
    prev = bytearray(stride)
    for y in range(height):
        src_off = y * (stride + 1)
        filter_type = raw[src_off]
        row = bytearray(raw[src_off + 1:src_off + 1 + stride])
        if filter_type == 0:
            pass
        elif filter_type == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                up_left = prev[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, up, up_left)) & 0xFF
        else:
            raise ValueError(f"Unknown PNG filter type: {filter_type}")
        recon[y * stride:(y + 1) * stride] = row
        prev = row

    if color_type == 6:
        rgba = bytes(recon)
    elif color_type == 2:
        out = bytearray(width * height * 4)
        out[0::4] = recon[0::3]
        out[1::4] = recon[1::3]
        out[2::4] = recon[2::3]
        out[3::4] = b"\xff" * (width * height)
        rgba = bytes(out)
    elif color_type == 0:
        out = bytearray(width * height * 4)
        out[0::4] = recon
        out[1::4] = recon
        out[2::4] = recon
        out[3::4] = b"\xff" * (width * height)
        rgba = bytes(out)
    elif color_type == 4:
        out = bytearray(width * height * 4)
        out[0::4] = recon[0::2]
        out[1::4] = recon[0::2]
        out[2::4] = recon[0::2]
        out[3::4] = recon[1::2]
        rgba = bytes(out)
    else:
        if not palette:
            raise ValueError("Indexed PNG missing PLTE chunk")
        out = bytearray(width * height * 4)
        for idx, entry in enumerate(recon):
            p_off = entry * 3
            o_off = idx * 4
            out[o_off:o_off + 3] = palette[p_off:p_off + 3]
            out[o_off + 3] = trns[entry] if entry < len(trns) else 255
        rgba = bytes(out)

    return DecodedPng(width=width, height=height, bit_depth=bit_depth, color_type=color_type, rgba=rgba)


def _content_bbox(png: DecodedPng, *, mode: str, bg_rgb: tuple[int, int, int]) -> tuple[int, int, int, int] | None:
    min_x, min_y = png.width, png.height
    max_x, max_y = -1, -1
    buf = png.rgba
    w = png.width

    if mode == "transparent":
        for y in range(png.height):
            row_base = y * w * 4
            for x in range(w):
                if buf[row_base + x * 4 + 3] > 8:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
    else:
        br, bg, bb = bg_rgb
        for y in range(png.height):
            row_base = y * w * 4
            for x in range(w):
                off = row_base + x * 4
                if (
                    abs(buf[off] - br) > 8
                    or abs(buf[off + 1] - bg) > 8
                    or abs(buf[off + 2] - bb) > 8
                    or buf[off + 3] < 247
                ):
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y

    if max_x < 0:
        return None
    return min_x, min_y, max_x, max_y


def audit_png(
    source: Path | bytes,
    *,
    expected_size: tuple[int, int] | None = None,
    mode: str = "app",
    bg_color: str = "#FFFFFF",
    allow_square_favicon: bool = False,
    min_margin_ratio: float = 0.05,
    min_fill_ratio: float = 0.40,
    max_fill_ratio: float = 0.85,
    max_center_offset: float = 0.10,
) -> AuditResult:
    result = AuditResult()
    data = source.read_bytes() if isinstance(source, Path) else source
    try:
        png = decode_png(data)
    except ValueError as exc:
        result.errors.append(str(exc))
        return result

    result.info["size"] = [png.width, png.height]
    result.info["colorType"] = png.color_type
    if expected_size is not None and (png.width, png.height) != expected_size:
        result.errors.append(
            f"Expected {expected_size[0]}x{expected_size[1]}, got {png.width}x{png.height}"
        )

    corners = (
        (0, 0),
        (png.width - 1, 0),
        (0, png.height - 1),
        (png.width - 1, png.height - 1),
    )
    corner_pixels = [png.pixel(x, y) for x, y in corners]
    result.info["corners"] = [list(px) for px in corner_pixels]

    bg_rgb = parse_hex_color(bg_color)
    if mode == "app":
        expected_corner = (*bg_rgb, 255)
        for (x, y), px in zip(corners, corner_pixels):
            if px != expected_corner:
                result.errors.append(
                    f"App icon corner ({x},{y}) expected opaque {expected_corner}, got {px}"
                )
        bbox = _content_bbox(png, mode="app", bg_rgb=bg_rgb)
        if bbox is None:
            result.errors.append("App icon appears completely blank (all pixels match background)")
            return result

        min_x, min_y, max_x, max_y = bbox
        content_w = max_x - min_x + 1
        content_h = max_y - min_y + 1
        fill_ratio = max(content_w / png.width, content_h / png.height)
        result.info["contentBbox"] = [min_x, min_y, max_x, max_y]
        result.info["fillRatio"] = round(fill_ratio, 4)

        if min_x == 0 or min_y == 0 or max_x == png.width - 1 or max_y == png.height - 1:
            result.errors.append(f"App icon foreground touches canvas edge (clipped): bbox={bbox}")
        else:
            margins = (
                min_x / png.width,
                min_y / png.height,
                (png.width - 1 - max_x) / png.width,
                (png.height - 1 - max_y) / png.height,
            )
            if min(margins) < min_margin_ratio:
                result.warnings.append(
                    f"App icon margin ({min(margins):.1%}) is tighter than {min_margin_ratio:.0%} safe margin"
                )
            if fill_ratio < min_fill_ratio or fill_ratio > max_fill_ratio:
                result.warnings.append(
                    f"App icon symbol fill ratio ({fill_ratio:.1%}) is outside recommended {min_fill_ratio:.0%}..{max_fill_ratio:.0%}"
                )
            cx = (min_x + max_x) / 2.0
            cy = (min_y + max_y) / 2.0
            dx = abs(cx - (png.width - 1) / 2.0) / png.width
            dy = abs(cy - (png.height - 1) / 2.0) / png.height
            if max(dx, dy) > max_center_offset:
                result.warnings.append(
                    f"App icon symbol appears off-center (dx={dx:.1%}, dy={dy:.1%})"
                )
    elif mode == "transparent":
        if png.color_type not in (4, 6) and all(px[3] == 255 for px in corner_pixels):
            result.errors.append("Transparent icon PNG lacks alpha channel")
        if not allow_square_favicon:
            for (x, y), px in zip(corners, corner_pixels):
                if px[3] != 0:
                    result.errors.append(
                        f"Transparent icon corner ({x},{y}) expected alpha=0, got {px}"
                    )
        bbox = _content_bbox(png, mode="transparent", bg_rgb=bg_rgb)
        if bbox is None:
            result.errors.append("Transparent icon appears completely empty")
            return result
        min_x, min_y, max_x, max_y = bbox
        fill_ratio = max((max_x - min_x + 1) / png.width, (max_y - min_y + 1) / png.height)
        result.info["contentBbox"] = [min_x, min_y, max_x, max_y]
        result.info["fillRatio"] = round(fill_ratio, 4)
        # 16px에서는 1~2px 반올림만으로 점유율 변동이 커서 여백 검사는 32px 이상에서만 수행한다.
        if png.width >= 32 and fill_ratio < 0.65:
            result.warnings.append(
                f"Transparent icon fill ratio ({fill_ratio:.1%}) is under 65%; verify app-icon padding was removed"
            )
    else:
        raise ValueError(f"Unsupported PNG audit mode: {mode!r}")

    return result


def parse_ico(data: bytes) -> list[IcoFrame]:
    if len(data) < 6:
        raise ValueError("ICO file is too short")
    reserved, ico_type, count = struct.unpack("<HHH", data[:6])
    if reserved != 0 or ico_type != 1 or count < 1:
        raise ValueError(f"Invalid ICO header (reserved={reserved}, type={ico_type}, count={count})")
    if len(data) < 6 + count * 16:
        raise ValueError("Truncated ICO directory")

    frames: list[IcoFrame] = []
    for i in range(count):
        entry = data[6 + i * 16:6 + (i + 1) * 16]
        raw_w, raw_h, _, _, _, bit_count, size_bytes, offset = struct.unpack("<BBBBHHII", entry)
        w = 256 if raw_w == 0 else raw_w
        h = 256 if raw_h == 0 else raw_h
        payload = data[offset:offset + size_bytes]
        if len(payload) != size_bytes:
            raise ValueError(f"ICO entry {i} payload truncated")
        if not payload.startswith(PNG_SIGNATURE):
            raise ValueError(f"ICO entry {i} ({w}x{h}) is not PNG-encoded RGBA")
        png = decode_png(payload)
        if (png.width, png.height) != (w, h):
            raise ValueError(f"ICO entry {i} dimension mismatch: dir={w}x{h}, png={png.width}x{png.height}")
        frames.append(IcoFrame(width=w, height=h, bit_count=bit_count, png=png))
    return frames


def audit_ico(
    source: Path | bytes,
    *,
    required_sizes: Sequence[int] = (16, 32, 48),
    allow_square_favicon: bool = False,
) -> AuditResult:
    result = AuditResult()
    data = source.read_bytes() if isinstance(source, Path) else source
    try:
        frames = parse_ico(data)
    except ValueError as exc:
        result.errors.append(str(exc))
        return result

    found_sizes = sorted({(f.width, f.height) for f in frames})
    result.info["sizes"] = [f"{w}x{h}" for w, h in found_sizes]
    for size in required_sizes:
        if (size, size) not in found_sizes:
            result.errors.append(f"favicon.ico is missing required {size}x{size} frame")

    for frame in frames:
        corners = (
            (0, 0),
            (frame.width - 1, 0),
            (0, frame.height - 1),
            (frame.width - 1, frame.height - 1),
        )
        if not allow_square_favicon:
            for x, y in corners:
                px = frame.png.pixel(x, y)
                if px[3] != 0:
                    result.errors.append(
                        f"ICO {frame.width}x{frame.height} corner ({x},{y}) expected alpha=0, got {px}"
                    )
        bbox = _content_bbox(frame.png, mode="transparent", bg_rgb=(0, 0, 0))
        if bbox is None:
            result.errors.append(f"ICO {frame.width}x{frame.height} frame is empty")
        elif frame.width >= 32:
            min_x, min_y, max_x, max_y = bbox
            fill_ratio = max((max_x - min_x + 1) / frame.width, (max_y - min_y + 1) / frame.height)
            if fill_ratio < 0.65:
                result.warnings.append(
                    f"ICO {frame.width}x{frame.height} fill ratio ({fill_ratio:.1%}) is under 65%; verify tight crop"
                )
    return result


def audit_web_project(
    root: Path,
    *,
    layout: str = "standard",
    app_bg: str = "#FFFFFF",
    ico_sizes: Sequence[int] = (16, 32, 48),
    allow_square_favicon: bool = False,
    allow_white_fill: bool = False,
    app_dir: str = "src/app",
    public_dir: str = "public",
) -> AuditResult:
    from export_web_icons import APP_ICON_SPECS, resolve_layout_paths

    paths = resolve_layout_paths(
        layout,
        out_dir=root if layout == "standard" else None,
        project_root=root if layout == "nextjs" else None,
        app_dir=app_dir,
        public_dir=public_dir,
    )
    overall = AuditResult()

    svg_path = paths["svg"]
    if not svg_path.is_file():
        overall.errors.append(f"Missing vector favicon: {svg_path}")
    else:
        overall.merge(
            svg_path.name,
            audit_svg(svg_path.read_text(encoding="utf-8"), surface="symbol", allow_white_fill=allow_white_fill),
        )

    ico_path = paths["ico"]
    if not ico_path.is_file():
        overall.errors.append(f"Missing favicon.ico: {ico_path}")
    else:
        overall.merge(
            ico_path.name,
            audit_ico(ico_path, required_sizes=ico_sizes, allow_square_favicon=allow_square_favicon),
        )

    for key, size in APP_ICON_SPECS:
        png_path = paths[key]
        if not png_path.is_file():
            overall.errors.append(f"Missing app icon PNG: {png_path}")
        else:
            overall.merge(
                png_path.name,
                audit_png(png_path, expected_size=(size, size), mode="app", bg_color=app_bg),
            )
    return overall


def _parse_android_vector(xml_path: Path) -> tuple[ET.Element, float, float]:
    root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    if local_tag(root.tag) != "vector":
        raise ValueError(f"Expected <vector> root in {xml_path.name}")
    vw = float(root.attrib[f"{ANDROID_NS}viewportWidth"])
    vh = float(root.attrib[f"{ANDROID_NS}viewportHeight"])
    return root, vw, vh


def _has_white_android_fill(root: ET.Element) -> bool:
    for node in root.iter():
        if local_tag(node.tag) != "path":
            continue
        fill = _normalize_color_token(node.attrib.get(f"{ANDROID_NS}fillColor"))
        if fill in WHITE_COLOR_TOKENS:
            return True
    return False


def audit_android_res(res_dir: Path) -> AuditResult:
    result = AuditResult()
    res_dir = Path(res_dir)
    fg_path = res_dir / "drawable/ic_launcher_foreground.xml"
    if not fg_path.is_file():
        result.errors.append(f"Missing required single source of truth: {fg_path}")
    else:
        try:
            fg_root, vw, vh = _parse_android_vector(fg_path)
            result.info["foregroundViewport"] = [vw, vh]
            if abs(vw - 108.0) > 1e-6 or abs(vh - 108.0) > 1e-6:
                result.errors.append(
                    f"ic_launcher_foreground.xml viewport must be 108x108, got {vw:g}x{vh:g}"
                )
            if _has_white_android_fill(fg_root):
                result.warnings.append(
                    "ic_launcher_foreground.xml contains a white fillColor; prefer android:fillType='evenOdd' cutouts so monochrome and dark splash stay consistent"
                )
        except (ET.ParseError, KeyError, ValueError) as exc:
            result.errors.append(f"Invalid ic_launcher_foreground.xml: {exc}")

    mono_path = res_dir / "drawable/ic_launcher_monochrome.xml"
    if mono_path.is_file():
        try:
            mono_root, vw, vh = _parse_android_vector(mono_path)
            if abs(vw - 108.0) > 1e-6 or abs(vh - 108.0) > 1e-6:
                result.errors.append(
                    f"ic_launcher_monochrome.xml viewport must be 108x108, got {vw:g}x{vh:g}"
                )
            if _has_white_android_fill(mono_root):
                result.errors.append(
                    "ic_launcher_monochrome.xml uses white fillColor cover paths; Material You tints all filled paths to one color, so cutouts must use fillType='evenOdd' or boolean difference"
                )
        except (ET.ParseError, KeyError, ValueError) as exc:
            result.errors.append(f"Invalid ic_launcher_monochrome.xml: {exc}")

    brand_logo_path = res_dir / "drawable/ic_brand_logo.xml"
    if brand_logo_path.is_file():
        try:
            _, vw, vh = _parse_android_vector(brand_logo_path)
            if vw <= 0 or vh <= 0:
                result.errors.append("ic_brand_logo.xml viewport must be positive")
            result.info["brandLogoViewport"] = [vw, vh]
        except (ET.ParseError, KeyError, ValueError) as exc:
            result.errors.append(f"Invalid ic_brand_logo.xml: {exc}")

    adaptive_dir = res_dir / "mipmap-anydpi-v26"
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        xml_path = adaptive_dir / name
        if not xml_path.is_file():
            if name == "ic_launcher.xml":
                result.errors.append(f"Missing adaptive icon XML: {xml_path}")
            continue
        try:
            root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
            fg_refs = [
                el.attrib.get(f"{ANDROID_NS}drawable")
                for el in root
                if local_tag(el.tag) == "foreground"
            ]
            if "@drawable/ic_launcher_foreground" not in fg_refs:
                result.errors.append(
                    f"{name} must reference @drawable/ic_launcher_foreground, found: {fg_refs}"
                )
        except ET.ParseError as exc:
            result.errors.append(f"Invalid {name}: {exc}")

    checked_mipmaps = {}
    for folder, expected_files in ANDROID_MIPMAP_EXPECTED.items():
        folder_path = res_dir / folder
        if not folder_path.is_dir():
            continue
        for filename, expected_dim in expected_files.items():
            png_path = folder_path / filename
            if not png_path.is_file():
                continue
            try:
                png = decode_png(png_path.read_bytes())
                checked_mipmaps[f"{folder}/{filename}"] = f"{png.width}x{png.height}"
                if (png.width, png.height) != (expected_dim, expected_dim):
                    result.errors.append(
                        f"{folder}/{filename} expected {expected_dim}x{expected_dim}, got {png.width}x{png.height}"
                    )
            except ValueError as exc:
                result.errors.append(f"{folder}/{filename}: {exc}")
    if checked_mipmaps:
        result.info["mipmaps"] = checked_mipmaps

    return result


def _print_result(result: AuditResult, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"errors": result.errors, "warnings": result.warnings, "info": result.info}, ensure_ascii=False, indent=2))
        return
    for msg in result.errors:
        print(f"ERROR: {msg}")
    for msg in result.warnings:
        print(f"WARN: {msg}")
    if not result.errors and not result.warnings:
        print("OK: all checks passed")
    elif not result.errors:
        print(f"OK with {len(result.warnings)} warning(s)")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate brand icon SVGs, PNGs, ICOs, and Android resources.")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    sub = parser.add_subparsers(dest="command", required=True)

    p_svg = sub.add_parser("svg", help="Audit an SVG file")
    p_svg.add_argument("path")
    p_svg.add_argument("--surface", choices=("symbol", "app"), default="symbol")
    p_svg.add_argument("--allow-white-fill", action="store_true")

    p_png = sub.add_parser("png", help="Audit a PNG icon file")
    p_png.add_argument("path")
    p_png.add_argument("--size", help="Expected WxH (e.g. 192x192)")
    p_png.add_argument("--mode", choices=("app", "transparent"), default="app")
    p_png.add_argument("--bg", default="#FFFFFF")
    p_png.add_argument("--allow-square-favicon", action="store_true")

    p_ico = sub.add_parser("ico", help="Audit a favicon.ico file")
    p_ico.add_argument("path")
    p_ico.add_argument("--sizes", default="16,32,48")
    p_ico.add_argument("--allow-square-favicon", action="store_true")

    p_web = sub.add_parser("web", help="Audit a complete web/PWA icon set")
    p_web.add_argument("root")
    p_web.add_argument("--layout", choices=("standard", "nextjs"), default="standard")
    p_web.add_argument("--app-bg", default="#FFFFFF")
    p_web.add_argument("--ico-sizes", default="16,32,48")
    p_web.add_argument("--app-dir", default="src/app")
    p_web.add_argument("--public-dir", default="public")
    p_web.add_argument("--allow-square-favicon", action="store_true")
    p_web.add_argument("--allow-white-fill", action="store_true")

    p_android = sub.add_parser("android", help="Audit an Android res/ directory")
    p_android.add_argument("res_dir")

    args = parser.parse_args(argv)

    if args.command == "svg":
        result = audit_svg(
            Path(args.path).read_text(encoding="utf-8"),
            surface=args.surface,
            allow_white_fill=args.allow_white_fill,
        )
    elif args.command == "png":
        expected = None
        if args.size:
            w_str, h_str = args.size.lower().split("x", 1)
            expected = (int(w_str), int(h_str))
        result = audit_png(
            Path(args.path),
            expected_size=expected,
            mode=args.mode,
            bg_color=args.bg,
            allow_square_favicon=args.allow_square_favicon,
        )
    elif args.command == "ico":
        sizes = tuple(int(s.strip()) for s in args.sizes.split(",") if s.strip())
        result = audit_ico(
            Path(args.path),
            required_sizes=sizes,
            allow_square_favicon=args.allow_square_favicon,
        )
    elif args.command == "web":
        sizes = tuple(int(s.strip()) for s in args.ico_sizes.split(",") if s.strip())
        result = audit_web_project(
            Path(args.root),
            layout=args.layout,
            app_bg=args.app_bg,
            ico_sizes=sizes,
            allow_square_favicon=args.allow_square_favicon,
            allow_white_fill=args.allow_white_fill,
            app_dir=args.app_dir,
            public_dir=args.public_dir,
        )
    else:
        result = audit_android_res(Path(args.res_dir))

    _print_result(result, as_json=args.json)
    failed = bool(result.errors) or (args.strict and bool(result.warnings))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
