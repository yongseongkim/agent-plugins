"""Shared SVG helpers and headless Chromium screenshot rendering."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET


HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
XML_PROLOG_RE = re.compile(r"^\s*(?:<\?xml[\s\S]*?\?>\s*|<!DOCTYPE[\s\S]*?>\s*|<!--[\s\S]*?-->\s*)*")
SVG_OPEN_TAG_RE = re.compile(r"<svg\b([^>]*)>", re.DOTALL)
SVG_CLOSE_TAG_RE = re.compile(r"</svg\s*>\s*$", re.DOTALL)
ATTR_RE = re.compile(r'([:\w-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')

# 내부 중첩 <svg>로 옮길 때 배치·크기를 덮어쓰는 속성만 빼고, 자식 요소가 물려받는 fill·stroke 같은 속성은 유지한다.
INNER_SVG_STRIPPED_ATTRS = frozenset({
    "xmlns",
    "width",
    "height",
    "x",
    "y",
    "viewBox",
    "preserveAspectRatio",
    "style",
    "class",
})

KNOWN_BROWSER_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)

KNOWN_BROWSER_BINS = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "brave-browser",
    "microsoft-edge",
)


def local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_hex_color(value: str) -> tuple[int, int, int]:
    cleaned = value.strip()
    match = HEX_COLOR_RE.match(cleaned)
    if not match:
        raise ValueError(f"Expected #RGB or #RRGGBB hex color, got: {value!r}")
    raw = match.group(1)
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def normalize_hex_color(value: str) -> str:
    r, g, b = parse_hex_color(value)
    return f"#{r:02X}{g:02X}{b:02X}"


def parse_viewbox(svg_text: str) -> tuple[float, float, float, float]:
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML: {exc}") from exc
    if local_tag(root.tag) != "svg":
        raise ValueError(f"Root element must be <svg>, got <{local_tag(root.tag)}>")
    raw = root.attrib.get("viewBox")
    if not raw:
        raise ValueError("SVG must declare a viewBox attribute")
    parts = [part for part in re.split(r"[\s,]+", raw.strip()) if part]
    if len(parts) != 4:
        raise ValueError(f"viewBox must have 4 numeric values, got: {raw!r}")
    try:
        min_x, min_y, width, height = (float(part) for part in parts)
    except ValueError as exc:
        raise ValueError(f"viewBox values must be numeric, got: {raw!r}") from exc
    if width <= 0 or height <= 0:
        raise ValueError(f"viewBox width and height must be positive, got: {width}x{height}")
    return min_x, min_y, width, height


def format_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.4f}".rstrip("0").rstrip(".")


def scope_svg_ids(svg_text: str, prefix: str) -> str:
    """Prefix every id and internal #id reference so multiple inline SVGs never collide."""
    if not prefix:
        return svg_text
    ids = set(re.findall(r'\bid\s*=\s*"([^"]+)"', svg_text))
    ids.update(re.findall(r"\bid\s*=\s*'([^']+)'", svg_text))
    if not ids:
        return svg_text

    result = svg_text
    # 새 접두사를 붙인 ID가 기존에 있던 더 긴 ID와 겹쳐 두 번 치환되지 않도록 긴 ID부터 바꾼다.
    for old_id in sorted(ids, key=len, reverse=True):
        new_id = f"{prefix}{old_id}"
        escaped = re.escape(old_id)
        result = re.sub(
            rf'(\bid\s*=\s*)(["\']){escaped}\2',
            lambda m, repl=new_id: f"{m.group(1)}{m.group(2)}{repl}{m.group(2)}",
            result,
        )
        result = re.sub(
            rf'(url\(\s*["\']?)#{escaped}(["\']?\s*\))',
            lambda m, repl=new_id: f"{m.group(1)}#{repl}{m.group(2)}",
            result,
        )
        result = re.sub(
            rf'(\b(?:xlink:)?href\s*=\s*)(["\'])#{escaped}\2',
            lambda m, repl=new_id: f"{m.group(1)}{m.group(2)}#{repl}{m.group(2)}",
            result,
        )
    return result


def build_app_icon_svg(symbol_svg: str, bg_color: str = "#FFFFFF", safe_ratio: float = 0.62) -> str:
    """Wrap a tight-cropped transparent symbol SVG inside a full-bleed app icon canvas."""
    if not (0.1 <= safe_ratio <= 1.0):
        raise ValueError(f"safe_ratio must be between 0.1 and 1.0, got: {safe_ratio}")
    bg_hex = normalize_hex_color(bg_color)
    min_x, min_y, vb_w, vb_h = parse_viewbox(symbol_svg)

    stripped = XML_PROLOG_RE.sub("", symbol_svg).strip()
    open_match = SVG_OPEN_TAG_RE.match(stripped)
    if not open_match:
        raise ValueError("Could not locate opening <svg> tag")
    open_attrs_raw = open_match.group(1)
    if open_attrs_raw.rstrip().endswith("/"):
        inner_body = ""
        open_attrs_raw = open_attrs_raw.rstrip()[:-1]
    else:
        after_open = stripped[open_match.end():]
        close_match = SVG_CLOSE_TAG_RE.search(after_open)
        if not close_match:
            raise ValueError("Could not locate closing </svg> tag")
        inner_body = after_open[:close_match.start()]

    preserved_attrs = []
    outer_namespaces = []
    for attr_name, dq_val, sq_val in ATTR_RE.findall(open_attrs_raw):
        attr_val = dq_val if dq_val != "" or f'{attr_name}=""' in open_attrs_raw else sq_val
        if attr_name.startswith("xmlns:"):
            outer_namespaces.append(f'{attr_name}="{attr_val}"')
            continue
        if attr_name in INNER_SVG_STRIPPED_ATTRS:
            continue
        preserved_attrs.append(f'{attr_name}="{attr_val}"')

    inner_size = 100.0 * safe_ratio
    margin = (100.0 - inner_size) / 2.0
    viewbox_str = " ".join(format_number(v) for v in (min_x, min_y, vb_w, vb_h))
    ns_suffix = (" " + " ".join(outer_namespaces)) if outer_namespaces else ""
    extra_suffix = (" " + " ".join(preserved_attrs)) if preserved_attrs else ""

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg"{ns_suffix} viewBox="0 0 100 100">\n'
        f'  <rect width="100" height="100" fill="{bg_hex}"/>\n'
        f'  <svg x="{format_number(margin)}" y="{format_number(margin)}" '
        f'width="{format_number(inner_size)}" height="{format_number(inner_size)}" '
        f'viewBox="{viewbox_str}" preserveAspectRatio="xMidYMid meet"{extra_suffix}>\n'
        f"{inner_body.strip()}\n"
        f"  </svg>\n"
        f"</svg>\n"
    )


