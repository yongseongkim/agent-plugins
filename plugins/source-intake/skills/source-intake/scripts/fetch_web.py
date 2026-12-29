#!/usr/bin/env python3
"""공개 웹 아티클·뉴스레터 HTML에서 메타데이터, 본문 Markdown, 이미지·링크 목록을 추출한다."""
from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    SCHEMA_VERSION,
    build_objective_summary,
    dedupe_preserve_order,
    normalize_markdown,
    normalize_url,
    parse_any_date,
    sha256_16,
    sha256_text,
    utc_now_iso,
    write_intake_bundle,
)

USER_AGENT = "source-intake/1.0 (+https://github.com/yongseongkim/agent-plugins)"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
BLOCKED_HTTP_CODES = {401, 402, 403, 407, 429, 451}
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside", "form", "button", "iframe"}
BLOCK_TAGS = {"p", "div", "section", "article", "main", "blockquote", "pre", "li", "tr", "hr", "figcaption"}
HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

CHALLENGE_PATTERNS = (
    re.compile(r"cf-challenge|challenge-platform|__cf_chl_", re.IGNORECASE),
    re.compile(r"<title>\s*(?:just a moment\.\.\.|attention required!\s*\|\s*cloudflare)\s*</title>", re.IGNORECASE),
    re.compile(r"(?:class|id)\s*=\s*[\"'][^\"']*(?:g-recaptcha|h-captcha|cf-turnstile)[^\"']*[\"']", re.IGNORECASE),
    re.compile(r"verify you are human|please enable js and disable any ad blocker", re.IGNORECASE),
)
PAYWALL_BODY_RE = re.compile(
    r"(?:this post is for paid subscribers|subscribe to continue reading|already a paid subscriber\?\s*sign in|sign in to continue reading)",
    re.IGNORECASE,
)


class BlockedSourceError(RuntimeError):
    """로그인·유료벽·CAPTCHA·차단 응답으로 공개 추출을 진행할 수 없을 때 발생한다."""

    def __init__(self, reason: str, *, url: str, http_status: int | None = None, code: str = "access-blocked"):
        super().__init__(reason)
        self.reason = reason
        self.url = url
        self.http_status = http_status
        self.code = code

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "status": "blocked",
            "code": self.code,
            "httpStatus": self.http_status,
            "url": self.url,
            "reason": self.reason,
        }


def _first_srcset_url(srcset: str) -> str | None:
    for part in srcset.split(","):
        tokens = part.strip().split()
        if tokens and not tokens[0].startswith("data:"):
            return tokens[0]
    return None


def _extract_json_ld_objects(raw_blocks: list[str]) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for raw in raw_blocks:
        text = raw.strip()
        if not text:
            continue
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            continue
        queue: list[Any] = [parsed]
        while queue:
            current = queue.pop(0)
            if isinstance(current, list):
                queue.extend(current)
            elif isinstance(current, dict):
                objects.append(current)
                if "@graph" in current and isinstance(current["@graph"], list):
                    queue.extend(current["@graph"])
    return objects


def _extract_json_ld_author(obj: dict[str, Any]) -> str | None:
    author = obj.get("author")
    if isinstance(author, str) and author.strip():
        return author.strip()
    if isinstance(author, dict):
        name = author.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    if isinstance(author, list):
        names = []
        for entry in author:
            if isinstance(entry, str) and entry.strip():
                names.append(entry.strip())
            elif isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"].strip():
                names.append(entry["name"].strip())
        if names:
            return ", ".join(dedupe_preserve_order(names))
    return None


