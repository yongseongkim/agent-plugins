#!/usr/bin/env python3
"""공개 X(Twitter) 게시물·자가 스레드를 비인증 공개 엔드포인트(fxtwitter/vxtwitter)로 수집한다.

기본은 공개 전용이며, --allow-local-session을 명시한 경우에 한해 HTTP 401(팔로우 중인 잠금 계정) 응답 시
로컬 twitter-cli 세션으로 폴백해 accessTier='protected_local_only'(publishable=false)로 정규화한다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

USER_AGENT = "x-analysis/1.1 (+https://github.com/yongseongkim/agent-plugins)"
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_MEDIA_BYTES = 20 * 1024 * 1024
BLOCKED_HTTP_CODES = {401, 403, 429, 451}
X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
STATUS_PATH_RE = re.compile(r"^/([^/]+)/status(?:es)?/(\d+)(?:/|$)")
SAFE_ID_RE = re.compile(r"^\d+$")
ALLOWED_SESSION_ENV_KEYS = ("TWITTER_AUTH_TOKEN", "TWITTER_CT0", "TWITTER_COOKIE_STRING")
LOCAL_SESSION_PROVIDER = "twitter_cli_local_session"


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


def _load_local_session_env(cookie_env_path: Path | None) -> tuple[dict[str, str], list[str]]:
    """로컬 세션 환경변수를 자식 프로세스용으로만 적재하고, 마스킹할 시크릿 값 목록을 함께 반환한다."""
    env = os.environ.copy()
    secrets: list[str] = []
    if cookie_env_path is not None:
        if not cookie_env_path.is_file():
            raise ValueError(f"Cookie env file not found: {cookie_env_path}")
        for line in cookie_env_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, val = stripped.split("=", 1)
            key = key.strip().removeprefix("export ").strip()
            val = val.strip().strip('"').strip("'")
            if key in ALLOWED_SESSION_ENV_KEYS and val:
                env[key] = val
    for key in ALLOWED_SESSION_ENV_KEYS:
        val = env.get(key)
        if val:
            secrets.append(val)
    return env, secrets


def _redact_secrets(text: str, secrets: list[str]) -> str:
    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


def _resolve_twitter_cli_cmd(status_id: str) -> list[str]:
    if shutil.which("twitter"):
        return ["twitter", "tweet", status_id, "--json"]
    if shutil.which("uvx"):
        return ["uvx", "--from", "twitter-cli", "twitter", "tweet", status_id, "--json"]
    raise RuntimeError("Local session fallback requires 'twitter' (twitter-cli) or 'uvx' on PATH.")


def _normalize_twitter_cli_tweet(item: dict[str, Any]) -> dict[str, Any]:
    """twitter-cli JSON 항목을 쿠키·인증 키가 없는 표준 게시물 스키마로 정규화한다."""
    status_id = str(item.get("id") or "").strip()
    author_raw = item.get("author") if isinstance(item.get("author"), dict) else {}
    handle = str(
        author_raw.get("screenName")
        or author_raw.get("screen_name")
        or item.get("screenName")
        or ""
    ).strip().lstrip("@")
    name = str(author_raw.get("name") or "").strip() or None

    photos: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    for media_item in item.get("media") or []:
        if not isinstance(media_item, dict):
            continue
        media_url = media_item.get("url") or media_item.get("mediaUrl") or media_item.get("thumbnailUrl")
        if not media_url:
            continue
        mtype = str(media_item.get("type") or "photo").lower()
        entry: dict[str, Any] = {"url": str(media_url), "type": mtype}
        if media_item.get("altText") or media_item.get("alt"):
            entry["altText"] = str(media_item.get("altText") or media_item.get("alt")).strip()
        if mtype in {"video", "animated_gif"}:
            videos.append(entry)
        else:
            photos.append(entry)

    quoted_raw = item.get("quotedTweet") or item.get("quoted_tweet") or item.get("quote")
    quoted = _normalize_twitter_cli_tweet(quoted_raw) if isinstance(quoted_raw, dict) and quoted_raw.get("id") else None

    metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    reply_to_id = (
        item.get("inReplyToStatusId")
        or item.get("in_reply_to_status_id_str")
        or item.get("replying_to_status")
    )
    reply_to_user = item.get("inReplyToScreenName") or item.get("in_reply_to_screen_name") or item.get("replying_to")

    post: dict[str, Any] = {
        "id": status_id,
        "text": str(item.get("text") or item.get("fullText") or "").strip(),
        "created_at": item.get("createdAt") or item.get("created_at"),
        "lang": item.get("lang"),
        "author": {"name": name, "screen_name": handle or None},
        "replying_to_status": str(reply_to_id).strip() if reply_to_id else None,
        "replying_to": str(reply_to_user).strip().lstrip("@") if reply_to_user else None,
        "media": {"photos": photos, "videos": videos},
        "replies": metrics.get("replies") if metrics.get("replies") is not None else item.get("replyCount"),
        "retweets": metrics.get("retweets") if metrics.get("retweets") is not None else item.get("repostCount"),
        "likes": metrics.get("likes") if metrics.get("likes") is not None else item.get("likeCount"),
    }
    if quoted is not None:
        post["quote"] = quoted
    if isinstance(item.get("article"), dict):
        post["article"] = item["article"]
    return post


def _filter_local_session_posts(
    posts: list[dict[str, Any]],
    *,
    target_id: str,
    same_author_only: bool,
) -> list[dict[str, Any]]:
    by_id = {p["id"]: p for p in posts if p.get("id")}
    target_post = by_id.get(target_id)
    if target_post is None:
        return posts
    if not same_author_only:
        return list(by_id.values())

    target_author = _extract_author_handle(target_post)
    if not target_author:
        return [target_post]

    # 대상 게시물 작성자의 부모·후속 자가 스레드만 남기고 타인 답글은 제외한다.
    selected: list[dict[str, Any]] = []
    for post in by_id.values():
        if post["id"] == target_id or _extract_author_handle(post) == target_author:
            selected.append(post)
    return selected


def fetch_via_local_session(
    status_id: str,
    *,
    same_author_only: bool = True,
    timeout: int = 30,
    cookie_env_path: Path | None = None,
) -> list[dict[str, Any]]:
    """명시적 --allow-local-session 요청 시 로컬 twitter-cli로 팔로우 중인 잠금 게시물을 읽는다."""
    env, secrets = _load_local_session_env(cookie_env_path)
    cmd = _resolve_twitter_cli_cmd(status_id)
    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise BlockedXError(
            f"Local session fallback timed out after {timeout}s for status {status_id}.",
            status_id=status_id,
            http_status=401,
            code="local-session-timeout",
        ) from exc
    except OSError as exc:
        err_msg = _redact_secrets(str(exc), secrets)[:240]
        raise BlockedXError(
            f"Local session fallback could not launch twitter-cli for status {status_id}: {err_msg}",
            status_id=status_id,
            http_status=401,
            code="local-session-os-error",
        ) from exc
    if proc.returncode != 0:
        err_msg = _redact_secrets((proc.stderr or proc.stdout or "").strip(), secrets)[:300]
        raise BlockedXError(
            f"Local session fallback failed for status {status_id}: {err_msg or f'exit {proc.returncode}'}",
            status_id=status_id,
            http_status=401,
            code="local-session-failed",
        )
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise BlockedXError(
            f"Local session fallback returned invalid JSON for status {status_id}.",
            status_id=status_id,
            http_status=401,
            code="local-session-invalid-json",
        ) from exc

    if isinstance(payload, dict) and payload.get("ok") is False:
        err_msg = _redact_secrets(str(payload.get("error") or payload.get("message") or "unauthorized"), secrets)[:240]
        raise BlockedXError(
            f"Local session could not access status {status_id}: {err_msg}",
            status_id=status_id,
            http_status=401,
            code="local-session-blocked",
        )

    raw_data = payload.get("data") if isinstance(payload, dict) else payload
    raw_items = raw_data if isinstance(raw_data, list) else ([raw_data] if isinstance(raw_data, dict) else [])
    normalized = [_normalize_twitter_cli_tweet(item) for item in raw_items if isinstance(item, dict) and item.get("id")]
    if not normalized:
        raise BlockedXError(
            f"Local session returned no posts for status {status_id}.",
            status_id=status_id,
            http_status=401,
            code="local-session-empty",
        )
    return _filter_local_session_posts(normalized, target_id=status_id, same_author_only=same_author_only)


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
    allow_local_session: bool = False,
    cookie_env_path: Path | None = None,
) -> dict[str, Any]:
    """시작 게시물에서 부모 답글 체인을 역추적해 스레드 번들 JSON을 구성한다."""
    if max_depth < 1:
        raise ValueError("--max-depth must be >= 1")
    if cookie_env_path is not None and not allow_local_session:
        raise ValueError("--cookie-env requires --allow-local-session")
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
        except BlockedXError as exc:
            if not collected and allow_local_session and exc.http_status == 401:
                local_posts = fetch_via_local_session(
                    status_id,
                    same_author_only=same_author_only,
                    timeout=max(timeout, 30),
                    cookie_env_path=cookie_env_path,
                )
                return {
                    "source": "local_session_x_fetch",
                    "accessTier": "protected_local_only",
                    "publishable": False,
                    "providers": [LOCAL_SESSION_PROVIDER],
                    "requestedTarget": target,
                    "posts": local_posts,
                    "gaps": [
                        "Collected via explicit --allow-local-session fallback after HTTP 401; "
                        "protected_local_only (do not publish raw content publicly)."
                    ],
                }
            if not collected:
                raise
            gaps.append(f"Stopped parent chain before x:{current_id}: {exc}")
            break
        except RuntimeError as exc:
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
        "accessTier": "public",
        "publishable": True,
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
    parser.add_argument(
        "--allow-local-session",
        action="store_true",
        help="On HTTP 401 only, fall back to local twitter-cli session and tag output as protected_local_only",
    )
    parser.add_argument(
        "--cookie-env",
        type=Path,
        help="Optional local .env file holding TWITTER_AUTH_TOKEN/TWITTER_CT0 for --allow-local-session",
    )
    parser.add_argument("--timeout", type=int, default=15, help="HTTP timeout in seconds (default: 15)")
    args = parser.parse_args()

    try:
        bundle = fetch_public_thread(
            args.target,
            max_depth=args.max_depth,
            same_author_only=not args.include_other_authors,
            timeout=args.timeout,
            allow_local_session=args.allow_local_session,
            cookie_env_path=args.cookie_env,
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
                    "accessTier": bundle["accessTier"],
                    "publishable": bundle["publishable"],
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
