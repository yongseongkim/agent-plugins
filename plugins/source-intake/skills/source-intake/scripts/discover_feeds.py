#!/usr/bin/env python3
"""RSS 2.0, Atom 1.0, YouTube 채널 RSS 피드에서 신규 항목을 탐색한다."""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    extract_youtube_video_id,
    normalize_url,
    parse_any_date,
    parse_iso_datetime,
    sha256_16,
    utc_now_iso,
)

USER_AGENT = "source-intake/1.0 (+https://github.com/yongseongkim/agent-plugins)"
YOUTUBE_CHANNEL_FEED_TEMPLATE = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
MAX_FEED_BYTES = 10 * 1024 * 1024


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _child_text(element: ET.Element, *names: str) -> str | None:
    target = set(names)
    for child in element:
        if _local_name(child.tag) in target:
            text = (child.text or "").strip()
            if text:
                return text
    return None


def _descendant_text(element: ET.Element, *names: str) -> str | None:
    target = set(names)
    for node in element.iter():
        if node is element:
            continue
        if _local_name(node.tag) in target:
            text = (node.text or "").strip()
            if text:
                return text
    return None


def _atom_link(element: ET.Element) -> str | None:
    fallback = None
    for child in element:
        if _local_name(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if not href:
            continue
        rel = (child.attrib.get("rel") or "alternate").strip().lower()
        if rel == "alternate":
            return href
        if fallback is None and rel != "self":
            fallback = href
    return fallback


def _atom_author(element: ET.Element) -> str | None:
    for child in element:
        if _local_name(child.tag) == "author":
            name = _child_text(child, "name")
            if name:
                return name
            text = (child.text or "").strip()
            if text:
                return text
    return None


def _build_entry(
    *,
    title: str | None,
    url: str | None,
    published_raw: str | None,
    author: str | None,
    publisher: str | None,
    feed_url: str | None,
    summary: str | None,
    yt_video_id: str | None = None,
) -> dict[str, Any] | None:
    canonical = normalize_url(url or "") if url else None
    video_id = yt_video_id or (extract_youtube_video_id(canonical) if canonical else None)
    if video_id:
        source_type = "youtube"
        source_key = f"yt:{video_id}"
        canonical = f"https://www.youtube.com/watch?v={video_id}"
    elif canonical:
        source_type = "web_article"
        source_key = f"web:{sha256_16(canonical)}"
    else:
        return None

    item: dict[str, Any] = {
        "sourceType": source_type,
        "sourceKey": source_key,
        "title": (title or "").strip() or canonical,
        "url": url or canonical,
        "canonicalUrl": canonical,
        "publishedAt": parse_any_date(published_raw),
        "author": author.strip() if author else None,
        "channelOrPublisher": publisher.strip() if publisher else None,
        "feedUrl": feed_url,
        "summary": summary.strip() if summary else None,
    }
    if video_id:
        item["videoId"] = video_id
    return item


def parse_feed_xml(xml_text: str, feed_url: str | None = None) -> dict[str, Any]:
    """RSS 2.0, Atom 1.0, YouTube 채널 Atom XML을 정규화된 항목 목록으로 파싱한다."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML feed: {exc}") from exc

    root_name = _local_name(root.tag).lower()
    items: list[dict[str, Any]] = []

    if root_name == "rss" or root_name == "rdf":
        channel = None
        for child in root:
            if _local_name(child.tag).lower() == "channel":
                channel = child
                break
        if channel is None:
            raise ValueError("RSS feed is missing <channel> element")
        feed_title = _child_text(channel, "title")
        feed_link = _child_text(channel, "link")
        item_elements = [child for child in channel if _local_name(child.tag).lower() == "item"]
        if not item_elements:
            # RSS 1.0(RDF)은 item이 루트 직속으로 놓인다.
            item_elements = [child for child in root if _local_name(child.tag).lower() == "item"]
        for node in item_elements:
            title = _child_text(node, "title")
            link = _child_text(node, "link") or _child_text(node, "guid")
            published_raw = _child_text(node, "pubDate", "date", "published", "updated")
            author = _child_text(node, "creator", "author")
            summary = _child_text(node, "description", "encoded", "summary")
            entry = _build_entry(
                title=title,
                url=link,
                published_raw=published_raw,
                author=author,
                publisher=feed_title,
                feed_url=feed_url,
                summary=summary,
            )
            if entry:
                items.append(entry)
        return {
            "feedType": "rss",
            "feedTitle": feed_title,
            "feedLink": normalize_url(feed_link) if feed_link else None,
            "feedUrl": feed_url,
            "items": items,
        }

    if root_name == "feed":
        feed_title = _child_text(root, "title")
        feed_link = _atom_link(root)
        feed_author = _atom_author(root)
        is_youtube_feed = False
        for node in root:
            if _local_name(node.tag).lower() != "entry":
                continue
            yt_video_id = _child_text(node, "videoId")
            if yt_video_id:
                is_youtube_feed = True
            title = _child_text(node, "title")
            link = _atom_link(node)
            if not link and yt_video_id:
                link = f"https://www.youtube.com/watch?v={yt_video_id}"
            published_raw = _child_text(node, "published", "updated")
            author = _atom_author(node) or feed_author
            summary = _child_text(node, "summary", "content") or _descendant_text(node, "description")
            entry = _build_entry(
                title=title,
                url=link,
                published_raw=published_raw,
                author=author,
                publisher=feed_title,
                feed_url=feed_url,
                summary=summary,
                yt_video_id=yt_video_id,
            )
            if entry:
                items.append(entry)
        return {
            "feedType": "youtube_atom" if is_youtube_feed else "atom",
            "feedTitle": feed_title,
            "feedLink": normalize_url(feed_link) if feed_link else None,
            "feedUrl": feed_url,
            "items": items,
        }

    raise ValueError(f"Unsupported feed root element: <{root.tag}>")


def filter_entries(
    entries: list[dict[str, Any]],
    since: str | None = None,
    include_undated: bool = False,
) -> list[dict[str, Any]]:
    """since(YYYY-MM-DD 또는 ISO-8601) 이후 항목만 남기고 sourceKey 기준으로 중복 제거·정렬한다."""
    since_dt: datetime | None = None
    if since:
        since_dt = parse_iso_datetime(since)
        if since_dt is None:
            raise ValueError(f"Invalid --since value (expected YYYY-MM-DD or ISO-8601): {since}")

    by_key: dict[str, dict[str, Any]] = {}
    for entry in entries:
        published_at = entry.get("publishedAt")
        pub_dt = parse_iso_datetime(published_at) if published_at else None
        if since_dt is not None:
            if pub_dt is None:
                if not include_undated:
                    continue
            elif pub_dt < since_dt:
                continue
        key = entry["sourceKey"]
        if key not in by_key:
            by_key[key] = entry

    def sort_key(item: dict[str, Any]) -> tuple[int, str, str]:
        pub = item.get("publishedAt") or ""
        return (1 if pub else 0, pub, item["sourceKey"])

    return sorted(by_key.values(), key=sort_key, reverse=True)


def load_feed_source(source: str, timeout: int = 15, max_bytes: int = MAX_FEED_BYTES) -> tuple[str, str]:
    """로컬 파일 경로 또는 HTTP/HTTPS URL에서 피드 XML 원문을 읽는다."""
    scheme = urlsplit(source).scheme.lower()
    if not scheme:
        path = Path(source)
        if not path.is_file():
            raise FileNotFoundError(f"Feed file not found: {source}")
        return path.read_text(encoding="utf-8"), str(path)
    if scheme not in {"http", "https"}:
        raise ValueError(
            f"Unsupported feed URL scheme '{scheme}': only http/https URLs or local file paths are allowed"
        )
    req = Request(source, headers={"User-Agent": USER_AGENT, "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml;q=0.9"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise RuntimeError(f"Feed response exceeded {max_bytes} bytes limit: {source}")
            charset = resp.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace"), source
    except HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} fetching feed {source}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error fetching feed {source}: {exc.reason}") from exc


def discover_feeds(
    sources: list[str],
    since: str | None = None,
    include_undated: bool = False,
    timeout: int = 15,
    fetched_at: str | None = None,
) -> dict[str, Any]:
    """여러 피드 URL·파일을 읽어 신규 항목 목록과 피드 요약을 JSON 구조로 반환한다."""
    if since and parse_iso_datetime(since) is None:
        raise ValueError(f"Invalid --since value (expected YYYY-MM-DD or ISO-8601): {since}")

    feeds_meta: list[dict[str, Any]] = []
    all_items: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for source in sources:
        try:
            xml_text, resolved_source = load_feed_source(source, timeout=timeout)
            parsed = parse_feed_xml(xml_text, feed_url=resolved_source)
            feeds_meta.append({
                "feedUrl": parsed["feedUrl"],
                "feedType": parsed["feedType"],
                "feedTitle": parsed["feedTitle"],
                "rawCount": len(parsed["items"]),
            })
            all_items.extend(parsed["items"])
        except (OSError, RuntimeError, ValueError) as exc:
            errors.append({"source": source, "error": str(exc)})

    filtered = filter_entries(all_items, since=since, include_undated=include_undated)
    return {
        "fetchedAt": fetched_at or utc_now_iso(),
        "since": since,
        "feeds": feeds_meta,
        "count": len(filtered),
        "items": filtered,
        "errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="*", help="RSS/Atom feed URLs or local XML file paths")
    parser.add_argument(
        "--channel-id",
        action="append",
        default=[],
        help="YouTube channel ID (repeatable); expanded to videos.xml Atom feed",
    )
    parser.add_argument("--since", help="Keep entries published on or after YYYY-MM-DD (or ISO-8601)")
    parser.add_argument("--include-undated", action="store_true", help="Keep entries without publishedAt when --since is set")
    parser.add_argument("--timeout", type=int, default=15, help="HTTP timeout in seconds (default: 15)")
    parser.add_argument("--out", type=Path, help="Optional path to write JSON output")
    args = parser.parse_args()

    sources = list(args.sources)
    for channel_id in args.channel_id:
        cleaned = channel_id.strip()
        if cleaned:
            sources.append(YOUTUBE_CHANNEL_FEED_TEMPLATE.format(channel_id=cleaned))
    if not sources:
        parser.exit(2, "Provide at least one feed URL, local XML file, or --channel-id\n")

    try:
        report = discover_feeds(
            sources,
            since=args.since,
            include_undated=args.include_undated,
            timeout=args.timeout,
        )
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")

    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)

    if report["errors"] and not report["feeds"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
