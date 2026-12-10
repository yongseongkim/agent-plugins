#!/usr/bin/env python3
"""Render a multi-context 2x PNG (or HTML) contact sheet for 1..N candidate icon SVGs."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import html
import math
from pathlib import Path
import sys
from typing import Sequence

from _icon_common import (
    atomic_write_text,
    build_app_icon_svg,
    find_browser,
    format_number,
    normalize_hex_color,
    parse_viewbox,
    prepare_inline_svg,
    render_html_to_png,
)


@dataclass(frozen=True)
class VariantSpec:
    code: str
    label: str
    symbol_path: Path
    app_icon_path: Path | None = None


def parse_variant_spec(raw: str, index: int) -> VariantSpec:
    candidate_path = Path(raw)
    if candidate_path.is_file():
        code = chr(ord("A") + index) if index < 26 else f"V{index + 1}"
        return VariantSpec(code=code, label=candidate_path.stem, symbol_path=candidate_path)

    parts = raw.split(":")
    if len(parts) == 3:
        code, label, symbol_raw = parts
        app_raw = None
    elif len(parts) == 4:
        code, label, symbol_raw, app_raw = parts
    else:
        raise ValueError(
            f"Variant must be PATH, CODE:LABEL:SYMBOL_SVG, or CODE:LABEL:SYMBOL_SVG:APP_SVG; got {raw!r}"
        )
    symbol_path = Path(symbol_raw)
    if not symbol_path.is_file():
        raise FileNotFoundError(f"Symbol SVG not found: {symbol_path}")
    app_path = Path(app_raw) if app_raw else None
    if app_path and not app_path.is_file():
        raise FileNotFoundError(f"App icon SVG not found: {app_path}")
    return VariantSpec(code=code.strip(), label=label.strip(), symbol_path=symbol_path, app_icon_path=app_path)


def build_sheet_html(
    variants: Sequence[VariantSpec],
    *,
    title: str,
    brand: str,
    app_bg: str = "#FFFFFF",
    safe_ratio: float = 0.62,
) -> tuple[str, int, int]:
    if not variants:
        raise ValueError("Provide at least one candidate SVG")
    bg_hex = normalize_hex_color(app_bg)
    columns = 1 if len(variants) == 1 else 2
    rows = math.ceil(len(variants) / columns)

    card_w = 620
    card_h = 424
    gap = 24
    pad = 32
    header_h = 56
    width = pad * 2 + columns * card_w + (columns - 1) * gap
    height = pad * 2 + header_h + rows * card_h + (rows - 1) * gap

    safe_pct = int(round(safe_ratio * 100))
    escaped_title = html.escape(title)
    escaped_brand = html.escape(brand)

    cards_html = []
    for idx, variant in enumerate(variants):
        symbol_raw = variant.symbol_path.read_text(encoding="utf-8")
        vb = parse_viewbox(symbol_raw)
        vb_text = " ".join(format_number(v) for v in vb)
        if variant.app_icon_path:
            app_raw = variant.app_icon_path.read_text(encoding="utf-8")
            parse_viewbox(app_raw)
        else:
            app_raw = build_app_icon_svg(symbol_raw, bg_color=bg_hex, safe_ratio=safe_ratio)

        sq_light = prepare_inline_svg(app_raw, f"v{idx}_sq_l_")
        ci_light = prepare_inline_svg(app_raw, f"v{idx}_ci_l_")
        sq_dark = prepare_inline_svg(app_raw, f"v{idx}_sq_d_")
        ci_dark = prepare_inline_svg(app_raw, f"v{idx}_ci_d_")
        tab_light = prepare_inline_svg(symbol_raw, f"v{idx}_tb_l_")
        tab_dark = prepare_inline_svg(symbol_raw, f"v{idx}_tb_d_")
        hdr_light = prepare_inline_svg(symbol_raw, f"v{idx}_hd_l_")
        hdr_dark = prepare_inline_svg(symbol_raw, f"v{idx}_hd_d_")

        cards_html.append(
            f"""
            <article class="card">
              <div class="card-head">
                <div class="card-title-row">
                  <span class="badge">{html.escape(variant.code)}</span>
                  <span class="card-name">{html.escape(variant.label)}</span>
                </div>
                <span class="meta">{html.escape(variant.symbol_path.name)} · viewBox {html.escape(vb_text)}</span>
              </div>

              <div class="section-label">App Icon · Full-bleed {html.escape(bg_hex)} · Safe {safe_pct}% (Squircle 104px / Circle 76px)</div>
              <div class="launcher-grid">
                <div class="surface surface-light">
                  <div class="mask squircle shadow-light">{sq_light}</div>
                  <div class="mask circle shadow-light">{ci_light}</div>
                </div>
                <div class="surface surface-dark">
                  <div class="mask squircle shadow-dark">{sq_dark}</div>
                  <div class="mask circle shadow-dark">{ci_dark}</div>
                </div>
              </div>

              <div class="section-label">Browser Tabs · Tight Transparent Symbol (16px)</div>
              <div class="pair-grid">
                <div class="tab-strip tab-strip-light">
                  <div class="tab tab-light">
                    <span class="ico-16">{tab_light}</span>
                    <span class="tab-text">{escaped_brand}</span>
                    <span class="tab-close">×</span>
                  </div>
                </div>
                <div class="tab-strip tab-strip-dark">
                  <div class="tab tab-dark">
                    <span class="ico-16">{tab_dark}</span>
                    <span class="tab-text">{escaped_brand}</span>
                    <span class="tab-close">×</span>
                  </div>
                </div>
              </div>

              <div class="section-label">UI Header / Sidebar · Tight Transparent Symbol (28px + Wordmark)</div>
              <div class="pair-grid">
                <div class="topbar topbar-light">
                  <span class="ico-28">{hdr_light}</span>
                  <span class="wordmark">{escaped_brand}</span>
                </div>
                <div class="topbar topbar-dark">
                  <span class="ico-28">{hdr_dark}</span>
                  <span class="wordmark">{escaped_brand}</span>
                </div>
              </div>
            </article>
            """
        )

    sheet_html = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<title>{escaped_title}</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    background: #F3F4F6;
    color: #111827;
    font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "Segoe UI", sans-serif;
  }}
  .page {{
    width: {width}px;
    height: {height}px;
    padding: {pad}px;
  }}
  .sheet-header {{
    height: {header_h}px;
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    padding-bottom: 18px;
  }}
  .sheet-title {{
    margin: 0;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.02em;
  }}
  .sheet-sub {{
    font-size: 13px;
    color: #4B5563;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat({columns}, {card_w}px);
    gap: {gap}px;
  }}
  .card {{
    width: {card_w}px;
    height: {card_h}px;
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 16px;
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .card-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    height: 30px;
  }}
  .card-title-row {{
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }}
  .badge {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 26px;
    height: 24px;
    padding: 0 8px;
    border-radius: 7px;
    background: #111827;
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 700;
  }}
  .card-name {{
    font-size: 16px;
    font-weight: 700;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .meta {{
    font-size: 11px;
    color: #6B7280;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    white-space: nowrap;
  }}
  .section-label {{
    font-size: 11px;
    font-weight: 600;
    color: #6B7280;
    letter-spacing: 0.01em;
    margin-top: 2px;
  }}
  .launcher-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    height: 152px;
  }}
  .surface {{
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 20px;
    padding: 16px;
  }}
  .surface-light {{
    background: #E5E7EB;
  }}
  .surface-dark {{
    background: #111827;
  }}
  .mask {{
    overflow: hidden;
    flex: none;
  }}
  .squircle {{
    width: 104px;
    height: 104px;
    border-radius: 23px;
  }}
  .circle {{
    width: 76px;
    height: 76px;
    border-radius: 50%;
  }}
  .shadow-light {{
    box-shadow: 0 2px 8px rgba(17, 24, 39, 0.14), 0 0 0 1px rgba(17, 24, 39, 0.06);
  }}
  .shadow-dark {{
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.45), 0 0 0 1px rgba(255, 255, 255, 0.08);
  }}
  .pair-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }}
  .tab-strip {{
    height: 44px;
    border-radius: 10px;
    padding: 8px 10px 0 10px;
    display: flex;
    align-items: flex-end;
  }}
  .tab-strip-light {{
    background: #DEE1E6;
  }}
  .tab-strip-dark {{
    background: #111827;
  }}
  .tab {{
    height: 36px;
    min-width: 168px;
    max-width: 220px;
    border-radius: 8px 8px 0 0;
    padding: 0 10px;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    font-weight: 500;
  }}
  .tab-light {{
    background: #FFFFFF;
    color: #1F2937;
  }}
  .tab-dark {{
    background: #1F2937;
    color: #F3F4F6;
  }}
  .tab-text {{
    flex: 1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .tab-close {{
    opacity: 0.55;
    font-size: 13px;
  }}
  .ico-16 {{
    width: 16px;
    height: 16px;
    display: inline-block;
    flex: none;
  }}
  .topbar {{
    height: 54px;
    border-radius: 10px;
    padding: 0 14px;
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .topbar-light {{
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    color: #111827;
  }}
  .topbar-dark {{
    background: #0F172A;
    border: 1px solid #1E293B;
    color: #F8FAFC;
  }}
  .ico-28 {{
    width: 28px;
    height: 28px;
    display: inline-block;
    flex: none;
  }}
  .wordmark {{
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.02em;
  }}
</style>
</head>
<body>
  <main class="page">
    <header class="sheet-header">
      <h1 class="sheet-title">{escaped_title}</h1>
      <div class="sheet-sub">Brand: {escaped_brand} · App BG: {html.escape(bg_hex)} · Safe Area: {safe_pct}%</div>
    </header>
    <section class="grid">
      {"".join(cards_html)}
    </section>
  </main>
</body>
</html>
"""
    return sheet_html, width, height


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render 1..N candidate SVGs into a multi-context 2x PNG contact sheet."
    )
    parser.add_argument("variants", nargs="+", help="PATH, CODE:LABEL:SYMBOL_SVG, or CODE:LABEL:SYMBOL_SVG:APP_SVG")
    parser.add_argument("--out", required=True, help="Output PNG path (or HTML path with --html-only)")
    parser.add_argument("--html-out", help="Optional path to also write the generated HTML")
    parser.add_argument("--html-only", action="store_true", help="Write HTML to --out without launching a browser")
    parser.add_argument("--title", default="Brand Icon Candidates", help="Contact sheet title")
    parser.add_argument("--brand", default="Brand", help="Service wordmark shown in tabs and headers")
    parser.add_argument("--app-bg", default="#FFFFFF", help="App icon full-bleed background hex (default: #FFFFFF)")
    parser.add_argument("--safe-ratio", type=float, default=0.62, help="Symbol width ratio inside app icon (default: 0.62)")
    parser.add_argument("--scale", type=int, default=2, help="Device pixel ratio for PNG output (default: 2)")
    parser.add_argument("--browser", help="Explicit Chrome/Chromium executable path")
    args = parser.parse_args(argv)

    variants = [parse_variant_spec(raw, idx) for idx, raw in enumerate(args.variants)]
    sheet_html, width, height = build_sheet_html(
        variants,
        title=args.title,
        brand=args.brand,
        app_bg=args.app_bg,
        safe_ratio=args.safe_ratio,
    )

    out_path = Path(args.out)
    if args.html_only:
        atomic_write_text(out_path, sheet_html)
        print(f"Wrote contact sheet HTML: {out_path} ({width}x{height})")
        return 0

    if args.html_out:
        atomic_write_text(Path(args.html_out), sheet_html)

    browser = find_browser(args.browser)
    render_html_to_png(
        sheet_html,
        out_path,
        width,
        height,
        scale=args.scale,
        transparent=False,
        browser=browser,
    )
    print(f"Wrote contact sheet PNG: {out_path} ({width * args.scale}x{height * args.scale}px @ {args.scale}x)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
