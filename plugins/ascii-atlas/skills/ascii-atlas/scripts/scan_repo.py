#!/usr/bin/env python3
"""저장소의 구조·의존성·외부 호스트·DB 테이블·git 변경 팩트를 요약한다.

Atlas의 '에이전트는 의미(그룹·이름·요약)를 정하고, 빌더는 사실(import·테이블·변경량)을 수집한다'는
역할 분리를 ASCII 모델 작성 전에 수행하기 위한 탐색 도구다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from _ascii_common import summarize_repo_facts


def format_text_report(facts: dict) -> str:
    lines: list[str] = [
        f"Repo: {facts['repo']}",
        f"Files: {facts['total_files']} ("
        + ", ".join(f"{lang}={cnt}" for lang, cnt in facts["languages"].items())
        + ")",
    ]

    if facts["directories"]:
        lines.append("\nDirectories:")
        for folder, count in list(facts["directories"].items())[:25]:
            lines.append(f"  {folder:<32} {count} file(s)")

    if facts["manifests"]:
        lines.append("\nManifests:")
        for mname, deps in facts["manifests"].items():
            preview = ", ".join(deps[:12])
            if len(deps) > 12:
                preview += f", ... (+{len(deps) - 12})"
            lines.append(f"  {mname}: {preview or '(none)'}")

    if facts["external_hosts"]:
        lines.append("\nExternal hosts:")
        for host in facts["external_hosts"][:20]:
            lines.append(f"  {host}")

    if facts["env_keys"]:
        lines.append("\nEnv var keys (names only):")
        lines.append("  " + ", ".join(facts["env_keys"][:30]))

    if facts["tables"]:
        total_tables = len(facts["tables"])
        lines.append(f"\nDatabase tables ({total_tables}):")
        for tbl in facts["tables"][:25]:
            fk_str = ", ".join(f"{col}->{ref}" for col, ref in tbl["fks"])
            suffix = f"  FK({fk_str})" if fk_str else ""
            lines.append(f"  {tbl['name']} ({tbl['file']}): {len(tbl['columns'])} cols{suffix}")
        if total_tables > 25:
            lines.append(f"  ... (+{total_tables - 25} more)")

    if facts["connections"]:
        lines.append("\nTop module connections (imports):")
        for conn in facts["connections"][:25]:
            lines.append(f"  {conn['from']} -> {conn['to']}  ({conn['weight']})")

    git_diff = facts.get("git_diff")
    if git_diff is not None:
        lines.append(f"\nGit diff ({git_diff['label']}): {len(git_diff['files'])} file(s)")
        for f in git_diff["files"][:30]:
            lines.append(f"  [{f['status']}] {f['path']} (+{f['added']} -{f['removed']})")
        if git_diff["added_edges"]:
            lines.append("  Added edges:")
            for src, dst in git_diff["added_edges"][:20]:
                lines.append(f"    + {src} -> {dst}")
        if git_diff["removed_edges"]:
            lines.append("  Removed edges:")
            for src, dst in git_diff["removed_edges"][:20]:
                lines.append(f"    - {src} -> {dst}")

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="저장소의 파일·의존성·외부 호스트·DB 테이블·git 변경 팩트를 스캔한다."
    )
    parser.add_argument("repo", nargs="?", default=".", help="스캔할 저장소 루트 경로(기본 현재 디렉터리)")
    parser.add_argument("--exclude", action="append", default=[], help="제외할 glob 패턴(여러 번 지정 가능)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--git-range", help="변경 팩트를 수집할 git 범위(예: main..HEAD)")
    group.add_argument("--commits", type=int, help="최근 N개 커밋의 변경 팩트를 수집한다.")
    group.add_argument("--uncommitted", action="store_true", help="HEAD 대비 현재 워킹 트리 변경을 수집한다.")
    parser.add_argument("--json", action="store_true", help="결과를 JSON으로 출력한다.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"디렉터리를 찾을 수 없다: {repo}", file=sys.stderr)
        return 2

    facts = summarize_repo_facts(
        repo,
        exclude=args.exclude,
        git_range=args.git_range,
        commits=args.commits,
        uncommitted=args.uncommitted,
    )
    if args.json:
        print(json.dumps(facts, ensure_ascii=False, indent=2))
    else:
        print(format_text_report(facts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
