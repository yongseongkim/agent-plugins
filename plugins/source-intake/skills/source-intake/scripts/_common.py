"""source-intake 스크립트가 공유하는 정규화·날짜·해시·번들 저장 유틸리티."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

SCHEMA_VERSION = "1.0"

SOURCE_TYPE_PREFIXES = {
    "youtube": "yt:",
    "web_article": "web:",
    "pdf_report": "pdf:",
    "x_thread": "x:",
    "book_note": "note:",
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
    "si",
    "feature",
    "spm",
}

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}

URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATETIME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$"
)
COMPACT_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
PDF_DATE_RE = re.compile(
    r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(Z|[+-]\d{2}'?\d{2}'?)?"
)


def utc_now_iso() -> str:
    """현재 UTC 시각을 초 단위 ISO-8601(Z) 문자열로 반환한다."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_hex(text.encode("utf-8"))


def sha256_16(text: str) -> str:
    return sha256_text(text)[:16]


def normalize_markdown(text: str) -> str:
    """줄바꿈을 LF로 통일하고 각 줄 끝 공백을 제거해 결정론적 Markdown 문자열을 만든다."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    body = "\n".join(lines).strip()
    return f"{body}\n" if body else ""


def dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def extract_youtube_video_id(url: str) -> str | None:
    """YouTube URL에서 videoId를 추출한다."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host not in YOUTUBE_HOSTS and not host.endswith(".youtube.com"):
        return None
    path_segments = [seg for seg in parts.path.split("/") if seg]
    if host == "youtu.be":
        return path_segments[0] if path_segments else None
    if parts.path == "/watch":
        for key, value in parse_qsl(parts.query, keep_blank_values=False):
            if key == "v" and value:
                return value
        return None
    if len(path_segments) >= 2 and path_segments[0] in {"shorts", "live", "embed", "v"}:
        return path_segments[1]
    return None


def normalize_url(url: str, base_url: str | None = None) -> str | None:
    """HTTP/HTTPS URL을 정규화하고 추적 파라미터와 프래그먼트를 제거한다."""
    raw = (url or "").strip()
    if not raw:
        return None
    if base_url:
        raw = urljoin(base_url, raw)
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or not parts.hostname:
        return None

    video_id = extract_youtube_video_id(raw)
    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"

    # 시크릿 누출을 막기 위해 URL의 userinfo(username/password)는 버리고 host와 port만 남긴다.
    host = parts.hostname.lower()
    port = parts.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443) or port is None:
        netloc = host
    else:
        netloc = f"{host}:{port}"

    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_PARAMS
    ]
    query = urlencode(filtered_query, doseq=True)
    return urlunsplit((scheme, netloc, path, query, ""))


def extract_urls(text: str, exclude: Iterable[str] = ()) -> list[str]:
    """자유 텍스트에서 HTTP/HTTPS URL을 추출해 정규화·중복 제거한다."""
    excluded = {u for u in exclude if u}
    found: list[str] = []
    for match in URL_IN_TEXT_RE.finditer(text or ""):
        candidate = match.group(0).rstrip(".,;:!?)")
        normalized = normalize_url(candidate)
        if normalized and normalized not in excluded:
            found.append(normalized)
    return dedupe_preserve_order(found)


def _parse_iso_datetime_parts(raw: str) -> tuple[datetime, bool] | None:
    """ISO-8601 타임스탬프를 Python 3.9 호환 형식으로 정규화해 (datetime, has_tz)를 반환한다."""
    match = ISO_DATETIME_RE.fullmatch(raw)
    if not match:
        return None
    date_part, time_part, frac_part, tz_part = match.groups()
    # Python 3.9~3.10 fromisoformat()은 소수부가 3·6자리일 때만 허용하므로 6자리로 맞춘다.
    frac_str = f".{frac_part[:6].ljust(6, '0')}" if frac_part else ""
    tz_str = ""
    has_tz = bool(tz_part)
    if tz_part == "Z":
        tz_str = "+00:00"
    elif tz_part:
        tz_str = f"{tz_part[:3]}:{tz_part[3:]}" if len(tz_part) == 5 else tz_part
    try:
        dt = datetime.fromisoformat(f"{date_part}T{time_part}{frac_str}{tz_str}")
    except ValueError:
        return None
    return dt, has_tz


def parse_iso_datetime(value: str) -> datetime | None:
    """ISO-8601 날짜(YYYY-MM-DD) 또는 타임스탬프를 UTC datetime으로 파싱한다."""
    raw = (value or "").strip()
    if not raw:
        return None
    if ISO_DATE_RE.fullmatch(raw):
        try:
            dt = datetime.strptime(raw, "%Y-%m-%d")
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    parsed = _parse_iso_datetime_parts(raw)
    if parsed is None:
        return None
    dt, has_tz = parsed
    if not has_tz:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def is_valid_iso_date_or_datetime(value: str) -> bool:
    return parse_iso_datetime(value) is not None


