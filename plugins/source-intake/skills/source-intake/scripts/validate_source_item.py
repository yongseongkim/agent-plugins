#!/usr/bin/env python3
"""source_item.json과 동반 content.md의 스키마, 접두사, ISO-8601 날짜, 해시, 시크릿 혼입을 검증한다."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _common import (
    SCHEMA_VERSION,
    SOURCE_TYPE_PREFIXES,
    is_valid_iso_date_or_datetime,
    is_valid_utc_iso_datetime,
    sha256_hex,
)

REQUIRED_FIELDS = (
    "schemaVersion",
    "sourceKey",
    "sourceType",
    "canonicalUrl",
    "title",
    "author",
    "channelOrPublisher",
    "publishedAt",
    "fetchedAt",
    "language",
    "contentFile",
    "payloadSha256",
    "summary",
    "sections",
    "visualEvidence",
    "claims",
    "links",
    "unverified",
    "sourceMeta",
)

SOURCE_KEY_PATTERNS = {
    "youtube": re.compile(r"^yt:[A-Za-z0-9._-]+$"),
    "web_article": re.compile(r"^web:[0-9a-f]{16}$"),
    "pdf_report": re.compile(r"^pdf:[0-9a-f]{16}$"),
    "x_thread": re.compile(r"^x:[A-Za-z0-9._-]+$"),
    "book_note": re.compile(r"^note:[A-Za-z0-9._-]+$"),
}

SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

SECRET_PATTERNS = (
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("stripe-key", re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("jwt-token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("bearer-token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}")),
    ("x-cookie-token", re.compile(r"\b(?:auth_token|ct0)\s*=\s*[0-9a-fA-F]{16,}")),
    ("url-credentials", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:@/\"'`]+:[^\s:@/\"'`]+@", re.IGNORECASE)),
)

SECRET_ASSIGN_RE = re.compile(
    r"(?i)(?<![a-z])(?:api[_-]?key|secret|auth[_-]?token|access[_-]?token|passw(?:or)?d|private[_-]?key|client[_-]?secret)"
    r"[\w-]*[\"']?\s*[:=]\s*([\"'`])([^\"'`\s]{8,})\1"
)

SAFE_PLACEHOLDER_RE = re.compile(
    r"^(?:\$\{?[A-Za-z_]|process\.env\.|os\.environ|import\.meta\.|<[^>]+>|\[secret removed\]"
    r"|example|dummy|placeholder|your[_-]|sample|test[_-]|fake|mock|changeme|replace[_-]|insert[_-]|redacted|x{4,})",
    re.IGNORECASE,
)


def _is_valid_http_url(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return False
    return not (parts.username or parts.password)


def _scan_secrets(text: str, source_label: str, issues: list[dict[str, str]]) -> None:
    for line_no, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                issues.append({
                    "code": "secret-detected",
                    "path": f"{source_label}:{line_no}",
                    "message": f"Potential secret or credential detected ({kind}) in {source_label} line {line_no}",
                })
        for match in SECRET_ASSIGN_RE.finditer(line):
            value = match.group(2)
            if not SAFE_PLACEHOLDER_RE.match(value):
                issues.append({
                    "code": "secret-detected",
                    "path": f"{source_label}:{line_no}",
                    "message": f"Potential hardcoded credential assignment detected in {source_label} line {line_no}",
                })


def validate_source_item_file(item_path: Path) -> dict[str, Any]:
    """source_item.json과 같은 디렉터리의 contentFile을 검증하고 결과 보고서를 반환한다."""
    issues: list[dict[str, str]] = []

    if not item_path.is_file():
        return {
            "ok": False,
            "file": str(item_path),
            "issues": [{"code": "missing-file", "path": str(item_path), "message": f"File not found: {item_path}"}],
        }

    raw_json_text = item_path.read_text(encoding="utf-8")
    try:
        data = json.loads(raw_json_text)
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "file": str(item_path),
            "issues": [{"code": "invalid-json", "path": "$", "message": f"Invalid JSON: {exc}"}],
        }

    if not isinstance(data, dict):
        return {
            "ok": False,
            "file": str(item_path),
            "issues": [{"code": "invalid-root", "path": "$", "message": "Root JSON value must be an object"}],
        }

    # 1. 필수 필드 존재 및 스키마 미정의 루트 키(additionalProperties: false) 확인
    for field in REQUIRED_FIELDS:
        if field not in data:
            issues.append({
                "code": "missing-field",
                "path": f"$.{field}",
                "message": f"Missing required field '{field}'",
            })
    for extra_key in sorted(set(data.keys()) - set(REQUIRED_FIELDS)):
        issues.append({
            "code": "unexpected-field",
            "path": f"$.{extra_key}",
            "message": f"Unexpected top-level field '{extra_key}' is not allowed by schemaVersion '{SCHEMA_VERSION}'",
        })

    # 2. schemaVersion 확인
    if "schemaVersion" in data and data["schemaVersion"] != SCHEMA_VERSION:
        issues.append({
            "code": "invalid-schema-version",
            "path": "$.schemaVersion",
            "message": f"Expected schemaVersion '{SCHEMA_VERSION}', got {data['schemaVersion']!r}",
        })

    # 3. sourceType과 sourceKey 접두사·형식 확인
    source_type = data.get("sourceType")
    source_key = data.get("sourceKey")
    if "sourceType" in data and (not isinstance(source_type, str) or source_type not in SOURCE_TYPE_PREFIXES):
        allowed = ", ".join(sorted(SOURCE_TYPE_PREFIXES))
        issues.append({
            "code": "invalid-source-type",
            "path": "$.sourceType",
            "message": f"sourceType must be one of [{allowed}], got {source_type!r}",
        })
    if "sourceKey" in data:
        if not isinstance(source_key, str) or not source_key.strip():
            issues.append({
                "code": "invalid-source-key-format",
                "path": "$.sourceKey",
                "message": "sourceKey must be a non-empty string",
            })
        elif isinstance(source_type, str) and source_type in SOURCE_TYPE_PREFIXES:
            expected_prefix = SOURCE_TYPE_PREFIXES[source_type]
            if not source_key.startswith(expected_prefix):
                issues.append({
                    "code": "invalid-source-key-prefix",
                    "path": "$.sourceKey",
                    "message": (
                        f"sourceKey {source_key!r} must start with '{expected_prefix}' "
                        f"for sourceType '{source_type}'"
                    ),
                })
            elif not SOURCE_KEY_PATTERNS[source_type].fullmatch(source_key):
                issues.append({
                    "code": "invalid-source-key-format",
                    "path": "$.sourceKey",
                    "message": f"sourceKey {source_key!r} does not match pattern for '{source_type}'",
                })

    # 4. URL·문자열·날짜 확인
    if "canonicalUrl" in data and data["canonicalUrl"] is not None and not _is_valid_http_url(data["canonicalUrl"]):
        issues.append({
            "code": "invalid-canonical-url",
            "path": "$.canonicalUrl",
            "message": f"canonicalUrl must be null or a valid http(s) URL without credentials: {data['canonicalUrl']!r}",
        })

    for non_empty_field, code in (("title", "empty-title"), ("summary", "empty-summary")):
        if non_empty_field in data:
            val = data[non_empty_field]
            if not isinstance(val, str) or not val.strip():
                issues.append({
                    "code": code,
                    "path": f"$.{non_empty_field}",
                    "message": f"'{non_empty_field}' must be a non-empty string",
                })

    for nullable_str in ("author", "channelOrPublisher", "language"):
        if nullable_str in data and data[nullable_str] is not None and not isinstance(data[nullable_str], str):
            issues.append({
                "code": "invalid-type",
                "path": f"$.{nullable_str}",
                "message": f"'{nullable_str}' must be a string or null",
            })

    if (
        "publishedAt" in data
        and data["publishedAt"] is not None
        and (not isinstance(data["publishedAt"], str) or not is_valid_iso_date_or_datetime(data["publishedAt"]))
    ):
        issues.append({
            "code": "invalid-published-at",
            "path": "$.publishedAt",
            "message": f"publishedAt must be null or ISO-8601 date/datetime, got {data['publishedAt']!r}",
        })

    if "fetchedAt" in data and (not isinstance(data["fetchedAt"], str) or not is_valid_utc_iso_datetime(data["fetchedAt"])):
        issues.append({
            "code": "invalid-fetched-at",
            "path": "$.fetchedAt",
            "message": f"fetchedAt must be an ISO-8601 UTC timestamp (Z or +00:00), got {data['fetchedAt']!r}",
        })

    # 5. 동반 contentFile 존재 및 payloadSha256 일치 확인
    content_text: str | None = None
    content_file = data.get("contentFile")
    payload_sha = data.get("payloadSha256")
    if "payloadSha256" in data and (not isinstance(payload_sha, str) or not SHA256_HEX_RE.fullmatch(payload_sha)):
        issues.append({
            "code": "invalid-hash-format",
            "path": "$.payloadSha256",
            "message": f"payloadSha256 must be a 64-character lowercase hex SHA-256 string, got {payload_sha!r}",
        })

    if "contentFile" in data:
        if not isinstance(content_file, str) or not content_file.strip():
            issues.append({
                "code": "invalid-content-file",
                "path": "$.contentFile",
                "message": "contentFile must be a non-empty relative filename",
            })
        else:
            rel_path = Path(content_file)
            if rel_path.is_absolute() or ".." in rel_path.parts:
                issues.append({
                    "code": "invalid-content-file",
                    "path": "$.contentFile",
                    "message": f"contentFile must stay within the bundle directory (got {content_file!r})",
                })
            else:
                companion = (item_path.parent / rel_path).resolve()
                bundle_root = item_path.parent.resolve()
                try:
                    companion.relative_to(bundle_root)
                except ValueError:
                    issues.append({
                        "code": "invalid-content-file",
                        "path": "$.contentFile",
                        "message": f"contentFile resolves outside the bundle directory: {content_file!r}",
                    })
                else:
                    if not companion.is_file():
                        issues.append({
                            "code": "missing-content-file",
                            "path": "$.contentFile",
                            "message": f"Companion content file not found: {companion}",
                        })
                    else:
                        raw_bytes = companion.read_bytes()
                        actual_sha = sha256_hex(raw_bytes)
                        if isinstance(payload_sha, str) and SHA256_HEX_RE.fullmatch(payload_sha) and actual_sha != payload_sha:
                            issues.append({
                                "code": "hash-mismatch",
                                "path": "$.payloadSha256",
                                "message": (
                                    f"payloadSha256 mismatch for '{content_file}': "
                                    f"expected {payload_sha}, actual {actual_sha}"
                                ),
                            })
                        try:
                            content_text = raw_bytes.decode("utf-8")
                            if not content_text.strip():
                                issues.append({
                                    "code": "empty-content-file",
                                    "path": "$.contentFile",
                                    "message": f"Companion content file '{content_file}' is empty or contains only whitespace",
                                })
                        except UnicodeDecodeError as exc:
                            issues.append({
                                "code": "invalid-content-encoding",
                                "path": "$.contentFile",
                                "message": f"Companion content file is not valid UTF-8: {exc}",
                            })

    # 6. 배열 필드 검증
    sections = data.get("sections")
    if "sections" in data:
        if not isinstance(sections, list):
            issues.append({"code": "invalid-type", "path": "$.sections", "message": "sections must be an array"})
        else:
            for idx, entry in enumerate(sections):
                if not isinstance(entry, dict):
                    issues.append({"code": "invalid-section", "path": f"$.sections[{idx}]", "message": "section must be an object"})
                    continue
                for key in ("location", "heading", "summary"):
                    if not isinstance(entry.get(key), str):
                        issues.append({
                            "code": "invalid-section",
                            "path": f"$.sections[{idx}].{key}",
                            "message": f"section.{key} must be a string",
                        })
                if not isinstance(entry.get("evidence"), list):
                    issues.append({
                        "code": "invalid-section",
                        "path": f"$.sections[{idx}].evidence",
                        "message": "section.evidence must be an array",
                    })

    visual_evidence = data.get("visualEvidence")
    if "visualEvidence" in data:
        if not isinstance(visual_evidence, list):
            issues.append({"code": "invalid-type", "path": "$.visualEvidence", "message": "visualEvidence must be an array"})
        else:
            for idx, entry in enumerate(visual_evidence):
                if not isinstance(entry, dict):
                    issues.append({"code": "invalid-visual-evidence", "path": f"$.visualEvidence[{idx}]", "message": "visualEvidence item must be an object"})
                    continue
                if entry.get("location") is not None and not isinstance(entry.get("location"), str):
                    issues.append({"code": "invalid-visual-evidence", "path": f"$.visualEvidence[{idx}].location", "message": "location must be a string or null"})
                for key in ("kind", "question", "observation"):
                    if not isinstance(entry.get(key), str):
                        issues.append({"code": "invalid-visual-evidence", "path": f"$.visualEvidence[{idx}].{key}", "message": f"{key} must be a string"})
                if not isinstance(entry.get("unresolved"), list) or not all(isinstance(u, str) for u in entry["unresolved"]):
                    issues.append({"code": "invalid-visual-evidence", "path": f"$.visualEvidence[{idx}].unresolved", "message": "unresolved must be an array of strings"})
                if "sourceRef" not in entry or (
                    entry["sourceRef"] is not None and not isinstance(entry["sourceRef"], (str, dict))
                ):
                    issues.append({"code": "invalid-visual-evidence", "path": f"$.visualEvidence[{idx}].sourceRef", "message": "sourceRef must be a string, object, or null"})

    claims = data.get("claims")
    if "claims" in data:
        if not isinstance(claims, list):
            issues.append({"code": "invalid-type", "path": "$.claims", "message": "claims must be an array"})
        else:
            for idx, entry in enumerate(claims):
                if not isinstance(entry, dict):
                    issues.append({"code": "invalid-claim", "path": f"$.claims[{idx}]", "message": "claim must be an object"})
                    continue
                if not isinstance(entry.get("text"), str) or not entry["text"].strip():
                    issues.append({"code": "invalid-claim", "path": f"$.claims[{idx}].text", "message": "claim.text must be a non-empty string"})
                if "attribution" not in entry or (entry["attribution"] is not None and not isinstance(entry["attribution"], str)):
                    issues.append({"code": "invalid-claim", "path": f"$.claims[{idx}].attribution", "message": "claim.attribution must be a string or null"})
                if "location" not in entry or (entry["location"] is not None and not isinstance(entry["location"], str)):
                    issues.append({"code": "invalid-claim", "path": f"$.claims[{idx}].location", "message": "claim.location must be a string or null"})

    links = data.get("links")
    if "links" in data:
        if not isinstance(links, list):
            issues.append({"code": "invalid-type", "path": "$.links", "message": "links must be an array"})
        else:
            for idx, entry in enumerate(links):
                if not _is_valid_http_url(entry):
                    issues.append({
                        "code": "invalid-link",
                        "path": f"$.links[{idx}]",
                        "message": f"link must be a valid http(s) URL without credentials: {entry!r}",
                    })

    unverified = data.get("unverified")
    if "unverified" in data:
        if not isinstance(unverified, list):
            issues.append({"code": "invalid-type", "path": "$.unverified", "message": "unverified must be an array"})
        else:
            for idx, entry in enumerate(unverified):
                if not isinstance(entry, str) or not entry.strip():
                    issues.append({
                        "code": "invalid-unverified",
                        "path": f"$.unverified[{idx}]",
                        "message": "unverified item must be a non-empty string",
                    })

    # 7. sourceMeta 일관성 검사
    source_meta = data.get("sourceMeta")
    if "sourceMeta" in data:
        if not isinstance(source_meta, dict):
            issues.append({"code": "invalid-source-meta", "path": "$.sourceMeta", "message": "sourceMeta must be an object"})
        else:
            if source_type == "youtube" and isinstance(source_meta.get("video"), dict):
                vid = source_meta["video"].get("videoId")
                if isinstance(vid, str) and isinstance(source_key, str) and source_key != f"yt:{vid}":
                    issues.append({
                        "code": "source-meta-mismatch",
                        "path": "$.sourceMeta.video.videoId",
                        "message": f"videoId '{vid}' does not match sourceKey '{source_key}'",
                    })
            if source_type == "x_thread" and isinstance(source_meta.get("x"), dict):
                sid = source_meta["x"].get("statusId")
                if isinstance(sid, str) and isinstance(source_key, str) and source_key != f"x:{sid}":
                    issues.append({
                        "code": "source-meta-mismatch",
                        "path": "$.sourceMeta.x.statusId",
                        "message": f"statusId '{sid}' does not match sourceKey '{source_key}'",
                    })

    # 8. 시크릿·토큰 문자열 혼입 검사
    _scan_secrets(raw_json_text, item_path.name, issues)
    if content_text is not None:
        _scan_secrets(content_text, str(content_file), issues)

    return {
        "ok": not issues,
        "file": str(item_path),
        "sourceKey": source_key if isinstance(source_key, str) else None,
        "sourceType": source_type if isinstance(source_type, str) else None,
        "issueCount": len(issues),
        "issues": issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="Path to source_item.json or a bundle directory containing it")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON report")
    args = parser.parse_args()

    item_path = args.target / "source_item.json" if args.target.is_dir() else args.target
    report = validate_source_item_file(item_path)

    if args.as_json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    elif report["ok"]:
        print(f"OK: {report['sourceKey']} ({report['sourceType']}) verified at {report['file']}")
    else:
        for issue in report["issues"]:
            print(f"{issue['path']}: [{issue['code']}] {issue['message']}")

    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
