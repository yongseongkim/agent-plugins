#!/usr/bin/env python3
"""Export web/PWA PNG icons and multi-resolution RGBA favicon.ico using headless Chrome."""
from __future__ import annotations

import argparse
from pathlib import Path
import struct
import tempfile
from typing import Callable, Sequence

from _icon_common import (
    atomic_write_bytes,
    build_app_icon_svg,
    find_browser,
    normalize_hex_color,
    parse_viewbox,
    render_html_to_png,
    wrap_svg_as_html,
)


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
APP_ICON_SPECS = (
    ("apple", 180),
    ("icon192", 192),
    ("icon512", 512),
)


def parse_ico_sizes(raw: str) -> tuple[int, ...]:
    sizes = []
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        size = int(cleaned)
        if not (1 <= size <= 256):
            raise ValueError(f"ICO size must be 1..256, got: {size}")
        sizes.append(size)
    if not sizes:
        raise ValueError("Specify at least one ICO size")
    return tuple(sorted(set(sizes)))


def pack_png_ico(frames: Sequence[tuple[int, bytes]]) -> bytes:
    """Pack one or more RGBA PNG images into a standard PNG-in-ICO binary."""
    if not frames:
        raise ValueError("ICO must contain at least one PNG frame")

    ordered = sorted(frames, key=lambda item: item[0])
    seen_sizes: set[int] = set()
    validated: list[tuple[int, bytes]] = []
    for size, png_bytes in ordered:
        if not (1 <= size <= 256):
            raise ValueError(f"ICO frame size must be 1..256, got: {size}")
        if size in seen_sizes:
            raise ValueError(f"Duplicate ICO frame size: {size}")
        if not png_bytes.startswith(PNG_SIGNATURE) or len(png_bytes) < 24:
            raise ValueError(f"ICO frame for {size}px is not a valid PNG")
        png_w, png_h = struct.unpack(">II", png_bytes[16:24])
        if (png_w, png_h) != (size, size):
            raise ValueError(f"ICO frame size mismatch: expected {size}x{size}, got {png_w}x{png_h}")
        seen_sizes.add(size)
        validated.append((size, png_bytes))

    header = struct.pack("<HHH", 0, 1, len(validated))
    offset = 6 + 16 * len(validated)
    entries = bytearray()
    payloads = bytearray()
    for size, png_bytes in validated:
        dim_byte = 0 if size == 256 else size
        entries.extend(struct.pack("<BBBBHHII", dim_byte, dim_byte, 0, 0, 1, 32, len(png_bytes), offset))
        payloads.extend(png_bytes)
        offset += len(png_bytes)
    return header + bytes(entries) + bytes(payloads)


def resolve_layout_paths(
    layout: str,
    *,
    out_dir: Path | None = None,
    project_root: Path | None = None,
    app_dir: str = "src/app",
    public_dir: str = "public",
) -> dict[str, Path]:
    if layout == "standard":
        base = out_dir or project_root
        if base is None:
            raise ValueError("standard layout requires --out-dir")
        base = Path(base)
        return {
            "svg": base / "favicon.svg",
            "ico": base / "favicon.ico",
            "apple": base / "apple-touch-icon.png",
            "icon192": base / "icon-192.png",
            "icon512": base / "icon-512.png",
        }
    if layout == "nextjs":
        root = project_root or out_dir
        if root is None:
            raise ValueError("nextjs layout requires --project-root")
        root = Path(root)
        app_base = root / app_dir
        pub_base = root / public_dir
        return {
            "svg": app_base / "icon.svg",
            "ico": app_base / "favicon.ico",
            "apple": app_base / "apple-icon.png",
            "icon192": pub_base / "icon-192.png",
            "icon512": pub_base / "icon-512.png",
        }
    raise ValueError(f"Unsupported layout: {layout!r} (expected 'standard' or 'nextjs')")


