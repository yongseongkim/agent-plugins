#!/usr/bin/env python3
"""video-analysis 실행 디렉터리(analysis.json, metadata.json, summary.md)를 source_item.json + content.md로 래핑한다."""
from __future__ import annotations

import argparse
import json
import re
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
    format_clock,
    format_clock_range,
    normalize_markdown,
    normalize_url,
    parse_any_date,
    sha256_text,
    utc_now_iso,
    write_intake_bundle,
)

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _format_evidence_source_ref(evidence: list[Any], fallback_time: float | None = None) -> str | None:
    if not evidence:
        return None
    refs: list[str] = []
    for entry in evidence:
        if isinstance(entry, str) and entry.strip():
            refs.append(entry.strip())
        elif isinstance(entry, dict):
            file_part = str(entry.get("file") or "").strip()
            if entry.get("timeSeconds") is not None:
                t_val = entry["timeSeconds"]
                refs.append(f"{file_part}#t={t_val}" if file_part else f"t={t_val}")
            elif entry.get("eventIndex") is not None:
                idx = entry["eventIndex"]
                refs.append(f"{file_part}#event={idx}" if file_part else f"event={idx}")
            elif entry.get("url"):
                refs.append(str(entry["url"]))
            elif file_part:
                refs.append(file_part)
    if refs:
        return "; ".join(refs)
    if fallback_time is not None:
        return f"t={fallback_time}"
    return None


def _location_from_evidence(evidence: list[Any]) -> str | None:
    for entry in evidence:
        if isinstance(entry, dict) and entry.get("timeSeconds") is not None:
            return format_clock(entry["timeSeconds"])
    return None


def _render_fallback_markdown(
    *,
    title: str,
    canonical_url: str | None,
    author: str | None,
    published_at: str | None,
    purpose: str | None,
    sections: list[dict[str, Any]],
    visual_evidence: list[dict[str, Any]],
    claims: list[dict[str, Any]],
    unverified: list[str],
) -> str:
    lines = [f"# {title}", ""]
    meta_lines = []
    if canonical_url:
        meta_lines.append(f"- URL: {canonical_url}")
    if author:
        meta_lines.append(f"- Channel / Author: {author}")
    if published_at:
        meta_lines.append(f"- Published: {published_at}")
    if purpose:
        meta_lines.append(f"- Analysis purpose: {purpose}")
    if meta_lines:
        lines.extend(meta_lines)
        lines.append("")

    if sections:
        lines.append("## Sections")
        lines.append("")
        for sec in sections:
            lines.append(f"- {sec['location']} {sec['summary']}")
        lines.append("")

    if visual_evidence:
        lines.append("## Visual Evidence")
        lines.append("")
        for item in visual_evidence:
            loc = item["location"] or "[unknown]"
            lines.append(f"- {loc} {item['question']} -> {item['observation']}")
            if item["unresolved"]:
                lines.append(f"  - Unresolved: {'; '.join(item['unresolved'])}")
        lines.append("")

    if claims:
        lines.append("## Findings")
        lines.append("")
        for claim in claims:
            loc = f"{claim['location']} " if claim.get("location") else ""
            lines.append(f"- {loc}{claim['text']}")
        lines.append("")

    if unverified:
        lines.append("## Unverified")
        lines.append("")
        for note in unverified:
            lines.append(f"- {note}")
        lines.append("")

    return normalize_markdown("\n".join(lines))


