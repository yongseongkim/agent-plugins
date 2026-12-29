#!/usr/bin/env python3
"""공개 X 스레드·번들 JSON(fxtwitter 또는 호출자 번들)을 x:<statusId> 규격의 source_item.json + content.md로 변환한다."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    SCHEMA_VERSION,
    build_objective_summary,
    dedupe_preserve_order,
    extract_urls,
    normalize_markdown,
    normalize_url,
    parse_any_date,
    sha256_text,
    utc_now_iso,
    write_intake_bundle,
)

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


def _assert_no_auth_payload(payload: Any) -> None:
    """공개 번들 전용 어댑터이므로 쿠키·인증 토큰 필드가 포함된 입력은 거부한다."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            if str(key).lower() in FORBIDDEN_AUTH_KEYS and value:
                raise ValueError(
                    f"Refusing X bundle containing credential/cookie field '{key}'; only public bundles are supported."
                )
            _assert_no_auth_payload(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_no_auth_payload(item)


def _normalize_handle(raw: Any) -> str | None:
    text = str(raw or "").strip().lstrip("@")
    return text or None


def _extract_post_media(post: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    media = post.get("media")
    if isinstance(media, dict):
        for key in ("photos", "all", "videos"):
            entries = media.get(key)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, dict):
                        candidate = entry.get("url") or entry.get("thumbnail_url")
                        if isinstance(candidate, str):
                            norm = normalize_url(candidate)
                            if norm:
                                urls.append(norm)
    elif isinstance(media, list):
        for entry in media:
            if isinstance(entry, str):
                norm = normalize_url(entry)
                if norm:
                    urls.append(norm)
            elif isinstance(entry, dict):
                candidate = entry.get("url") or entry.get("media_url_https") or entry.get("thumbnail_url")
                if isinstance(candidate, str):
                    norm = normalize_url(candidate)
                    if norm:
                        urls.append(norm)
    for extra in post.get("mediaUrls") or []:
        if isinstance(extra, str):
            norm = normalize_url(extra)
            if norm:
                urls.append(norm)
    return dedupe_preserve_order(urls)


def _normalize_post(raw: dict[str, Any]) -> dict[str, Any]:
    post_id = str(raw.get("id") or raw.get("statusId") or raw.get("rest_id") or "").strip()
    if not post_id:
        raise ValueError("X post object is missing 'id' or 'statusId'")

    author_obj = raw.get("author") if isinstance(raw.get("author"), dict) else {}
    author_name = (
        str(author_obj.get("name") or raw.get("authorName") or (raw.get("author") if isinstance(raw.get("author"), str) else "") or "").strip()
        or None
    )
    author_handle = _normalize_handle(
        author_obj.get("screen_name")
        or author_obj.get("handle")
        or raw.get("authorHandle")
        or raw.get("screen_name")
        or raw.get("username")
    )
    text = str(raw.get("text") or raw.get("full_text") or "").strip()
    created_at = parse_any_date(
        raw.get("created_timestamp")
        or raw.get("createdAt")
        or raw.get("created_at")
        or raw.get("publishedAt")
    )
    language = str(raw.get("lang") or raw.get("language") or "").strip().lower() or None

    reply_raw = raw.get("replies") if raw.get("replies") is not None else raw.get("replyCount")
    reply_count = int(reply_raw) if isinstance(reply_raw, (int, float)) else None

    quoted_ids: list[str] = []
    quote_obj = raw.get("quote") or raw.get("quoted_tweet")
    if isinstance(quote_obj, dict):
        qid = str(quote_obj.get("id") or quote_obj.get("statusId") or "").strip()
        if qid:
            quoted_ids.append(qid)
    if raw.get("quotedId"):
        quoted_ids.append(str(raw["quotedId"]).strip())
    for qid in raw.get("quotedIds") or []:
        if str(qid).strip():
            quoted_ids.append(str(qid).strip())

    media_urls = _extract_post_media(raw)
    if isinstance(quote_obj, dict):
        # 인용 트윗에 붙은 차트·도표 이미지도 누락 없이 수집해 시각 판독 대상으로 넘긴다.
        media_urls = dedupe_preserve_order(media_urls + _extract_post_media(quote_obj))

    explicit_links: list[str] = []
    for entry in raw.get("links") or raw.get("urls") or []:
        if isinstance(entry, str):
            norm = normalize_url(entry)
            if norm:
                explicit_links.append(norm)
        elif isinstance(entry, dict):
            candidate = entry.get("expanded_url") or entry.get("url")
            if isinstance(candidate, str):
                norm = normalize_url(candidate)
                if norm:
                    explicit_links.append(norm)

    post_url = raw.get("url")
    if not post_url:
        if author_handle:
            post_url = f"https://x.com/{author_handle}/status/{post_id}"
        else:
            post_url = f"https://x.com/i/status/{post_id}"

    return {
        "id": post_id,
        "authorName": author_name,
        "authorHandle": author_handle,
        "text": text,
        "publishedAt": created_at,
        "language": language,
        "replyCount": reply_count,
        "quotedIds": dedupe_preserve_order(quoted_ids),
        "quote": quote_obj if isinstance(quote_obj, dict) else None,
        "mediaUrls": media_urls,
        "links": dedupe_preserve_order(explicit_links + extract_urls(text)),
        "url": normalize_url(str(post_url)),
    }


def _extract_posts_from_bundle(bundle: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    meta: dict[str, Any] = {}
    if isinstance(bundle, list):
        raw_posts = bundle
    elif isinstance(bundle, dict):
        meta = bundle
        if isinstance(bundle.get("tweets"), list):
            raw_posts = bundle["tweets"]
        elif isinstance(bundle.get("posts"), list):
            raw_posts = bundle["posts"]
        elif isinstance(bundle.get("thread"), list):
            raw_posts = bundle["thread"]
        elif isinstance(bundle.get("tweet"), dict):
            raw_posts = [bundle["tweet"]]
        elif bundle.get("id") or bundle.get("statusId"):
            raw_posts = [bundle]
        else:
            raise ValueError("Unrecognized X bundle JSON shape; expected 'tweet', 'tweets', 'posts', or a post object")
    else:
        raise TypeError("X bundle JSON must be an object or array of posts")

    if not raw_posts:
        raise ValueError("X bundle contains no posts")
    return [_normalize_post(item) for item in raw_posts if isinstance(item, dict)], meta


def wrap_x_bundle(
    bundle: Any,
    *,
    title_override: str | None = None,
    fetched_at: str | None = None,
) -> tuple[dict[str, Any], str]:
    """공개 X 스레드·게시물 번들 JSON을 표준 source_item.json 사전과 content.md로 변환한다."""
    _assert_no_auth_payload(bundle)
    posts, bundle_meta = _extract_posts_from_bundle(bundle)
    root = posts[0]

    status_id = root["id"]
    author_handle = root["authorHandle"]
    author = root["authorName"] or (f"@{author_handle}" if author_handle else None)
    canonical_url = (
        f"https://x.com/{author_handle}/status/{status_id}"
        if author_handle
        else f"https://x.com/i/status/{status_id}"
    )

    first_line = next((line.strip() for line in root["text"].splitlines() if line.strip()), "")
    if len(first_line) > 100:
        first_line = first_line[:97].rstrip() + "..."
    title = (
        (title_override or "").strip()
        or str(bundle_meta.get("title") or "").strip()
        or first_line
        or f"X post {status_id}"
    )

    all_quoted_ids: list[str] = []
    all_media_urls: list[str] = []
    all_links: list[str] = []
    sections: list[dict[str, Any]] = []
    md_lines = [f"# {title}", ""]
    if author or author_handle:
        handle_label = f" (@{author_handle})" if author_handle else ""
        md_lines.append(f"- Author: {root['authorName'] or ''}{handle_label}".strip())
    md_lines.append(f"- URL: {canonical_url}")
    if root["publishedAt"]:
        md_lines.append(f"- Published: {root['publishedAt']}")
    md_lines.append("")

    for idx, post in enumerate(posts, start=1):
        location = f"post #{idx} (x:{post['id']})"
        all_quoted_ids.extend(post["quotedIds"])
        all_media_urls.extend(post["mediaUrls"])
        all_links.extend(post["links"])

        md_lines.append(f"## Post {idx} (`x:{post['id']}`)")
        md_lines.append("")
        if post["text"]:
            md_lines.append(post["text"])
            md_lines.append("")
        if post["quote"]:
            q_author = post["quote"].get("author")
            q_handle = _normalize_handle(
                q_author.get("screen_name") if isinstance(q_author, dict) else post["quote"].get("authorHandle")
            )
            q_text = str(post["quote"].get("text") or "").strip()
            if q_text:
                prefix = f"@{q_handle}: " if q_handle else ""
                md_lines.append(f"> Quoted ({post['quote'].get('id', 'unknown')}): {prefix}{q_text}")
                md_lines.append("")
        for media_url in post["mediaUrls"]:
            md_lines.append(f"![Attachment from post #{idx}]({media_url})")
            md_lines.append("")

        sections.append({
            "location": location,
            "heading": f"Post {idx}",
            "summary": build_objective_summary([post["text"]], fallback=f"Post {idx} ({post['id']})", max_sentences=2),
            "evidence": [f"x:{post['id']}"],
        })

    all_quoted_ids = dedupe_preserve_order(all_quoted_ids)
    all_media_urls = dedupe_preserve_order(all_media_urls)
    all_links = dedupe_preserve_order(
        link for link in all_links if link != canonical_url and link not in set(all_media_urls)
    )

    visual_evidence: list[dict[str, Any]] = []
    inspected_refs: set[str] = set()
    for obs in bundle_meta.get("visualObservations") or []:
        if not isinstance(obs, dict):
            continue
        source_ref = obs.get("sourceRef")
        if isinstance(source_ref, str) and source_ref:
            inspected_refs.add(source_ref)
        visual_evidence.append({
            "location": obs.get("location"),
            "kind": str(obs.get("kind") or "image").strip(),
            "question": str(obs.get("question") or "").strip(),
            "observation": str(obs.get("observation") or "").strip(),
            "unresolved": [str(u).strip() for u in (obs.get("unresolved") or []) if str(u).strip()],
            "sourceRef": source_ref,
        })

    unverified: list[str] = []
    for media_url in all_media_urls:
        if media_url not in inspected_refs:
            unverified.append(f"Attached X media not yet visually inspected: {media_url}")

    content_md = normalize_markdown("\n".join(md_lines))
    summary = build_objective_summary(
        [post["text"] for post in posts[:3]],
        fallback=title,
        max_sentences=4,
    )

    source_item: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "sourceKey": f"x:{status_id}",
        "sourceType": "x_thread",
        "canonicalUrl": canonical_url,
        "title": title,
        "author": author,
        "channelOrPublisher": f"@{author_handle}" if author_handle else "X",
        "publishedAt": root["publishedAt"],
        "fetchedAt": fetched_at or utc_now_iso(),
        "language": root["language"],
        "contentFile": "content.md",
        "payloadSha256": sha256_text(content_md),
        "summary": summary,
        "sections": sections,
        "visualEvidence": visual_evidence,
        "claims": [],
        "links": all_links,
        "unverified": unverified,
        "sourceMeta": {
            "x": {
                "statusId": status_id,
                "authorHandle": author_handle,
                "quotedIds": all_quoted_ids,
                "replyCount": root["replyCount"],
                "postCount": len(posts),
                "mediaUrls": all_media_urls,
            }
        },
    }
    return source_item, content_md


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_json", type=Path, help="Path to public X bundle JSON (fxtwitter or caller bundle)")
    parser.add_argument("--title", help="Optional explicit title override")
    parser.add_argument("--out-dir", type=Path, help="Directory to write source_item.json and content.md")
    args = parser.parse_args()

    if not args.bundle_json.is_file():
        parser.exit(2, f"X bundle file not found: {args.bundle_json}\n")

    try:
        raw_bundle = json.loads(args.bundle_json.read_text(encoding="utf-8"))
        source_item, content_md = wrap_x_bundle(raw_bundle, title_override=args.title)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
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
                    "postCount": source_item["sourceMeta"]["x"]["postCount"],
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
