# 개발 문서·주석 작성·교정 (`write-dev-docs`)

코드 주석과 한국어 개발 문서의 구조를 잡고 모호한 표현을 다듬으며, 코드만 봐서는 알 수 없는 업무상의 이유를 남기는 플러그인입니다.

```text
문서 유형·구조 점검 --> 주석·문장 작성·교정
  --> ASCII 구조도 검증(선택) --> 구현·diff 대조
```

화살표(`-->`)는 문서를 작성하거나 교정할 때 따르는 작업 순서입니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [write-dev-docs 스킬](skills/write-dev-docs/SKILL.md) | 문서 유형·정보 구조·제목·주석 보존·한국어 문장 교정·구현 대조 지침 |
| [문서 유형·구조 가이드](skills/write-dev-docs/references/document-types.md) | 학습·문제 해결·참조·설명 4가지 문서 유형 선택 표, 유형별 기본 골격, 다중 문서 배치 기준 |
| [ASCII 구조도 가이드](skills/write-dev-docs/references/ascii-diagram-guide.md) | 단독 설치 환경에서도 구조도를 작성할 수 있도록 `ascii-system-diagram` 정본에서 동기화한 가이드 |
| [verify_ascii.py](skills/write-dev-docs/scripts/verify_ascii.py) | 문서에 넣은 ASCII 다이어그램의 상자 정렬, 한글 2칸 폭, 줄 폭(88칸), 화살표 범례, 시크릿 노출을 검사하는 스크립트 |
| [remind_write_dev_docs.py](hooks/remind_write_dev_docs.py) | Antigravity([hooks.json](hooks.json))와 Claude Code([claude-hooks.json](hooks/claude-hooks.json))에서 주석·한국어 문구·Markdown 파일을 처음 수정할 때 대화마다 한 번 스킬을 읽도록 안내하는 훅 |

## 사용 방법

설치한 뒤 작업할 프로젝트에서 새 세션을 열고 원하는 문서나 주석 범위를 지정해 요청합니다.

```text
write-dev-docs로 이번 PR에서 추가한 주석을 다듬어줘.
write-dev-docs로 결제 실패 트러블슈팅 문서를 작성해줘.
```

문서에 ASCII 다이어그램을 넣거나 고쳤다면 아래 명령으로 레이아웃과 시크릿 노출을 검사합니다.

```sh
python3 plugins/write-dev-docs/skills/write-dev-docs/scripts/verify_ascii.py --strict README.md
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