def wrap_video_analysis(
    analysis: dict[str, Any],
    *,
    metadata: dict[str, Any] | None = None,
    summary_md: str | None = None,
    timeline: dict[str, Any] | None = None,
    canonical_url: str | None = None,
    fetched_at: str | None = None,
) -> tuple[dict[str, Any], str]:
    """video-analysis 산출물을 표준 source_item.json 사전과 content.md로 무손실 변환한다."""
    video_id = str(analysis.get("videoId") or "").strip()
    if not video_id:
        raise ValueError("analysis.json is missing required non-empty 'videoId'")

    meta = metadata or {}
    raw_url = (
        canonical_url
        or meta.get("webpage_url")
        or meta.get("original_url")
        or (f"https://www.youtube.com/watch?v={video_id}" if YOUTUBE_ID_RE.fullmatch(video_id) else None)
    )
    resolved_url = normalize_url(raw_url) if raw_url else None

    title = (
        str(meta.get("title") or meta.get("fulltitle") or "").strip()
        or str(analysis.get("purpose") or "").strip()
        or f"Video {video_id}"
    )
    channel = str(meta.get("channel") or meta.get("uploader") or "").strip() or None
    author = str(meta.get("uploader") or meta.get("channel") or "").strip() or None
    published_at = parse_any_date(
        meta.get("release_timestamp")
        or meta.get("timestamp")
        or meta.get("upload_date")
        or meta.get("publishedAt")
    )
    language = str(meta.get("language") or "").strip() or None

    duration_seconds = meta.get("duration")
    if duration_seconds is None:
        duration_seconds = meta.get("durationSeconds")
    if duration_seconds is None and timeline:
        duration_seconds = timeline.get("durationSeconds")
    if duration_seconds is None:
        end_times = [
            sec.get("endSeconds")
            for sec in (analysis.get("sections") or [])
            if isinstance(sec, dict) and isinstance(sec.get("endSeconds"), (int, float))
        ]
        if end_times:
            duration_seconds = max(end_times)

    # 1. sections[] 무손실 매핑
    sections: list[dict[str, Any]] = []
    for idx, sec in enumerate(analysis.get("sections") or [], start=1):
        if not isinstance(sec, dict):
            continue
        start_sec = sec.get("startSeconds")
        end_sec = sec.get("endSeconds")
        location = format_clock_range(start_sec, end_sec)
        heading = str(sec.get("heading") or "").strip() or f"Segment {idx} {location}"
        sections.append({
            "location": location,
            "heading": heading,
            "summary": str(sec.get("summary") or "").strip(),
            "evidence": list(sec.get("evidence") or []),
            "startSeconds": start_sec,
            "endSeconds": end_sec,
        })

    # 2. visualChecks[] -> visualEvidence[] 무손실 매핑
    visual_evidence: list[dict[str, Any]] = []
    unverified: list[str] = []
    for check in analysis.get("visualChecks") or []:
        if not isinstance(check, dict):
            continue
        time_sec = check.get("timeSeconds")
        location = format_clock(time_sec)
        evidence_list = list(check.get("evidence") or [])
        unresolved_list = [str(item).strip() for item in (check.get("unresolved") or []) if str(item).strip()]
        question = str(check.get("question") or "").strip()
        observation = str(check.get("observation") or "").strip()
        visual_evidence.append({
            "location": location,
            "kind": str(check.get("kind") or "frame").strip(),
            "question": question,
            "observation": observation,
            "unresolved": unresolved_list,
            "sourceRef": _format_evidence_source_ref(evidence_list, fallback_time=time_sec),
            "evidence": evidence_list,
        })
        for item in unresolved_list:
            prefix = f"{location} " if location else ""
            unverified.append(f"{prefix}Visual check unresolved ({question}): {item}")

    # 3. findings[] -> claims[] 무손실 매핑
    claims: list[dict[str, Any]] = []
    for finding in analysis.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        conclusion = str(finding.get("conclusion") or "").strip()
        if not conclusion:
            continue
        evidence_list = list(finding.get("evidence") or [])
        claims.append({
            "text": conclusion,
            "attribution": author or channel,
            "location": _location_from_evidence(evidence_list),
            "evidence": evidence_list,
        })

    # 4. coverage 누락·갭을 unverified[]로 전파한다.
    coverage = analysis.get("coverage")
    if isinstance(coverage, dict):
        for gap in coverage.get("gaps") or []:
            text = str(gap).strip()
            if text:
                unverified.append(text)
        tracks = coverage.get("tracks")
        if isinstance(tracks, dict):
            for track_name, status in tracks.items():
                status_str = str(status).strip().lower()
                if status_str and status_str not in {"ready", "ok", "present"}:
                    unverified.append(f"Track '{track_name}' status: {status_str}.")

    unverified = dedupe_preserve_order(unverified)

    # 5. 링크 추출(설명란·댓글·summary.md)
    link_sources = [str(meta.get("description") or "")]
    for comment in meta.get("comments") or []:
        if isinstance(comment, dict) and comment.get("text"):
            link_sources.append(str(comment["text"]))
    if summary_md:
        link_sources.append(summary_md)
    links = extract_urls("\n".join(link_sources), exclude=[resolved_url] if resolved_url else ())

    # 6. content.md 및 객관적 요약 구성
    if summary_md and summary_md.strip():
        content_md = normalize_markdown(summary_md)
    else:
        content_md = _render_fallback_markdown(
            title=title,
            canonical_url=resolved_url,
            author=author or channel,
            published_at=published_at,
            purpose=analysis.get("purpose"),
            sections=sections,
            visual_evidence=visual_evidence,
            claims=claims,
            unverified=unverified,
        )

    # purpose는 호출자의 질문 프롬프트이므로 sections·claims 사실 요약이 비었을 때만 fallback으로 사용한다.
    summary_candidates: list[str] = []
    summary_candidates.extend(sec["summary"] for sec in sections[:3])
    summary_candidates.extend(claim["text"] for claim in claims[:2])
    fallback_summary = str(analysis.get("purpose") or "").strip() or title
    summary = build_objective_summary(summary_candidates, fallback=fallback_summary, max_sentences=4)

    source_item: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "sourceKey": f"yt:{video_id}",
        "sourceType": "youtube",
        "canonicalUrl": resolved_url,
        "title": title,
        "author": author,
        "channelOrPublisher": channel,
        "publishedAt": published_at,
        "fetchedAt": fetched_at or utc_now_iso(),
        "language": language,
        "contentFile": "content.md",
        "payloadSha256": sha256_text(content_md),
        "summary": summary,
        "sections": sections,
        "visualEvidence": visual_evidence,
        "claims": claims,
        "links": links,
        "unverified": unverified,
        "sourceMeta": {
            "video": {
                "videoId": video_id,
                "durationSeconds": duration_seconds,
                "timelineFingerprint": analysis.get("timelineFingerprint"),
                "coverage": coverage,
                "purpose": analysis.get("purpose"),
            }
        },
    }
    return source_item, content_md


