#!/usr/bin/env python3
"""X JSON(fxtwitter/vxtwitter/로컬 세션 정규화 번들)을 스레드·인용 트리·미디어 매니페스트·접근 등급이 정규화된 evidence_thread.json으로 변환한다."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sys
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_fetch_public_x():
    spec = importlib.util.spec_from_file_location("_x_analysis_fetch_public_x", SCRIPT_DIR / "fetch_public_x.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


download_media_file = _load_fetch_public_x().download_media_file

FORBIDDEN_AUTH_KEYS = {
    "cookie",
    "cookies",
    "auth_token",
    "ct0",
    "authorization",
    "bearer_token",
    "oauth_token",
    "oauth_token_secret",
}

TRACKING_QUERY_PARAMS = {
    "fbclid",
    "gclid",
    "igshid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "ref_url",
    "s",
    "t",
    "si",
}

URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATETIME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$"
)


def assert_no_auth_payload(payload: Any) -> None:
    """정규화 입력 JSON에 쿠키·인증 토큰 키가 섞여 있으면 즉시 거부한다."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            if str(key).lower() in FORBIDDEN_AUTH_KEYS and value:
                raise ValueError(
                    f"Refusing X payload containing credential/cookie field '{key}'; "
                    "credentials and cookies must never be stored in X JSON payloads."
                )
            assert_no_auth_payload(value)
    elif isinstance(payload, list):
        for item in payload:
            assert_no_auth_payload(item)


def normalize_url(url: str) -> str | None:
    raw = (url or "").strip()
    if not raw:
        return None
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or not parts.hostname:
        return None
    host = parts.hostname.lower()
    port = parts.port
    netloc = host if (port is None or (scheme == "http" and port == 80) or (scheme == "https" and port == 443)) else f"{host}:{port}"
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    filtered = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_PARAMS
    ]
    return urlunsplit((scheme, netloc, path, urlencode(filtered, doseq=True), ""))