def is_valid_utc_iso_datetime(value: str) -> bool:
    raw = (value or "").strip()
    parsed = _parse_iso_datetime_parts(raw)
    if parsed is None:
        return False
    _, has_tz = parsed
    if not has_tz:
        return False
    return raw.endswith(("Z", "+00:00", "-00:00"))


def parse_any_date(value: Any) -> str | None:
    """ISO-8601, RFC 2822, Twitter 날짜, YYYYMMDD, PDF 날짜를 ISO-8601 문자열로 정규화한다."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        dt = datetime.fromtimestamp(float(value), tz=timezone.utc).replace(microsecond=0)
        return dt.isoformat().replace("+00:00", "Z")
    raw = str(value).strip()
    if not raw:
        return None
    if ISO_DATE_RE.fullmatch(raw):
        return raw if parse_iso_datetime(raw) else None
    iso_parts = _parse_iso_datetime_parts(raw)
    if iso_parts is not None:
        dt, has_tz = iso_parts
        if has_tz:
            return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        return dt.replace(microsecond=0).isoformat()
    compact = COMPACT_DATE_RE.fullmatch(raw)
    if compact:
        candidate = f"{compact.group(1)}-{compact.group(2)}-{compact.group(3)}"
        return candidate if parse_iso_datetime(candidate) else None
    pdf_match = PDF_DATE_RE.match(raw)
    if pdf_match:
        year = pdf_match.group(1)
        month = pdf_match.group(2) or "01"
        day = pdf_match.group(3) or "01"
        hour = pdf_match.group(4)
        minute = pdf_match.group(5) or "00"
        second = pdf_match.group(6) or "00"
        tz_raw = pdf_match.group(7)
        if hour is None:
            candidate = f"{year}-{month}-{day}"
            return candidate if parse_iso_datetime(candidate) else None
        tz_str = "Z"
        if tz_raw and tz_raw != "Z":
            cleaned = tz_raw.replace("'", "")
            if len(cleaned) == 5:
                tz_str = f"{cleaned[:3]}:{cleaned[3:]}"
        candidate = f"{year}-{month}-{day}T{hour}:{minute}:{second}{tz_str}"
        parsed = parse_iso_datetime(candidate)
        if parsed is not None:
            return parsed.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    try:
        parsed_rfc = parsedate_to_datetime(raw)
        if parsed_rfc.tzinfo is None:
            parsed_rfc = parsed_rfc.replace(tzinfo=timezone.utc)
        return parsed_rfc.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError):
        return None


def format_clock(seconds: float | None) -> str | None:
    """초 단위 재생 시각을 [MM:SS] 또는 [H:MM:SS] 형식으로 변환한다."""
    if seconds is None:
        return None
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    total = math.floor(value)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"[{hours}:{minutes:02d}:{secs:02d}]"
    return f"[{minutes:02d}:{secs:02d}]"


def format_clock_range(start_seconds: float | None, end_seconds: float | None) -> str:
    start_str = format_clock(start_seconds)
    end_str = format_clock(end_seconds)
    if start_str and end_str and start_str != end_str:
        return f"[{start_str[1:-1]}-{end_str[1:-1]}]"
    if start_str:
        return start_str
    if end_str:
        return end_str
    return "[00:00]"


def build_objective_summary(candidates: Iterable[str], fallback: str, max_sentences: int = 4) -> str:
    """후보 문장 목록에서 중복 없이 3~5문장 분량의 객관적 요약 초안을 조합한다."""
    sentences: list[str] = []
    seen: set[str] = set()
    for block in candidates:
        cleaned = re.sub(r"\s+", " ", (block or "").strip())
        if not cleaned:
            continue
        # 문장 경계(. ! ? 또는 한국어 종결 뒤 공백)로 나눈다.
        parts = re.split(r"(?<=[.!?])\s+", cleaned)
        for part in parts:
            sentence = part.strip()
            if len(sentence) < 10:
                continue
            key = sentence.lower()
            if key in seen:
                continue
            seen.add(key)
            sentences.append(sentence)
            if len(sentences) >= max_sentences:
                return " ".join(sentences)
    if sentences:
        return " ".join(sentences)
    return re.sub(r"\s+", " ", fallback.strip()) or "No textual summary extracted."


def write_intake_bundle(
    out_dir: Path,
    source_item: dict[str, Any],
    content_md: str,
) -> tuple[Path, Path]:
    """content.md와 payloadSha256이 동기화된 source_item.json을 저장한다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    content_filename = source_item.get("contentFile") or "content.md"
    normalized_md = normalize_markdown(content_md)
    content_path = out_dir / content_filename
    content_path.write_text(normalized_md, encoding="utf-8")

    item_copy = dict(source_item)
    item_copy["schemaVersion"] = SCHEMA_VERSION
    item_copy["contentFile"] = content_filename
    item_copy["payloadSha256"] = sha256_text(normalized_md)

    item_path = out_dir / "source_item.json"
    item_path.write_text(
        json.dumps(item_copy, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return item_path, content_path