def load_video_analysis_dir(
    run_path: Path,
    *,
    analysis_path: Path | None = None,
    metadata_path: Path | None = None,
    summary_path: Path | None = None,
    timeline_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None, str | None, dict[str, Any] | None]:
    """실행 디렉터리 또는 개별 경로에서 video-analysis 산출물을 읽는다."""
    if run_path.is_file():
        resolved_analysis = analysis_path or run_path
        base_dir = run_path.parent
    else:
        base_dir = run_path
        resolved_analysis = analysis_path or (base_dir / "analysis.json")

    if not resolved_analysis.is_file():
        raise FileNotFoundError(f"analysis.json not found: {resolved_analysis}")

    analysis = json.loads(resolved_analysis.read_text(encoding="utf-8"))

    resolved_metadata = metadata_path or (base_dir / "metadata.json")
    metadata = (
        json.loads(resolved_metadata.read_text(encoding="utf-8"))
        if resolved_metadata.is_file()
        else None
    )

    resolved_summary = summary_path or (base_dir / "summary.md")
    summary_md = (
        resolved_summary.read_text(encoding="utf-8")
        if resolved_summary.is_file()
        else None
    )

    resolved_timeline = timeline_path or (base_dir / "evidence_timeline.json")
    timeline = (
        json.loads(resolved_timeline.read_text(encoding="utf-8"))
        if resolved_timeline.is_file()
        else None
    )
    return analysis, metadata, summary_md, timeline


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_path", type=Path, help="video-analysis run directory or path to analysis.json")
    parser.add_argument("--analysis", type=Path, help="Override path to analysis.json")
    parser.add_argument("--metadata", type=Path, help="Override path to metadata.json")
    parser.add_argument("--summary", type=Path, help="Override path to summary.md")
    parser.add_argument("--timeline", type=Path, help="Override path to evidence_timeline.json")
    parser.add_argument("--canonical-url", help="Override canonical video URL")
    parser.add_argument("--out-dir", type=Path, help="Directory to write source_item.json and content.md")
    args = parser.parse_args()

    try:
        analysis, metadata, summary_md, timeline = load_video_analysis_dir(
            args.run_path,
            analysis_path=args.analysis,
            metadata_path=args.metadata,
            summary_path=args.summary,
            timeline_path=args.timeline,
        )
        source_item, content_md = wrap_video_analysis(
            analysis,
            metadata=metadata,
            summary_md=summary_md,
            timeline=timeline,
            canonical_url=args.canonical_url,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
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