def export_web_icons(
    *,
    symbol_path: Path,
    layout: str = "standard",
    out_dir: Path | None = None,
    project_root: Path | None = None,
    app_dir: str = "src/app",
    public_dir: str = "public",
    app_icon_path: Path | None = None,
    app_bg: str = "#FFFFFF",
    safe_ratio: float = 0.62,
    ico_sizes: Sequence[int] = (16, 32, 48),
    skip_svg_copy: bool = False,
    browser: Path | None = None,
    renderer: Callable[..., Path] = render_html_to_png,
) -> dict[str, Path]:
    symbol_path = Path(symbol_path).resolve(strict=True)
    symbol_svg = symbol_path.read_text(encoding="utf-8")
    parse_viewbox(symbol_svg)

    bg_hex = normalize_hex_color(app_bg)
    if app_icon_path is not None:
        app_svg = Path(app_icon_path).resolve(strict=True).read_text(encoding="utf-8")
        parse_viewbox(app_svg)
    else:
        app_svg = build_app_icon_svg(symbol_svg, bg_color=bg_hex, safe_ratio=safe_ratio)

    targets = resolve_layout_paths(
        layout,
        out_dir=out_dir,
        project_root=project_root,
        app_dir=app_dir,
        public_dir=public_dir,
    )

    if not skip_svg_copy:
        target_svg = targets["svg"]
        same_file = target_svg.exists() and target_svg.resolve() == symbol_path
        if not same_file:
            atomic_write_bytes(target_svg, symbol_path.read_bytes())

    for key, size in APP_ICON_SPECS:
        app_html = wrap_svg_as_html(app_svg, size, size, background=bg_hex)
        renderer(
            app_html,
            targets[key],
            size,
            size,
            scale=1,
            transparent=False,
            browser=browser,
        )

    ico_frames: list[tuple[int, bytes]] = []
    with tempfile.TemporaryDirectory(prefix="generate-icon-ico-") as tmp:
        tmp_dir = Path(tmp)
        for size in sorted(set(ico_sizes)):
            frame_png = tmp_dir / f"favicon_{size}.png"
            symbol_html = wrap_svg_as_html(symbol_svg, size, size, background="transparent")
            renderer(
                symbol_html,
                frame_png,
                size,
                size,
                scale=1,
                transparent=True,
                browser=browser,
            )
            ico_frames.append((size, frame_png.read_bytes()))

    atomic_write_bytes(targets["ico"], pack_png_ico(ico_frames))
    return targets


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate web/PWA PNG icons and multi-resolution RGBA favicon.ico."
    )
    parser.add_argument("--symbol", required=True, help="Tight-cropped transparent symbol SVG path")
    parser.add_argument("--app-icon", help="Optional custom full-bleed app icon SVG path")
    parser.add_argument("--layout", choices=("standard", "nextjs"), default="standard")
    parser.add_argument("--out-dir", help="Output directory for standard layout")
    parser.add_argument("--project-root", help="Project root for nextjs layout")
    parser.add_argument("--app-dir", default="src/app", help="App Router directory under --project-root (default: src/app)")
    parser.add_argument("--public-dir", default="public", help="Public directory under --project-root (default: public)")
    parser.add_argument("--app-bg", default="#FFFFFF", help="App icon full-bleed background hex (default: #FFFFFF)")
    parser.add_argument("--safe-ratio", type=float, default=0.62, help="Symbol size ratio inside app icon (default: 0.62)")
    parser.add_argument("--ico-sizes", default="16,32,48", help="Comma-separated sizes for favicon.ico (default: 16,32,48)")
    parser.add_argument("--skip-svg-copy", action="store_true", help="Do not copy --symbol to favicon.svg/icon.svg")
    parser.add_argument("--browser", help="Explicit Chrome/Chromium executable path")
    args = parser.parse_args(argv)

    browser = find_browser(args.browser)
    targets = export_web_icons(
        symbol_path=Path(args.symbol),
        layout=args.layout,
        out_dir=Path(args.out_dir) if args.out_dir else None,
        project_root=Path(args.project_root) if args.project_root else None,
        app_dir=args.app_dir,
        public_dir=args.public_dir,
        app_icon_path=Path(args.app_icon) if args.app_icon else None,
        app_bg=args.app_bg,
        safe_ratio=args.safe_ratio,
        ico_sizes=parse_ico_sizes(args.ico_sizes),
        skip_svg_copy=args.skip_svg_copy,
        browser=browser,
    )
    for key, path in targets.items():
        print(f"{key}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
