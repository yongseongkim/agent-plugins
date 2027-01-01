# ASCII 시스템 구조도

코드베이스의 컴포넌트 구조, 런타임 호출 경계, 드릴다운, 상황별 사용자 플로우, 커밋·PR 변경 위치를 ASCII 다이어그램으로 스캔·렌더링·검증하는 플러그인입니다.
설계 배경과 참고 자료는 [Atlas 참고 문서](skills/ascii-system-components/references/atlas-reference.md)에 정리했습니다.

```text
  +----------+
  | Repo/Git |
  +----------+
      |  Repo/Git --read--> scan_repo.py
      v
+----------------------------------------------------+
| System: ascii-system-diagram                       |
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
  render_ascii.py : JSON 모델을 컨테이너·드릴다운·사용자 플로우·Diff ASCII로 렌더링
  verify_ascii.py : 상자 정렬·한글 2칸 폭·줄 폭(88칸)·화살표 범례·시크릿 검사
```

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [ascii-system-components 스킬](skills/ascii-system-components/SKILL.md) | 저장소 사실 스캔 → 의미 그룹핑 → 호출 경계 기준 컨테이너·드릴다운·Diff 렌더링 → 검증 절차 (`ascii-user-flow`와 상호 참조) |
| [ascii-user-flow 스킬](skills/ascii-user-flow/SKILL.md) | 사용자 시나리오·API 요청·비동기 큐·배치·웹훅의 단계별 호출 순서(`--view flow`)와 변경 영향 단계(`[CHANGED]`) 작성 절차 (`ascii-system-components`와 상호 참조) |
| [작성 가이드](skills/ascii-system-components/references/guide.md) | 문서별 배치 기준, 호출 경계 우선 원칙, 조용한 허브, 상황별 플로우, 변경 오버레이, 한글 2칸 폭 규칙 (`write-dev-docs`에도 벤더링) |
| [모델 스키마](skills/ascii-system-components/references/model-schema.md) | `render_ascii.py`가 읽는 JSON/JSONC 모델(`client`·외부 `datastore`·`flows`) 형식과 CLI 옵션 |
| [Atlas 참고 문서](skills/ascii-system-components/references/atlas-reference.md) | Robi Möller의 글과 `papapitufo/atlas`에서 참고한 시각화 원칙과 이 플러그인에서의 ASCII 적용 방식 |
| [shelf.json 예시](skills/ascii-system-components/examples/shelf.json) | 바로 실행해 볼 수 있는 도서 대여 서비스 예시 모델(컨테이너·테이블·플로우 포함) |
| [scan_repo.py](skills/ascii-system-components/scripts/scan_repo.py) | Python·JS/TS·Go·Java/Kotlin import, SQL·Prisma·Drizzle·JPA 테이블, 외부 호스트, 환경 변수 키, git diff 간선 변화 스캔 |
| [render_ascii.py](skills/ascii-system-components/scripts/render_ascii.py) | Level 1 컨테이너 지도(`containers`), 컨테이너·DB 드릴다운(`drill`), 상황별 실행 플로우(`flow`), 변경 오버레이(`diff`) 결정론적 렌더링 |
| [verify_ascii.py](skills/ascii-system-components/scripts/verify_ascii.py) | Markdown·텍스트·표준 입력의 ASCII 상자 정렬, 한글 2칸 폭, 줄 폭, 탭, 화살표 범례, 시크릿 노출 자동 검사 |

## 빠른 실행 예시

포함된 스크립트는 Python 3.9 이상 표준 라이브러리만 사용합니다.
아래 명령은 저장소 스캔, 예시 모델 렌더링(컨테이너·드릴다운·플로우), 문서 내 ASCII 다이어그램 엄격 검증을 순서대로 실행합니다.

```sh
# 1. 현재 저장소의 구조와 최근 5커밋 변경 팩트를 요약합니다.
python3 plugins/ascii-system-diagram/skills/ascii-system-components/scripts/scan_repo.py . \
  --exclude "tests/**" --commits 5

# 2. 예시 모델로 컨테이너 지도, 드릴다운, 상황별 플로우를 렌더링합니다.
python3 plugins/ascii-system-diagram/skills/ascii-system-components/scripts/render_ascii.py \
  plugins/ascii-system-diagram/skills/ascii-system-components/examples/shelf.json --view containers
python3 plugins/ascii-system-diagram/skills/ascii-system-components/scripts/render_ascii.py \
  plugins/ascii-system-diagram/skills/ascii-system-components/examples/shelf.json --view drill --target server
python3 plugins/ascii-system-diagram/skills/ascii-system-components/scripts/render_ascii.py \
  plugins/ascii-system-diagram/skills/ascii-system-components/examples/shelf.json --view flow --target borrow-book

# 3. 문서 안의 모든 ASCII 다이어그램을 엄격 모드로 검증합니다.
python3 plugins/ascii-system-diagram/skills/ascii-system-components/scripts/verify_ascii.py \
  --strict README.md plugins/ascii-system-diagram/
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