def parse_timestamp(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return datetime.fromtimestamp(float(value), tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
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
    try:
        parsed = parsedate_to_datetime(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError):
        return None


def _normalize_handle(raw: Any) -> str | None:
    text = str(raw or "").strip().lstrip("@")
    return text or None


def _extract_urls(text: str) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for match in URL_IN_TEXT_RE.finditer(text or ""):
        norm = normalize_url(match.group(0).rstrip(".,;:!?)"))
        if norm and norm not in seen:
            seen.add(norm)
            urls.append(norm)
    return urls


def _extract_media_entries(post: dict[str, Any], *, source: str, status_id: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(url: Any, kind: str = "image", alt: Any = None) -> None:
        if not isinstance(url, str):
            return
        norm = normalize_url(url)
        if not norm or norm in seen:
            return
        seen.add(norm)
        entries.append({
            "statusId": status_id,
            "source": source,
            "kind": kind,
            "url": norm,
            "altText": str(alt).strip() if alt else None,
            "localPath": None,
        })

    media = post.get("media")
    if isinstance(media, dict):
        for group_key, default_kind in (("photos", "image"), ("videos", "video"), ("all", "image")):
            group = media.get(group_key)
            if isinstance(group, list):
                for item in group:
                    if isinstance(item, dict):
                        kind = str(item.get("type") or default_kind).lower()
                        if kind == "photo":
                            kind = "image"
                        add(item.get("url") or item.get("thumbnail_url"), kind=kind, alt=item.get("altText") or item.get("alt"))
    elif isinstance(media, list):
        for item in media:
            if isinstance(item, str):
                add(item)
            elif isinstance(item, dict):
                kind = str(item.get("type") or "image").lower()
                if kind == "photo":
                    kind = "image"
                add(
                    item.get("url") or item.get("media_url_https") or item.get("thumbnail_url"),
                    kind=kind,
                    alt=item.get("altText") or item.get("alt"),
                )

    for item in post.get("media_extended") or []:
        if isinstance(item, dict):
            kind = str(item.get("type") or "image").lower()
            add(item.get("url") or item.get("thumbnail_url"), kind=kind, alt=item.get("altText"))
    for url in post.get("mediaURLs") or post.get("mediaUrls") or []:
        add(url)
    return entries


def _extract_article_payload(raw: dict[str, Any]) -> tuple[str, dict[str, Any] | None, list[str]]:
    """fxtwitter X Article(장문 아티클) 응답에서 제목·본문 블록·커버 이미지 URL을 추출한다."""
    article = raw.get("article")
    if not isinstance(article, dict):
        return "", None, []

    title = str(article.get("title") or "").strip()
    preview = str(article.get("preview_text") or "").strip()
    blocks_out: list[str] = []

    content = article.get("content")
    if isinstance(content, dict) and isinstance(content.get("blocks"), list):
        for block in content["blocks"]:
            if not isinstance(block, dict):
                continue
            b_text = str(block.get("text") or "").strip()
            if not b_text:
                continue
            b_type = str(block.get("type") or "unstyled").lower()
            if b_type in {"header-one", "h1"}:
                blocks_out.append(f"# {b_text}")
            elif b_type in {"header-two", "h2"}:
                blocks_out.append(f"## {b_text}")
            elif b_type in {"header-three", "h3"}:
                blocks_out.append(f"### {b_text}")
            elif b_type in {"unordered-list-item", "ordered-list-item"}:
                blocks_out.append(f"- {b_text}")
            elif b_type == "blockquote":
                blocks_out.append(f"> {b_text}")
            else:
                blocks_out.append(b_text)
    elif isinstance(article.get("text"), str) and article["text"].strip():
        blocks_out.append(article["text"].strip())
    elif preview:
        blocks_out.append(preview)

    parts: list[str] = []
    if title:
        parts.append(title)
    parts.extend(blocks_out)
    combined = "\n\n".join(parts).strip()

    article_media_urls: list[str] = []
    cover = article.get("cover_media")
    if isinstance(cover, dict):
        media_info = cover.get("media_info") if isinstance(cover.get("media_info"), dict) else cover
        cover_url = media_info.get("original_img_url") or media_info.get("url")
        if isinstance(cover_url, str) and cover_url.strip():
            article_media_urls.append(cover_url.strip())
    for ent in article.get("media_entities") or []:
        if isinstance(ent, dict):
            info = ent.get("media_info") if isinstance(ent.get("media_info"), dict) else ent
            ent_url = info.get("original_img_url") or info.get("url")
            if isinstance(ent_url, str) and ent_url.strip():
                article_media_urls.append(ent_url.strip())

    meta = {
        "title": title or None,
        "previewText": preview or None,
        "blockCount": len(blocks_out),
    }
    return combined, meta, article_media_urls


def _infer_media_extension(url: str) -> str:
    """pbs.twimg.com?format=png 같은 쿼리 파라미터를 우선 확인해 이미지 확장자를 결정한다."""
    parts = urlsplit(url)
    fmt_vals = parse_qs(parts.query).get("format") or []
    if fmt_vals:
        fmt = fmt_vals[0].strip().lower().lstrip(".")
        if fmt == "jpeg":
            return ".jpg"
        if fmt in {"png", "jpg", "webp", "gif"}:
            return f".{fmt}"
    ext = Path(parts.path).suffix.lower()
    if ext == ".jpeg":
        return ".jpg"
    if ext in {".png", ".jpg", ".webp", ".gif"}:
        return ext
    return ".jpg"


def _normalize_single_post(raw: dict[str, Any]) -> dict[str, Any]:
    status_id = str(raw.get("id") or raw.get("tweetID") or raw.get("statusId") or raw.get("rest_id") or "").strip()
    if not status_id:
        raise ValueError("X post object is missing 'id', 'tweetID', or 'statusId'")

    author_obj = raw.get("author") if isinstance(raw.get("author"), dict) else {}
    author_name = (
        str(
            author_obj.get("name")
            or raw.get("user_name")
            or raw.get("authorName")
            or (raw.get("author") if isinstance(raw.get("author"), str) else "")
            or ""
        ).strip()
        or None
    )
    author_handle = _normalize_handle(
        author_obj.get("screen_name")
        or author_obj.get("handle")
        or raw.get("user_screen_name")
        or raw.get("authorHandle")
        or raw.get("screen_name")
        or raw.get("username")
    )
    raw_text = str(raw.get("text") or raw.get("full_text") or "").strip()
    article_text, article_meta, article_media_urls = _extract_article_payload(raw)
    if article_text:
        if not raw_text:
            text = article_text
        elif article_text not in raw_text:
            text = f"{raw_text}\n\n{article_text}"
        else:
            text = raw_text
    else:
        text = raw_text
    published_at = parse_timestamp(
        raw.get("created_timestamp")
        or raw.get("date_epoch")
        or raw.get("createdAt")
        or raw.get("created_at")
        or raw.get("date")
        or raw.get("publishedAt")
    )
    language = str(raw.get("lang") or raw.get("language") or "").strip().lower() or None
    reply_to_raw = raw.get("replying_to_status") or raw.get("in_reply_to_status_id_str") or raw.get("replyToId")
    reply_to_id = str(reply_to_raw).strip() if reply_to_raw else None

    url = f"https://x.com/{author_handle}/status/{status_id}" if author_handle else f"https://x.com/i/status/{status_id}"

    direct_media = _extract_media_entries(raw, source="post", status_id=status_id)
    if article_media_urls:
        direct_media.extend(
            _extract_media_entries({"mediaUrls": article_media_urls}, source="post", status_id=status_id)
        )

    quoted_post: dict[str, Any] | None = None
    quote_media: list[dict[str, Any]] = []
    raw_quote = raw.get("quote") or raw.get("quoted_tweet") or raw.get("qrt")
    if isinstance(raw_quote, dict):
        q_id = str(raw_quote.get("id") or raw_quote.get("tweetID") or raw_quote.get("statusId") or "").strip()
        q_author_obj = raw_quote.get("author") if isinstance(raw_quote.get("author"), dict) else {}
        q_handle = _normalize_handle(
            q_author_obj.get("screen_name")
            or raw_quote.get("user_screen_name")
            or raw_quote.get("authorHandle")
            or raw_quote.get("screen_name")
        )
        q_name = str(q_author_obj.get("name") or raw_quote.get("user_name") or raw_quote.get("authorName") or "").strip() or None
        q_raw_text = str(raw_quote.get("text") or raw_quote.get("full_text") or "").strip()
        q_article_text, _, q_article_media = _extract_article_payload(raw_quote)
        q_text = q_article_text if (q_article_text and not q_raw_text) else (
            f"{q_raw_text}\n\n{q_article_text}" if (q_article_text and q_article_text not in q_raw_text) else q_raw_text
        )
        q_url = (
            f"https://x.com/{q_handle}/status/{q_id}"
            if (q_id and q_handle)
            else (f"https://x.com/i/status/{q_id}" if q_id else None)
        )
        if q_id:
            quote_media = _extract_media_entries(raw_quote, source="quote", status_id=q_id)
            if q_article_media:
                quote_media.extend(
                    _extract_media_entries({"mediaUrls": q_article_media}, source="quote", status_id=q_id)
                )
        quoted_post = {
            "statusId": q_id or None,
            "authorName": q_name,
            "authorHandle": q_handle,
            "publishedAt": parse_timestamp(
                raw_quote.get("created_timestamp")
                or raw_quote.get("date_epoch")
                or raw_quote.get("created_at")
                or raw_quote.get("date")
            ),
            "text": q_text,
            "url": q_url,
            "media": quote_media,
            "links": _extract_urls(q_text),
        }

    explicit_links: list[str] = []
    for entry in raw.get("links") or raw.get("urls") or []:
        if isinstance(entry, str):
            norm = normalize_url(entry)
            if norm:
                explicit_links.append(norm)
        elif isinstance(entry, dict):
            norm = normalize_url(str(entry.get("expanded_url") or entry.get("url") or ""))
            if norm:
                explicit_links.append(norm)

    media_url_set = {m["url"] for m in direct_media + quote_media}
    all_links = list(dict.fromkeys(
        link
        for link in (explicit_links + _extract_urls(text) + (quoted_post["links"] if quoted_post else []))
        if link != url and link not in media_url_set
    ))

    def _opt_int(val: Any) -> int | None:
        return int(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None

    result = {
        "statusId": status_id,
        "url": url,
        "authorName": author_name,
        "authorHandle": author_handle,
        "publishedAt": published_at,
        "language": language,
        "text": text,
        "replyToId": reply_to_id,
        "quotedPost": quoted_post,
        "media": direct_media + quote_media,
        "links": all_links,
        "metrics": {
            "replies": _opt_int(raw.get("replies") if raw.get("replies") is not None else raw.get("replyCount")),
            "reposts": _opt_int(raw.get("retweets") if raw.get("retweets") is not None else raw.get("repostCount")),
            "likes": _opt_int(raw.get("likes") if raw.get("likes") is not None else raw.get("likeCount")),
        },
    }
    if article_meta is not None:
        result["article"] = article_meta
    return result


def _extract_access_metadata(bundle: Any) -> tuple[str, bool]:
    """번들의 접근 등급(public / protected_local_only)과 공개 발행 가능 여부를 추출한다."""
    if not isinstance(bundle, dict):
        return "public", True
    providers = [str(p).strip() for p in (bundle.get("providers") or []) if str(p).strip()]
    raw_tier = str(bundle.get("accessTier") or "").strip()
    if (
        raw_tier == "protected_local_only"
        or bundle.get("publishable") is False
        or "twitter_cli_local_session" in providers
        or bundle.get("source") == "local_session_x_fetch"
    ):
        return "protected_local_only", False
    return "public", True


def _extract_raw_posts(bundle: Any) -> tuple[list[dict[str, Any]], list[str], list[str], str, bool]:
    gaps: list[str] = []
    providers: list[str] = []
    access_tier, publishable = _extract_access_metadata(bundle)
    if isinstance(bundle, list):
        raw_posts = bundle
    elif isinstance(bundle, dict):
        gaps = [str(g).strip() for g in (bundle.get("gaps") or []) if str(g).strip()]
        providers = [str(p).strip() for p in (bundle.get("providers") or []) if str(p).strip()]
        if isinstance(bundle.get("posts"), list):
            raw_posts = bundle["posts"]
        elif isinstance(bundle.get("tweets"), list):
            raw_posts = bundle["tweets"]
        elif isinstance(bundle.get("thread"), list):
            raw_posts = bundle["thread"]
        elif isinstance(bundle.get("tweet"), dict):
            raw_posts = [bundle["tweet"]]
        elif bundle.get("id") or bundle.get("tweetID") or bundle.get("statusId"):
            raw_posts = [bundle]
        else:
            raise ValueError("Unrecognized X JSON shape; expected 'posts', 'tweets', 'tweet', or a post object")
    else:
        raise TypeError("X input JSON must be an object or array of posts")
    if not raw_posts:
        raise ValueError("X bundle contains no posts")
    return [item for item in raw_posts if isinstance(item, dict)], providers, gaps, access_tier, publishable


def _order_thread_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """중복을 제거하고 replyToId 링크(또는 시간/입력 순서)로 스레드를 정렬한다."""
    by_id: dict[str, dict[str, Any]] = {}
    order_hint: dict[str, int] = {}
    for idx, post in enumerate(posts):
        sid = post["statusId"]
        if sid not in by_id:
            by_id[sid] = post
            order_hint[sid] = idx

    children: dict[str, list[str]] = {sid: [] for sid in by_id}
    roots: list[str] = []
    for sid, post in by_id.items():
        parent = post.get("replyToId")
        if parent and parent in by_id and parent != sid:
            children[parent].append(sid)
        else:
            roots.append(sid)

    def sort_key(sid: str) -> tuple[str, int]:
        return (by_id[sid].get("publishedAt") or "9999", order_hint[sid])

    roots.sort(key=sort_key)
    for child_list in children.values():
        child_list.sort(key=sort_key)

    ordered: list[dict[str, Any]] = []
    visited: set[str] = set()

    def dfs(sid: str) -> None:
        if sid in visited:
            return
        visited.add(sid)
        ordered.append(by_id[sid])
        for child_id in children[sid]:
            dfs(child_id)

    for root_id in roots:
        dfs(root_id)
    for sid in sorted(by_id, key=sort_key):
        dfs(sid)
    return ordered


def build_thread_evidence(
    bundle: Any,
    *,
    download_media_dir: Path | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    """X JSON 번들을 결정론적 evidence_thread.json 구조로 정규화한다."""
    assert_no_auth_payload(bundle)
    raw_posts, providers, gaps, access_tier, publishable = _extract_raw_posts(bundle)
    normalized = [_normalize_single_post(item) for item in raw_posts]
    ordered = _order_thread_posts(normalized)

    known_post_ids = {p["statusId"] for p in ordered}
    media_manifest: list[dict[str, Any]] = []
    quoted_ids: list[str] = []
    all_links: list[str] = []
    seen_links: set[str] = set()
    seen_media_urls: set[str] = set()

    for idx, post in enumerate(ordered, start=1):
        post["index"] = idx
        parent_id = post.get("replyToId")
        if parent_id and parent_id not in known_post_ids:
            gaps.append(
                f"Post #{idx} (x:{post['statusId']}) replies to x:{parent_id}, which is not in this thread bundle."
            )
        if post["quotedPost"] and post["quotedPost"].get("statusId"):
            qid = post["quotedPost"]["statusId"]
            if qid not in quoted_ids:
                quoted_ids.append(qid)

        for link in post["links"]:
            if link not in seen_links:
                seen_links.add(link)
                all_links.append(link)

        for media_item in post["media"]:
            url = media_item["url"]
            if url in seen_media_urls:
                continue
            seen_media_urls.add(url)
            media_index = len(media_manifest) + 1
            entry = {
                "mediaIndex": media_index,
                "postIndex": idx,
                "statusId": media_item["statusId"],
                "source": media_item["source"],
                "kind": media_item["kind"],
                "url": url,
                "altText": media_item["altText"],
                "localPath": None,
            }
            if download_media_dir is not None and entry["kind"] == "image":
                ext = _infer_media_extension(url)
                dest = download_media_dir / f"media-{media_index:03d}-{entry['statusId']}{ext}"
                try:
                    download_media_file(url, dest, timeout=timeout)
                    entry["localPath"] = dest.name
                except (OSError, RuntimeError, ValueError) as exc:
                    gaps.append(f"Failed to download media #{media_index} ({url}): {exc}")
            media_manifest.append(entry)

    root = ordered[0]
    canonical_payload = json.dumps(ordered, ensure_ascii=False, sort_keys=True)
    fingerprint = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    deduped_gaps = list(dict.fromkeys(gaps))
    known_status_ids = list(dict.fromkeys([p["statusId"] for p in ordered] + quoted_ids))

    return {
        "rootStatusId": root["statusId"],
        "canonicalUrl": root["url"],
        "inputFingerprint": fingerprint,
        "author": {
            "name": root["authorName"],
            "handle": root["authorHandle"],
        },
        "publishedAt": root["publishedAt"],
        "language": root["language"],
        "coverage": {
            "postCount": len(ordered),
            "quotedCount": len(quoted_ids),
            "mediaCount": len(media_manifest),
            "quotedStatusIds": quoted_ids,
            "knownStatusIds": known_status_ids,
            "gaps": deduped_gaps,
        },
        "access": {
            "accessTier": access_tier,
            "publishable": publishable,
        },
        "sources": {
            "providers": providers,
        },
        "links": all_links,
        "mediaManifest": media_manifest,
        "posts": ordered,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="One or more public X JSON files")
    parser.add_argument("--out-dir", type=Path, help="Working directory to write evidence_thread.json (default: stdout)")
    parser.add_argument("--download-media", action="store_true", help="Download public attached and quoted images into <out-dir>/media")
    parser.add_argument("--timeout", type=int, default=20, help="Media download timeout in seconds (default: 20)")
    args = parser.parse_args()

    if args.download_media and not args.out_dir:
        parser.exit(2, "--download-media requires --out-dir\n")

    merged_posts: list[dict[str, Any]] = []
    merged_providers: list[str] = []
    merged_gaps: list[str] = []
    merged_access_tier = "public"
    merged_publishable = True
    try:
        for path in args.inputs:
            if not path.is_file():
                raise FileNotFoundError(f"Input JSON not found: {path}")
            raw = json.loads(path.read_text(encoding="utf-8"))
            assert_no_auth_payload(raw)
            posts, providers, gaps, access_tier, publishable = _extract_raw_posts(raw)
            merged_posts.extend(posts)
            merged_providers.extend(providers)
            merged_gaps.extend(gaps)
            if access_tier == "protected_local_only" or not publishable:
                merged_access_tier = "protected_local_only"
                merged_publishable = False
        combined = {
            "accessTier": merged_access_tier,
            "publishable": merged_publishable,
            "posts": merged_posts,
            "providers": list(dict.fromkeys(merged_providers)),
            "gaps": list(dict.fromkeys(merged_gaps)),
        }
        media_dir = (args.out_dir / "media") if (args.download_media and args.out_dir) else None
        evidence = build_thread_evidence(combined, download_media_dir=media_dir, timeout=args.timeout)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"{exc}\n")

    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out_path = args.out_dir / "evidence_thread.json"
        out_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sys.stdout.write(
            json.dumps(
                {
                    "ok": True,
                    "accessTier": evidence["access"]["accessTier"],
                    "publishable": evidence["access"]["publishable"],
                    "rootStatusId": evidence["rootStatusId"],
                    "postCount": evidence["coverage"]["postCount"],
                    "quotedCount": evidence["coverage"]["quotedCount"],
                    "mediaCount": evidence["coverage"]["mediaCount"],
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
