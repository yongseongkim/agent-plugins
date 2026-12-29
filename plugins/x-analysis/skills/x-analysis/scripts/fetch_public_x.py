#!/usr/bin/env python3
"""공개 X(Twitter) 게시물·자가 스레드를 비인증 공개 엔드포인트(fxtwitter/vxtwitter)로 수집한다."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

USER_AGENT = "x-analysis/1.0 (+https://github.com/yongseongkim/agent-plugins)"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_MEDIA_BYTES = 20 * 1024 * 1024
BLOCKED_HTTP_CODES = {401, 403, 429, 451}
X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
STATUS_PATH_RE = re.compile(r"^/([^/]+)/status(?:es)?/(\d+)(?:/|$)")
SAFE_ID_RE = re.compile(r"^\d+$")


class BlockedXError(RuntimeError):
    """비공개 계정·삭제·로그인 요구·속도 제한으로 공개 수집이 차단됐을 때 발생한다."""

    def __init__(self, reason: str, *, status_id: str, http_status: int | None = None, code: str = "access-blocked"):
        super().__init__(reason)
        self.reason = reason
        self.status_id = status_id
        self.http_status = http_status
        self.code = code

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "status": "blocked",
            "code": self.code,
            "httpStatus": self.http_status,
            "statusId": self.status_id,
            "reason": self.reason,
        }


def parse_x_target(target: str) -> tuple[str, str]:
    """X 게시물 URL 또는 숫자 statusId에서 (handle_or_i, status_id)를 추출한다."""
    raw = (target or "").strip()
    if SAFE_ID_RE.fullmatch(raw):
        return "i", raw
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported X target (expected https://x.com/.../status/<id> or numeric statusId): {target}")
    host = (parts.hostname or "").lower()
    if host not in X_HOSTS:
        raise ValueError(f"Host '{host}' is not an X/Twitter domain: {target}")
    match = STATUS_PATH_RE.match(parts.path)
    if not match:
        raise ValueError(f"Could not extract statusId from X URL: {target}")
    handle = match.group(1).strip().lstrip("@") or "i"
    status_id = match.group(2)
    return handle, status_id


def _http_get_json(url: str, *, status_id: str, timeout: int = 15) -> dict[str, Any]:
    parts = urlsplit(url)
    if parts.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {url}")
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise RuntimeError(f"Public X response exceeded {MAX_RESPONSE_BYTES} bytes limit")
            charset = resp.headers.get_content_charset() or "utf-8"
            return json.loads(raw.decode(charset, errors="replace"))
    except HTTPError as exc:
        if exc.code in BLOCKED_HTTP_CODES:
            raise BlockedXError(
                f"HTTP {exc.code} blocked public access for status {status_id}.",
                status_id=status_id,
                http_status=exc.code,
                code=f"http-{exc.code}",
            ) from exc
        if exc.code == 404:
            raise BlockedXError(
                f"Public status {status_id} was not found (deleted or private account).",
                status_id=status_id,
                http_status=404,
                code="not-found-or-private",
            ) from exc
        raise RuntimeError(f"HTTP {exc.code} fetching {url}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error fetching {url}: {exc.reason}") from exc


def fetch_single_public_post(handle: str, status_id: str, *, timeout: int = 15) -> tuple[dict[str, Any], str]:
    """fxtwitter -> vxtwitter 순으로 공개 게시물 JSON을 조회한다."""
    endpoints = (
        ("fxtwitter", f"https://api.fxtwitter.com/{handle}/status/{status_id}"),
        ("vxtwitter", f"https://api.vxtwitter.com/{handle}/status/{status_id}"),
    )
    blocked_error: BlockedXError | None = None
    last_error: Exception | None = None
    for provider, url in endpoints:
        try:
            payload = _http_get_json(url, status_id=status_id, timeout=timeout)
            if isinstance(payload, dict) and isinstance(payload.get("tweet"), dict):
                return payload["tweet"], provider
            if isinstance(payload, dict) and (payload.get("tweetID") or payload.get("id")):
                return payload, provider
            raise RuntimeError(f"Unexpected JSON shape from {provider}")
        except BlockedXError as exc:
            if blocked_error is None:
                blocked_error = exc
            last_error = exc
            continue
        except (RuntimeError, ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            continue
    if blocked_error is not None:
        raise blocked_error
    raise RuntimeError(f"Failed to fetch public status {status_id}: {last_error}")


def _extract_reply_parent(post: dict[str, Any]) -> tuple[str | None, str | None]:
    parent_id = post.get("replying_to_status") or post.get("in_reply_to_status_id_str") or post.get("in_reply_to_status_id")
    parent_handle = post.get("replying_to") or post.get("in_reply_to_screen_name")
    pid = str(parent_id).strip() if parent_id else None
    phandle = str(parent_handle).strip().lstrip("@") if parent_handle else None
    return pid, phandle


def _extract_author_handle(post: dict[str, Any]) -> str | None:
    author = post.get("author")
    if isinstance(author, dict):
        raw = author.get("screen_name") or author.get("handle")
        if raw:
            return str(raw).strip().lstrip("@").lower()
    for key in ("user_screen_name", "screen_name", "authorHandle", "username"):
        if post.get(key):
            return str(post[key]).strip().lstrip("@").lower()
    return None


def fetch_public_thread(
    target: str,
    *,
    max_depth: int = 25,
    same_author_only: bool = True,
    timeout: int = 15,
) -> dict[str, Any]:
    """시작 게시물에서 부모 답글 체인을 역추적해 공개 스레드 번들 JSON을 구성한다."""
    if max_depth < 1:
        raise ValueError("--max-depth must be >= 1")
    handle, status_id = parse_x_target(target)

    collected: list[dict[str, Any]] = []
    seen: set[str] = set()
    providers: list[str] = []
    gaps: list[str] = []

    current_handle = handle
    current_id = status_id
    target_author: str | None = None

    for _ in range(max_depth):
        if current_id in seen:
            break
        seen.add(current_id)
        try:
            post, provider = fetch_single_public_post(current_handle, current_id, timeout=timeout)
        except (BlockedXError, RuntimeError) as exc:
            if not collected:
                raise
            gaps.append(f"Stopped parent chain before x:{current_id}: {exc}")
            break

        if provider not in providers:
            providers.append(provider)
        if target_author is None:
            target_author = _extract_author_handle(post)
        collected.append(post)

        parent_id, parent_handle = _extract_reply_parent(post)
        if not parent_id:
            break
        if same_author_only and target_author and parent_handle and parent_handle.lower() != target_author:
            gaps.append(
                f"Stopped parent walk at x:{current_id}; parent x:{parent_id} belongs to @{parent_handle} (use --include-other-authors to follow)."
            )
            break
        current_id = parent_id
        current_handle = parent_handle or "i"
    else:
        gaps.append(f"Reached --max-depth {max_depth}; earlier parent posts may exist.")

    # 역추적 순서(최신 -> 루트)를 스레드 읽기 순서(루트 -> 최신)로 뒤집는다.
    collected.reverse()
    return {
        "source": "public_x_fetch",
        "providers": providers,
        "requestedTarget": target,
        "posts": collected,
        "gaps": gaps,
    }


def download_media_file(url: str, dest: Path, *, timeout: int = 20) -> Path:
    parts = urlsplit(url)
    if parts.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported media URL scheme: {url}")
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_MEDIA_BYTES + 1)
        if len(data) > MAX_MEDIA_BYTES:
            raise RuntimeError(f"Media file exceeded {MAX_MEDIA_BYTES} bytes limit: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", help="Public X/Twitter status URL or numeric statusId")
    parser.add_argument("--out", type=Path, help="Output path for raw_thread.json (default: stdout)")
    parser.add_argument("--max-depth", type=int, default=25, help="Maximum parent replies to walk (default: 25)")
    parser.add_argument(
        "--include-other-authors",
        action="store_true",
        help="Also walk parent posts written by other accounts",
    )
    parser.add_argument("--timeout", type=int, default=15, help="HTTP timeout in seconds (default: 15)")
    args = parser.parse_args()

    try:
        bundle = fetch_public_thread(
            args.target,
            max_depth=args.max_depth,
            same_author_only=not args.include_other_authors,
            timeout=args.timeout,
        )
    except BlockedXError as exc:
        sys.stdout.write(json.dumps(exc.to_dict(), ensure_ascii=False, indent=2) + "\n")
        sys.exit(1)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")

    rendered = json.dumps(bundle, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        sys.stdout.write(
            json.dumps(
                {
                    "ok": True,
                    "postCount": len(bundle["posts"]),
                    "providers": bundle["providers"],
                    "gaps": bundle["gaps"],
                    "outFile": str(args.out),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
    else:
        sys.stdout.write(rendered)


if __name__ == "__main__":
    main()