class _WebHtmlParser(HTMLParser):
    """표준 라이브러리 HTMLParser로 메타데이터와 <article>/<main>/<body> 본문을 분리 추출한다."""

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.language: str | None = None
        self.title_parts: list[str] = []
        self.in_title = False
        self.in_json_ld = False
        self.json_ld_buf: list[str] = []
        self.json_ld_blocks: list[str] = []
        self.meta: dict[str, str] = {}
        self.canonical_href: str | None = None
        self.time_datetimes: list[str] = []
        self.rel_authors: list[str] = []
        self._current_rel_author: list[str] = []
        self.in_rel_author = False

        # 컨테이너별(article, main, body) Markdown 조각·이미지·링크를 각각 모은다.
        self.scopes: dict[str, dict[str, Any]] = {
            name: {"tokens": [], "images": [], "links": [], "headings": []}
            for name in ("article", "main", "body")
        }
        self.scope_depth = {"article": 0, "main": 0, "body": 0}
        self.skip_depth = 0
        self.in_pre = 0
        self.in_code = 0
        self.in_blockquote = 0
        self.list_stack: list[dict[str, Any]] = []
        self.heading_stack: list[dict[str, Any]] = []
        self.link_stack: list[dict[str, Any]] = []

    def _active_scopes(self) -> list[str]:
        return [name for name, depth in self.scope_depth.items() if depth > 0]

    def _emit(self, text: str) -> None:
        if not text:
            return
        if self.heading_stack:
            self.heading_stack[-1]["text"].append(text)
            return
        if self.link_stack:
            self.link_stack[-1]["text"].append(text)
            return
        for scope in self._active_scopes():
            self.scopes[scope]["tokens"].append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag == "html" and attr_map.get("lang") and not self.language:
            self.language = attr_map["lang"].strip()
        elif tag == "base" and attr_map.get("href"):
            self.base_url = urljoin(self.base_url, attr_map["href"].strip())
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or attr_map.get("http-equiv") or "").strip().lower()
            content = attr_map.get("content", "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif tag == "link":
            rel = attr_map.get("rel", "").lower().split()
            if "canonical" in rel and attr_map.get("href") and not self.canonical_href:
                self.canonical_href = urljoin(self.base_url, attr_map["href"].strip())
        elif tag == "script" and "ld+json" in attr_map.get("type", "").lower():
            self.in_json_ld = True
            self.json_ld_buf = []
        elif tag == "time" and attr_map.get("datetime"):
            self.time_datetimes.append(attr_map["datetime"].strip())

        if tag == "a" and "author" in attr_map.get("rel", "").lower().split():
            self.in_rel_author = True
            self._current_rel_author = []

        if tag in self.scope_depth:
            self.scope_depth[tag] += 1

        if tag in SKIP_TAGS:
            if tag not in VOID_TAGS:
                self.skip_depth += 1
            return

        if self.skip_depth > 0 or not self._active_scopes():
            return

        if tag in HEADING_TAGS:
            self.heading_stack.append({"level": HEADING_TAGS[tag], "text": []})
            return
        if tag == "a":
            href = attr_map.get("href", "").strip()
            resolved = normalize_url(href, base_url=self.base_url) if href and not href.startswith("#") else None
            # 제목(h1~h6) 안의 <a>는 제목 텍스트를 유지하고 URL이 제목 끝에 붙지 않게 표시한다.
            self.link_stack.append({"href": resolved, "text": [], "in_heading": bool(self.heading_stack)})
            return
        if tag == "img":
            raw_src = attr_map.get("src", "").strip()
            if not raw_src or raw_src.startswith("data:"):
                raw_src = attr_map.get("data-src", "").strip()
            if (not raw_src or raw_src.startswith("data:")) and attr_map.get("srcset"):
                raw_src = _first_srcset_url(attr_map["srcset"]) or ""
            resolved_img = normalize_url(raw_src, base_url=self.base_url) if raw_src else None
            alt = re.sub(r"\s+", " ", attr_map.get("alt", "").strip())
            if resolved_img:
                for scope in self._active_scopes():
                    self.scopes[scope]["images"].append({"url": resolved_img, "alt": alt})
                self._emit(f"\n\n![{alt}]({resolved_img})\n\n")
            return
        if tag == "br":
            self._emit("\n")
        elif tag == "hr":
            self._emit("\n\n---\n\n")
        elif tag == "pre":
            self.in_pre += 1
            self._emit("\n\n```\n")
        elif tag == "code":
            self.in_code += 1
            if not self.in_pre:
                self._emit("`")
        elif tag == "blockquote":
            self.in_blockquote += 1
            self._emit("\n\n> ")
        elif tag == "ul":
            self.list_stack.append({"ordered": False, "index": 0})
            self._emit("\n")
        elif tag == "ol":
            self.list_stack.append({"ordered": True, "index": 0})
            self._emit("\n")
        elif tag == "li":
            if self.list_stack:
                top = self.list_stack[-1]
                top["index"] += 1
                indent = "  " * (len(self.list_stack) - 1)
                prefix = f"{top['index']}. " if top["ordered"] else "- "
                self._emit(f"\n{indent}{prefix}")
            else:
                self._emit("\n- ")
        elif tag in {"p", "figcaption"}:
            self._emit("\n\n")
        elif tag == "tr":
            self._emit("\n| ")
        elif tag in {"td", "th"}:
            pass

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        elif tag == "script" and self.in_json_ld:
            self.in_json_ld = False
            self.json_ld_blocks.append("".join(self.json_ld_buf))
            self.json_ld_buf = []
        elif tag == "a" and self.in_rel_author:
            self.in_rel_author = False
            author_text = re.sub(r"\s+", " ", "".join(self._current_rel_author)).strip()
            if author_text:
                self.rel_authors.append(author_text)
            self._current_rel_author = []

        if tag in SKIP_TAGS:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            if tag in self.scope_depth and self.scope_depth[tag] > 0:
                self.scope_depth[tag] -= 1
            return

        if self.skip_depth == 0 and self._active_scopes():
            if tag in HEADING_TAGS and self.heading_stack:
                entry = self.heading_stack.pop()
                if self.link_stack:
                    self.link_stack[-1]["had_heading"] = True
                text = re.sub(r"\s+", " ", "".join(entry["text"])).strip()
                if text:
                    hashes = "#" * entry["level"]
                    for scope in self._active_scopes():
                        self.scopes[scope]["headings"].append({"level": entry["level"], "text": text})
                        self.scopes[scope]["tokens"].append(f"\n\n{hashes} {text}\n\n")
            elif tag == "a" and self.link_stack:
                entry = self.link_stack.pop()
                label = re.sub(r"\s+", " ", "".join(entry["text"])).strip()
                href = entry["href"]
                if href:
                    for scope in self._active_scopes():
                        self.scopes[scope]["links"].append(href)
                if entry.get("in_heading") or entry.get("had_heading"):
                    # 제목과 겹친 <a>는 텍스트가 이미 제목으로 출력됐으므로 URL을 중복 출력하지 않는다.
                    pass
                elif href and label:
                    self._emit(f"[{label}]({href})")
                elif label:
                    self._emit(label)
                elif href:
                    self._emit(href)
            elif tag == "pre" and self.in_pre > 0:
                self.in_pre -= 1
                self._emit("\n```\n\n")
            elif tag == "code" and self.in_code > 0:
                self.in_code -= 1
                if not self.in_pre:
                    self._emit("`")
            elif tag == "blockquote" and self.in_blockquote > 0:
                self.in_blockquote -= 1
                self._emit("\n\n")
            elif tag in {"ul", "ol"} and self.list_stack:
                self.list_stack.pop()
                self._emit("\n\n")
            elif tag in {"td", "th"}:
                self._emit(" | ")
            elif tag in {"p", "figcaption"}:
                self._emit("\n\n")

        if tag in self.scope_depth and self.scope_depth[tag] > 0:
            self.scope_depth[tag] -= 1

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.in_json_ld:
            self.json_ld_buf.append(data)
        if self.in_rel_author:
            self._current_rel_author.append(data)
        if self.skip_depth > 0 or not self._active_scopes():
            return
        if self.in_pre:
            self._emit(data)
            return
        cleaned = re.sub(r"\s+", " ", data)
        if cleaned:
            self._emit(cleaned)


def _clean_markdown_tokens(tokens: list[str]) -> str:
    raw = "".join(tokens)
    lines = []
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith(("#", "-", "*", ">", "|", "```")) or re.match(r"^\d+\.\s", stripped):
            lines.append(line.rstrip())
        else:
            lines.append(stripped)
    joined = "\n".join(lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return normalize_markdown(joined)


def _build_sections_from_markdown(markdown_text: str, default_heading: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    current_heading = default_heading
    current_lines: list[str] = []

    def flush() -> None:
        body = " ".join(
            line.strip()
            for line in current_lines
            if line.strip() and not line.strip().startswith("![") and not line.strip().startswith("```")
        )
        body = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", body)
        body = re.sub(r"\s+", " ", body).strip()
        if not body:
            return
        summary = build_objective_summary([body], fallback=body[:240], max_sentences=2)
        sections.append({
            "location": current_heading,
            "heading": current_heading,
            "summary": summary,
            "evidence": [],
        })

    for line in markdown_text.splitlines():
        heading_match = re.match(r"^#{1,6}\s+(.+)$", line.strip())
        if heading_match:
            flush()
            current_heading = heading_match.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)
    flush()
    return sections


def _detect_access_block(
    html_text: str,
    url: str,
    body_markdown: str,
    json_ld_objects: list[dict[str, Any]],
) -> BlockedSourceError | None:
    for pattern in CHALLENGE_PATTERNS:
        if pattern.search(html_text):
            return BlockedSourceError(
                "Anti-bot or CAPTCHA challenge detected; do not bypass automatically.",
                url=url,
                code="captcha-or-bot-challenge",
            )

    for obj in json_ld_objects:
        accessible = obj.get("isAccessibleForFree")
        if accessible is False or (isinstance(accessible, str) and accessible.strip().lower() == "false"):
            return BlockedSourceError(
                "Paywalled content indicated by structured metadata (isAccessibleForFree=false).",
                url=url,
                code="paywall-detected",
            )

    plain_len = len(re.sub(r"\s+", " ", body_markdown).strip())
    if plain_len < 300 and PAYWALL_BODY_RE.search(html_text):
        return BlockedSourceError(
            "Subscriber paywall or login wall detected with truncated body.",
            url=url,
            code="paywall-detected",
        )
    return None


def extract_web_html(
    html_text: str,
    url: str,
    *,
    feed_url: str | None = None,
    fetched_at: str | None = None,
) -> tuple[dict[str, Any], str]:
    """HTML 문자열에서 source_item.json 사전과 정규화 content.md를 생성한다."""
    normalized_input_url = normalize_url(url)
    if not normalized_input_url:
        raise ValueError(f"Invalid web URL: {url}")

    parser = _WebHtmlParser(normalized_input_url)
    parser.feed(html_text)
    parser.close()

    json_ld_objects = _extract_json_ld_objects(parser.json_ld_blocks)

    # <article> -> <main> -> <body> 순으로 본문 텍스트가 충분한 컨테이너를 선택한다.
    chosen_scope = "body"
    for scope_name in ("article", "main", "body"):
        candidate_md = _clean_markdown_tokens(parser.scopes[scope_name]["tokens"])
        if len(candidate_md.strip()) >= 80 or scope_name == "body":
            chosen_scope = scope_name
            body_md = candidate_md
            break

    blocked = _detect_access_block(html_text, normalized_input_url, body_md, json_ld_objects)
    if blocked is not None:
        raise blocked

    # 메타데이터 우선순위 정규화
    canonical_raw = parser.canonical_href or parser.meta.get("og:url") or normalized_input_url
    canonical_url = normalize_url(canonical_raw, base_url=normalized_input_url) or normalized_input_url

    ld_title = next(
        (obj.get("headline") or obj.get("name") for obj in json_ld_objects if isinstance(obj.get("headline") or obj.get("name"), str)),
        None,
    )
    first_h1 = next((h["text"] for h in parser.scopes[chosen_scope]["headings"] if h["level"] == 1), None)
    html_title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip() or None
    title = (
        parser.meta.get("og:title")
        or parser.meta.get("twitter:title")
        or ld_title
        or first_h1
        or html_title
        or canonical_url
    ).strip()

    ld_author = next((a for obj in json_ld_objects if (a := _extract_json_ld_author(obj))), None)
    rel_author = ", ".join(dedupe_preserve_order(parser.rel_authors)) or None
    author = (
        ld_author
        or parser.meta.get("author")
        or parser.meta.get("article:author")
        or rel_author
    )
    if author:
        author = author.strip() or None

    ld_publisher = None
    for obj in json_ld_objects:
        pub = obj.get("publisher")
        if isinstance(pub, dict) and isinstance(pub.get("name"), str) and pub["name"].strip():
            ld_publisher = pub["name"].strip()
            break
    site_name = (
        parser.meta.get("og:site_name")
        or ld_publisher
        or (urlsplit(canonical_url).hostname or "")
    ).strip() or None

    ld_published = next(
        (obj.get("datePublished") for obj in json_ld_objects if obj.get("datePublished")),
        None,
    )
    published_raw = (
        ld_published
        or parser.meta.get("article:published_time")
        or parser.meta.get("pubdate")
        or parser.meta.get("publish_date")
        or parser.meta.get("dc.date")
        or (parser.time_datetimes[0] if parser.time_datetimes else None)
    )
    published_at = parse_any_date(published_raw)

    language = parser.language or parser.meta.get("content-language") or parser.meta.get("og:locale")
    if language:
        language = language.split(",")[0].strip().split("_")[0].split("-")[0].lower() or None

    meta_description = parser.meta.get("og:description") or parser.meta.get("description") or ""

    images_raw = parser.scopes[chosen_scope]["images"]
    image_urls = dedupe_preserve_order(img["url"] for img in images_raw)
    links = dedupe_preserve_order(
        href for href in parser.scopes[chosen_scope]["links"] if href != canonical_url
    )

    sections = _build_sections_from_markdown(body_md, default_heading=title)

    # 최종 content.md는 제목 헤더를 포함해 독립 문서로 읽을 수 있게 구성한다.
    if body_md.lstrip().startswith("# "):
        content_md = body_md
    else:
        content_md = normalize_markdown(f"# {title}\n\n{body_md}")

    plain_words = re.findall(r"\S+", re.sub(r"[#*_`>\[\]()!|-]+", " ", body_md))
    summary_candidates = [meta_description] + [s["summary"] for s in sections[:3]]
    summary = build_objective_summary(summary_candidates, fallback=title, max_sentences=4)

    unverified: list[str] = []
    if image_urls:
        unverified.append(
            f"Extracted {len(image_urls)} embedded image URL(s); inspect charts or figures directly before citing visual numbers."
        )
    if not body_md.strip():
        unverified.append("Main HTML body was empty after removing navigation and script elements.")

    source_item: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "sourceKey": f"web:{sha256_16(canonical_url)}",
        "sourceType": "web_article",
        "canonicalUrl": canonical_url,
        "title": title,
        "author": author,
        "channelOrPublisher": site_name,
        "publishedAt": published_at,
        "fetchedAt": fetched_at or utc_now_iso(),
        "language": language,
        "contentFile": "content.md",
        "payloadSha256": sha256_text(content_md),
        "summary": summary,
        "sections": sections,
        "visualEvidence": [],
        "claims": [],
        "links": links,
        "unverified": unverified,
        "sourceMeta": {
            "web": {
                "feedUrl": feed_url,
                "siteName": site_name,
                "wordCount": len(plain_words),
                "imageUrls": image_urls,
            }
        },
    }
    return source_item, content_md


def fetch_html(url: str, timeout: int = 20, max_bytes: int = MAX_RESPONSE_BYTES) -> tuple[str, str]:
    """공개 URL에서 HTML을 내려받는다. 로그인·차단·유료벽 응답은 우회하지 않고 실패를 반환한다."""
    normalized = normalize_url(url)
    if not normalized:
        raise ValueError(f"Invalid web URL: {url}")
    req = Request(
        normalized,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            final_path = urlsplit(final_url).path.lower()
            orig_path = urlsplit(normalized).path.lower()
            if any(seg in final_path for seg in ("/login", "/signin", "/sign-in")) and not any(
                seg in orig_path for seg in ("/login", "/signin", "/sign-in")
            ):
                raise BlockedSourceError(
                    f"Redirected to login page ({final_url}); authentication is required.",
                    url=final_url,
                    http_status=resp.status,
                    code="login-required",
                )
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise RuntimeError(f"Web response exceeded {max_bytes} bytes limit: {final_url}")
            charset = resp.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace"), final_url
    except HTTPError as exc:
        if exc.code in BLOCKED_HTTP_CODES:
            raise BlockedSourceError(
                f"HTTP {exc.code} blocked public access to {normalized}.",
                url=normalized,
                http_status=exc.code,
                code=f"http-{exc.code}",
            ) from exc
        raise RuntimeError(f"HTTP {exc.code} fetching {normalized}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error fetching {normalized}: {exc.reason}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Public web article or newsletter URL")
    parser.add_argument("--html-file", type=Path, help="Read already-saved local HTML instead of fetching over the network")
    parser.add_argument("--feed-url", help="Originating RSS/Atom feed URL if discovered from a feed")
    parser.add_argument("--out-dir", type=Path, help="Directory to write source_item.json and content.md")
    parser.add_argument("--timeout", type=int, default=20, help="HTTP timeout in seconds (default: 20)")
    args = parser.parse_args()

    try:
        if args.html_file:
            html_text = args.html_file.read_text(encoding="utf-8")
            resolved_url = args.url
        else:
            html_text, resolved_url = fetch_html(args.url, timeout=args.timeout)
        source_item, content_md = extract_web_html(html_text, resolved_url, feed_url=args.feed_url)
    except BlockedSourceError as exc:
        sys.stdout.write(json.dumps(exc.to_dict(), ensure_ascii=False, indent=2) + "\n")
        sys.exit(1)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    if args.out_dir:
        item_path, content_path = write_intake_bundle(args.out_dir, source_item, content_md)
        sys.stdout.write(
            json.dumps(
                {
                    "ok": True,
                    "sourceKey": source_item["sourceKey"],
                    "sourceItem": str(item_path),
                    "contentFile": str(content_path),
                    "imageCount": len(source_item["sourceMeta"]["web"]["imageUrls"]),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
    else:
        sys.stdout.write(json.dumps(source_item, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
