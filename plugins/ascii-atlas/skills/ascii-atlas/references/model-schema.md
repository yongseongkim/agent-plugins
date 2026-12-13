# Atlas ASCII 모델 스키마 (`model.json`)

`scripts/render_ascii.py`는 JSON과 JSONC(`//`, `/* */` 주석 및 후행 쉼표 허용) 모델을 읽는다.
`papapitufo/atlas`의 `model.json` 개념(의미 트리 + `paths`/`detect`/`links`/`labels`/`quiet`/`tables`)을 ASCII 렌더링과 git 변경 오버레이에 맞춰 구성했다.

## 최상위 필드

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `name` | 예 | 시스템 이름 (1~3단어 권장) |
| `repo` | 아니오 | 모델 파일 기준 기본 저장소 경로 (`--repo`로 덮어쓸 수 있음) |
| `exclude` | 아니오 | 저장소 스캔에서 제외할 POSIX glob 목록 (`tests/**`, `**/*.test.ts` 등) |
| `root` | 예 | `kind: "world"` 최상위 노드와 계층 트리 |
| `links` | 아니오 | 정적 import로 드러나지 않는 명시적 연결(사용자, 웹훅, cron, HTTP, 순수 모델 간선) |
| `labels` | 아니오 | 저장소 파일 간 import 간선에 프로토콜 라벨을 붙이는 glob 규칙(먼저 일치하는 규칙 적용) |

## 노드 종류 (`kind`)

- `world`: 최상위 루트 캔버스
- `actor`: 시스템을 사용하는 사람·역할·외부 트리거
- `system`: 메인 저장소·애플리케이션 경계
- `container`: 시스템 안의 배포·실행 단위(`Website`, `Admin`, `Server`, `CLI`, `Worker`)
- `group`: 컨테이너 안의 기능 그룹(`children` 아래 기본값). `paths` glob 목록으로 파일을 소유하며 트리 순서대로 첫 번째 일치 규칙이 우선한다.
- `datastore`: DB·큐·스토리지. `"tables": true`를 지정하면 저장소의 SQL `CREATE TABLE`, Prisma `model`, Drizzle `pgTable`/`mysqlTable`/`sqliteTable`, JPA `@Entity`를 자동으로 수집한다. 저장소 없이 수동으로 테이블을 넣으려면 `"tables": [{"name": "books", "pk": ["id"], "columns": ["id", "title"], "fks": [["author_id", "authors"]]}]` 배열을 쓸 수 있다.
- `outside`: 외부 서비스 묶음 컨테이너
- `external`: 개별 외부 서비스·벤더. `detect` 객체로 실제 코드 참조를 탐지한다.

## 노드 속성

- `id`: 고유 식별자 (영문 소문자·하이픈 권장, `--target` 인자로 사용)
- `name`: 상자 안에 표시할 짧은 이름 (1~3단어, 정렬 안전을 위해 영어·코드 이름 권장)
- `summary`: 그림 아래 `Legend:`에 출력할 10단어 이내 한 줄 요약 (한국어 자유롭게 사용 가능)
- `paths`: 이 노드가 소유할 파일 POSIX glob 배열 (`**`, `*`, `?` 지원)
- `quiet`: `true`이면 모든 모듈이 참조하는 공용 허브로 취급해 화살표를 숨기고 하단 `Quiet:` 줄에만 표기한다.
- `detect`: `external` 노드에서 실제 코드 사용을 탐지하는 조건
  - `packages`: 외부 패키지 이름 glob 목록 (예: `["stripe", "@ai-sdk/*"]`)
  - `hosts`: 코드에서 검색할 외부 호스트 정규식 (예: `"api\\.stripe\\.com"`)
  - `text`: 코드 본문 정규식 (예: `"callout:MyCredential"`)
  - `label`: 탐지된 간선에 붙일 프로토콜 라벨 (기본 `"API"`)

## `links`와 `labels`

```jsonc
{
  "links": [
    { "from": "members", "to": "web", "label": "HTTPS" },
    { "from": "ext-stripe", "to": "server", "label": "webhook" },
    { "from": "ext-cron", "to": "app/api/reminders/route.ts", "label": "nightly" }
  ],
  "labels": [
    { "from": "app/**", "to": "lib/**", "contains": "use server", "label": "actions" },
    { "from": "app/**", "to": "lib/**", "label": "calls" },
    { "from": "**", "to": "db/**", "label": "SQL" }
  ]
}
```

- `links`의 `from`과 `to`에는 노드 `id`, 저장소 상대 경로, glob 패턴을 모두 쓸 수 있다.
- 순수 모델 모드(저장소 없이 변경 제안 그림을 그릴 때)에서는 `links` 항목에 `"delta": "NEW"` 또는 `"delta": "DEL"`을 직접 넣을 수 있다.

## CLI 실행 예시

```sh
# 순수 모델 모드 (저장소 없이 설계안 초안 렌더링)
python3 scripts/render_ascii.py examples/shelf.json --view containers

# 저장소 팩트 결합 + 진단 요약 출력
python3 scripts/render_ascii.py .atlas/model.json --repo . --view containers --summary

# 특정 컨테이너 또는 Datastore 드릴다운
python3 scripts/render_ascii.py .atlas/model.json --repo . --view drill --target server
python3 scripts/render_ascii.py .atlas/model.json --repo . --view drill --target db

# Git 변경 오버레이 (PR 범위 / 최근 N커밋 / 워킹 트리)
python3 scripts/render_ascii.py .atlas/model.json --repo . --view diff --git-range main..HEAD
python3 scripts/render_ascii.py .atlas/model.json --repo . --view diff --commits 5
python3 scripts/render_ascii.py .atlas/model.json --repo . --view diff --uncommitted

# 유니코드 상자 선, 폭 조절, 범례 생략
python3 scripts/render_ascii.py examples/shelf.json --unicode --max-width 80 --no-legend
```
