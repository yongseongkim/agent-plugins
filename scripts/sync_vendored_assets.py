#!/usr/bin/env python3
"""ascii-system-diagram의 정본 가이드와 검증 스크립트를 korean-dev-prose 내부로 멱등 동기화한다.

korean-dev-prose를 단독 설치한 환경에서도 ASCII 구조도 작성 기준과 자동 검증기를
그대로 쓸 수 있게 유지하면서, 두 플러그인을 함께 설치할 때 스킬 이름 충돌을 피한다.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# (정본 경로, 벤더링 대상 경로) 목록. tests/test_catalog.py가 같은 기준을 검증한다.
VENDOR_PAIRS: tuple[tuple[str, str], ...] = (
    (
        "plugins/ascii-system-diagram/skills/ascii-system-components/references/guide.md",
        "plugins/korean-dev-prose/skills/edit-korean-dev-prose/references/ascii-diagram-guide.md",
    ),
    (
        "plugins/ascii-system-diagram/skills/ascii-system-components/scripts/verify_ascii.py",
        "plugins/korean-dev-prose/skills/edit-korean-dev-prose/scripts/verify_ascii.py",
    ),
)


def atomic_write_bytes(dest: Path, data: bytes, mode: int) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, dest)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def sync_all(*, root: Path = ROOT, check_only: bool = False) -> list[str]:
    """동기화가 필요했거나(--check에서는 어긋난) 대상 경로 목록을 반환한다."""
    changed: list[str] = []
    for src_rel, dst_rel in VENDOR_PAIRS:
        src = root / src_rel
        dst = root / dst_rel
        if not src.is_file():
            raise FileNotFoundError(f"정본 파일을 찾을 수 없다: {src}")
        src_bytes = src.read_bytes()
        dst_bytes = dst.read_bytes() if dst.is_file() else None
        if dst_bytes == src_bytes:
            continue
        changed.append(dst_rel)
        if not check_only:
            atomic_write_bytes(dst, src_bytes, src.stat().st_mode & 0o777)
    return changed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ascii-system-diagram 정본 자산을 korean-dev-prose 벤더링 경로와 동기화한다."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="파일을 쓰지 않고 정본과 벤더링 사본의 일치 여부만 검사한다.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    drifted = sync_all(check_only=args.check)
    if args.check:
        if drifted:
            for path in drifted:
                print(f"DRIFT: {path}", file=sys.stderr)
            print("python3 scripts/sync_vendored_assets.py 로 벤더링 사본을 동기화한다.", file=sys.stderr)
            return 1
        print(f"OK: {len(VENDOR_PAIRS)} vendored asset(s) in sync")
        return 0

    if drifted:
        for path in drifted:
            print(f"Synced: {path}")
    else:
        print(f"Already in sync: {len(VENDOR_PAIRS)} vendored asset(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