def strip_xml_prolog(svg_text: str) -> str:
    return XML_PROLOG_RE.sub("", svg_text).strip()


def prepare_inline_svg(svg_text: str, prefix: str) -> str:
    """Normalize an SVG for responsive inline embedding inside a fixed preview box."""
    parse_viewbox(svg_text)
    cleaned = scope_svg_ids(strip_xml_prolog(svg_text), prefix)
    match = SVG_OPEN_TAG_RE.match(cleaned)
    if not match:
        raise ValueError("Could not locate opening <svg> tag")
    attrs_raw = match.group(1)
    self_closing = attrs_raw.rstrip().endswith("/")
    if self_closing:
        attrs_raw = attrs_raw.rstrip()[:-1]

    # 원본 width·height 대신 100%를 지정해 미리보기 상자 안에서 viewBox 비율대로 크기를 맞춘다.
    kept_attrs = []
    for attr_name, dq_val, sq_val in ATTR_RE.findall(attrs_raw):
        if attr_name in ("width", "height"):
            continue
        attr_val = dq_val if dq_val != "" or f'{attr_name}=""' in attrs_raw else sq_val
        kept_attrs.append(f'{attr_name}="{attr_val}"')
    kept_attrs.extend(['width="100%"', 'height="100%"'])
    closing = "/>" if self_closing else ">"
    return f"<svg {' '.join(kept_attrs)}{closing}" + cleaned[match.end():]


def find_browser(explicit: str | None = None) -> Path:
    override = explicit or os.environ.get("GENERATE_ICON_BROWSER")
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"Configured browser executable does not exist: {candidate}")

    for raw in KNOWN_BROWSER_PATHS:
        candidate = Path(raw)
        if candidate.is_file():
            return candidate
    for name in KNOWN_BROWSER_BINS:
        found = shutil.which(name)
        if found:
            return Path(found)
    raise FileNotFoundError(
        "No Chrome or Chromium executable found. Install Chrome/Chromium or pass --browser PATH."
    )


def atomic_write_bytes(target: Path, payload: bytes) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    return target


def atomic_write_text(target: Path, content: str) -> Path:
    return atomic_write_bytes(target, content.encode("utf-8"))


def render_html_to_png(
    html_text: str,
    out_png: Path,
    width: int,
    height: int,
    *,
    scale: int = 1,
    transparent: bool = True,
    browser: Path | None = None,
) -> Path:
    """Render an HTML document to a PNG using headless Chrome/Chromium."""
    executable = browser or find_browser()
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="generate-icon-render-") as tmp:
        tmp_dir = Path(tmp)
        html_path = tmp_dir / "render.html"
        html_path.write_text(html_text, encoding="utf-8")
        profile_dir = tmp_dir / "profile"
        staged_png = tmp_dir / "output.png"

        command = [
            str(executable),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            f"--force-device-scale-factor={scale}",
            f"--window-size={width},{height}",
        ]
        if transparent:
            command.append("--default-background-color=00000000")
        command.extend([f"--screenshot={staged_png}", html_path.as_uri()])

        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0 or not staged_png.is_file() or staged_png.stat().st_size == 0:
            snippet = (result.stderr or result.stdout).strip()[-1000:]
            raise RuntimeError(f"Headless browser render failed (rc={result.returncode}): {snippet}")
        atomic_write_bytes(out_png, staged_png.read_bytes())
    return out_png


def wrap_svg_as_html(svg_text: str, width: int, height: int, *, background: str = "transparent") -> str:
    # macOS Chrome --headless=new에서 180·192px 크기로 100% 레이아웃을 렌더하면 빈 이미지가 나올 수 있다.
    # px 크기를 직접 지정하고, 중첩된 내부 <svg>를 건드리지 않도록 직계 자식(body>svg)에만 적용한다.
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><style>"
        f"html,body{{margin:0;padding:0;width:{width}px;height:{height}px;background:{background};overflow:hidden;}}"
        f"body>svg{{display:block;width:{width}px;height:{height}px;}}"
        f"</style></head><body>{strip_xml_prolog(svg_text)}</body></html>"
    )
