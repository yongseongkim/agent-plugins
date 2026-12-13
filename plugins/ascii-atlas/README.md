# ASCII 시스템 구조 지도 (`ascii-atlas`)

코드베이스의 컨테이너, 관계, 드릴다운, 커밋·PR 변경 위치를 ASCII 다이어그램으로 스캔·렌더링·검증하는 플러그인입니다.
[Visualizing code helps a lot](https://www.robimoller.com/blog/article/2026/12/visualizing-code-helps-a-lot)의 컨테이너·관계 중심 시각화 관점과 [papapitufo/atlas](https://github.com/papapitufo/atlas)의 의미·사실 분리 구조를 평문 ASCII 워크플로로 옮겼습니다.

```text
  +----------+
  | Repo/Git |
  +----------+
      |  Repo/Git --read--> scan_repo.py
      v
+----------------------------------------------------+
| System: ascii-atlas                                |
|   +--------------+                                 |
|   | scan_repo.py |                                 |
|   +--------------+                                 |
|       |  scan_repo.py --facts--> Agent (model)     |
|       v                                            |
|   +-----------------+                              |
|   | render_ascii.py |                              |
|   +-----------------+                              |
|       |  render_ascii.py --ASCII--> verify_ascii   |
|       v                                            |
|   +-----------------+                              |
|   | verify_ascii.py |                              |
|   +-----------------+                              |
+----------------------------------------------------+
      |  verify_ascii.py --pass--> Docs / PR / Review
      v
  +------------------+
  | README / AGENTS  |
  +------------------+

Legend:
  scan_repo.py    : 디렉터리·import·외부 호스트·DB 테이블·git 변경 팩트 수집
  render_ascii.py : Atlas JSON 모델을 Level 1·드릴다운·Diff ASCII로 렌더링
  verify_ascii.py : 상자 정렬·한글 2칸 폭·줄 폭(88칸)·화살표 범례·시크릿 검사
```

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [ascii-atlas 스킬](skills/ascii-atlas/SKILL.md) | 사실 스캔 → 의미 그룹핑 → 컨테이너·드릴다운·Diff 렌더링 → 자동 검증 절차 |
| [작성 가이드](skills/ascii-atlas/references/guide.md) | 문서별 배치 기준, 컨테이너·관계 원칙, 조용한 허브, 변경 오버레이, 한글 2칸 폭 규칙 (`korean-dev-prose`에도 벤더링) |
| [모델 스키마](skills/ascii-atlas/references/model-schema.md) | `render_ascii.py`가 읽는 Atlas 스타일 JSON/JSONC 모델 형식과 CLI 옵션 |
| [shelf.json 예시](skills/ascii-atlas/examples/shelf.json) | 바로 실행해 볼 수 있는 도서 대여 서비스 예시 모델 |
| [scan_repo.py](skills/ascii-atlas/scripts/scan_repo.py) | Python·JS/TS·Go·Java/Kotlin import, SQL·Prisma·Drizzle·JPA 테이블, 외부 호스트, 환경 변수 키, git diff 간선 변화 스캔 |
| [render_ascii.py](skills/ascii-atlas/scripts/render_ascii.py) | Level 1 컨테이너 지도(`containers`), 컨테이너·DB 드릴다운(`drill`), 변경 오버레이(`diff`) 결정론적 렌더링 |
| [verify_ascii.py](skills/ascii-atlas/scripts/verify_ascii.py) | Markdown·텍스트·표준 입력의 ASCII 상자 정렬, 한글 2칸 폭, 줄 폭, 탭, 화살표 범례, 시크릿 노출 자동 검사 |

## 빠른 실행 예시

포함된 스크립트는 Python 3.9 이상 표준 라이브러리만 사용합니다.

```sh
# 1. 현재 저장소의 구조와 최근 5커밋 변경 팩트를 요약합니다.
python3 plugins/ascii-atlas/skills/ascii-atlas/scripts/scan_repo.py . --exclude "tests/**" --commits 5

# 2. 예시 모델로 컨테이너 지도와 Server·Database 드릴다운을 렌더링합니다.
python3 plugins/ascii-atlas/skills/ascii-atlas/scripts/render_ascii.py \
  plugins/ascii-atlas/skills/ascii-atlas/examples/shelf.json --view containers
python3 plugins/ascii-atlas/skills/ascii-atlas/scripts/render_ascii.py \
  plugins/ascii-atlas/skills/ascii-atlas/examples/shelf.json --view drill --target server
python3 plugins/ascii-atlas/skills/ascii-atlas/scripts/render_ascii.py \
  plugins/ascii-atlas/skills/ascii-atlas/examples/shelf.json --view drill --target db

# 3. 문서 안의 모든 ASCII 다이어그램을 엄격 모드로 검증합니다.
python3 plugins/ascii-atlas/skills/ascii-atlas/scripts/verify_ascii.py --strict README.md plugins/ascii-atlas/
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
