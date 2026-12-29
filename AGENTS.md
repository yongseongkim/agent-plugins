# 개인 에이전트 플러그인

개인 워크플로를 플러그인으로 배포한다.
설치와 등록 절차는 [플러그인 사용법](plugins/README.md)에 있다.

| 작업 | 처음 볼 곳 |
| --- | --- |
| 주석과 개발 문서의 작성·교정 기준 변경 | [write-dev-docs/README.md](plugins/write-dev-docs/README.md), [write-dev-docs/SKILL.md](plugins/write-dev-docs/skills/write-dev-docs/SKILL.md), [문서 유형·구조 가이드](plugins/write-dev-docs/skills/write-dev-docs/references/document-types.md) |
| 주석·문서 편집 시 자동 안내 훅 변경 | [remind_write_dev_docs.py](plugins/write-dev-docs/hooks/remind_write_dev_docs.py), [Antigravity 훅 설정](plugins/write-dev-docs/hooks.json), [Claude Code 훅 설정](plugins/write-dev-docs/hooks/claude-hooks.json), [테스트](tests/test_write_dev_docs_hook.py) |
| ASCII 시스템 컴포넌트 구조도·사용자 플로우 스캔·렌더링·검증 및 벤더링 동기화 변경 | [ascii-system-diagram/README.md](plugins/ascii-system-diagram/README.md), [ascii-system-components/SKILL.md](plugins/ascii-system-diagram/skills/ascii-system-components/SKILL.md), [ascii-user-flow/SKILL.md](plugins/ascii-system-diagram/skills/ascii-user-flow/SKILL.md), [작성 가이드](plugins/ascii-system-diagram/skills/ascii-system-components/references/guide.md), [스크립트](plugins/ascii-system-diagram/skills/ascii-system-components/scripts/), [벤더링 동기화](scripts/sync_vendored_assets.py), [테스트](tests/test_ascii_diagram.py) |
| 엔지니어링 원칙 스킬(설계·TDD·디버깅·변경·검증·리뷰·하네스) 기준 변경 | [engineering-principles/README.md](plugins/engineering-principles/README.md)와 각 스킬의 `SKILL.md` |
| 서비스 로고·앱 아이콘 제작 기준, 비교 시트·웹 자산 생성, 검증 스크립트 변경 | [generate-icon/README.md](plugins/generate-icon/README.md), [generate-icon/SKILL.md](plugins/generate-icon/skills/generate-icon/SKILL.md), [웹 가이드](plugins/generate-icon/skills/generate-icon/references/web.md), [Android 가이드](plugins/generate-icon/skills/generate-icon/references/android.md), [스크립트](plugins/generate-icon/skills/generate-icon/scripts/), [테스트](tests/test_generate_icon.py) |
| 영상 분석에서 자막·전사·OCR을 시간순으로 합치는 방식 변경 | [video_evidence.py](plugins/video-analysis/skills/video-analysis/scripts/video_evidence.py)의 `build_timeline`과 [테스트](tests/test_video_analysis.py) |
| 영상 분석의 프레임 격자·영역 자르기, 요약 형식, Markdown 링크·목록 검사 변경 | [video-analysis/SKILL.md](plugins/video-analysis/skills/video-analysis/SKILL.md), [요약 형식](plugins/video-analysis/skills/video-analysis/references/profiles.md), [contact_sheet.py](plugins/video-analysis/skills/video-analysis/scripts/contact_sheet.py), [inspect_frames.py](plugins/video-analysis/skills/video-analysis/scripts/inspect_frames.py), [verify_markdown.py](plugins/video-analysis/skills/video-analysis/scripts/verify_markdown.py), [테스트](tests/test_video_analysis.py) |
| 화면 글자의 위치가 어긋날 때 | [ocr.swift](plugins/video-analysis/skills/video-analysis/scripts/ocr.swift)의 좌표 변환과 [video_evidence.py](plugins/video-analysis/skills/video-analysis/scripts/video_evidence.py)의 `normalized_ocr_box` |
| 범용 콘텐츠 수집·정리(`source-intake`)의 표준 계약, 어댑터 스크립트, 검증 게이트 변경 | [source-intake/README.md](plugins/source-intake/README.md), [source-intake/SKILL.md](plugins/source-intake/skills/source-intake/SKILL.md), [표준 계약 스키마](plugins/source-intake/skills/source-intake/references/source_item.schema.json), [어댑터 규칙](plugins/source-intake/skills/source-intake/references/adapters.md), [스크립트](plugins/source-intake/skills/source-intake/scripts/), [테스트](tests/test_source_intake.py) |
| 플러그인 추가 또는 목록에서 누락된 항목 확인 | [Codex 목록](.agents/plugins/marketplace.json), [Claude Code 목록](.claude-plugin/marketplace.json), [두 목록과 패키지를 대조하는 테스트](tests/test_catalog.py) |
| 영상 분석 스킬의 단독 설치 경로 변경 | [install.py](install.py)와 [설치 테스트](tests/test_install.py) |
