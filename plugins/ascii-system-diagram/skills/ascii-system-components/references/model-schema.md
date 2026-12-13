# 시스템 구조 모델 스키마 (`model.json`)

`scripts/render_ascii.py`는 JSON과 JSONC(`//`, `/* */` 주석 및 후행 쉼표 허용) 모델을 읽는다.
의미 트리(`root`)와 팩트 연결 규칙(`paths`, `detect`, `links`, `labels`, `quiet`, `tables`, `flows`)을 선언하면 컨테이너 지도·드릴다운·사용자 플로우·git 변경 오버레이를 결정론적으로 렌더링한다.
모델 설계 배경은 [Atlas 참고 문서](atlas-reference.md)를 본다.

## 최상위 필드

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `name` | 예 | 시스템 이름 (1~3단어 권장) |
| `repo` | 아니요 | 모델 파일 기준 기본 저장소 경로 (`--repo`로 덮어쓸 수 있음) |
| `exclude` | 아니요 | 저장소 스캔에서 제외할 POSIX glob 목록 (`tests/**`, `**/*.test.ts` 등) |
| `root` | 예 | `kind: "world"` 최상위 노드와 계층 트리 |
| `links` | 아니요 | 정적 import로 드러나지 않는 명시적 연결(사용자, 웹훅, cron, HTTP, 순수 모델 간선) |
| `labels` | 아니요 | 저장소 파일 간 import 간선에 프로토콜 라벨을 붙이는 glob 규칙(먼저 일치하는 규칙 적용) |
| `flows` | 아니요 | 상황별 실행 플로우 목록 (`--view flow`에서 렌더링) |

## 노드 종류 (`kind`)

- `world`: 최상위 루트 캔버스
- `actor`: 시스템을 사용하는 사람·역할·외부 트리거 (상단 호출 계층)
- `client`: 백엔드를 네트워크로 호출하는 모바일 앱·브라우저 SPA·CLI (상단 호출 계층).
  같은 모노레포에 코드가 있어도 `paths`를 지정해 두면 변경 오버레이에서 diff 배지를 표시한다.
- `system`: 실제 배포·실행되는 메인 백엔드·애플리케이션 경계
- `container`: 시스템 안의 배포·실행 단위(`Core API`, `Dispatcher`, `Billing`, `Worker`)
- `group`: 컨테이너 안의 기능 그룹(`children` 아래 기본값).
  `paths` glob 목록으로 파일을 소유하며 트리 순서대로 첫 번째 일치 규칙이 우선한다.
- `datastore`: DB·캐시·스토리지.
  `world` 직속이나 `outside` 아래에 두면 애플리케이션 바깥 하단 인프라 계층에 배치되고(관리형 RDS·DynamoDB·Redis 권장), `system` 아래에 두면 시스템 내부 하단에 배치된다(임베디드 저장소).
  `"tables": true`를 지정하면 저장소의 SQL `CREATE TABLE`, Prisma `model`, Drizzle `pgTable`/`mysqlTable`/`sqliteTable`, JPA `@Entity`를 자동으로 수집한다.
  저장소 없이 수동으로 테이블을 넣으려면 `"tables": [{"name": "books", "pk": ["id"], "columns": ["id", "title"], "fks": [["author_id", "authors"]]}]` 배열을 쓸 수 있다.
- `outside`: 외부 서비스·인프라 묶음 컨테이너
- `external`: 개별 외부 서비스·벤더.
  `detect` 객체로 실제 코드 참조를 탐지한다.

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

`links`의 `from`과 `to`에는 노드 `id`, 저장소 상대 경로, glob 패턴을 모두 쓸 수 있다.
순수 모델 모드(저장소 없이 변경 제안 그림을 그릴 때)에서는 `links` 항목에 `"delta": "NEW"` 또는 `"delta": "DEL"`을 직접 넣을 수 있다.
아래 예시는 명시적 연결(`links`)과 import 간선 라벨 규칙(`labels`)을 함께 선언하는 방식이다.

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

## `flows` (상황별 플로우)

각 단계는 `from`, `to`(모델 노드 `id` 또는 직접 라벨), `label`, `note`, `phase`(선택), `arrow`(`"right"` 기본 / `"left"` / `"both"`), `changed`(선택) 필드를 받는다.
아래 예시는 도서 대여 요청과 비동기 알림 단계를 `flows` 배열에 선언하는 방식이다.

```jsonc
{
  "flows": [
    {
      "id": "borrow-book",
      "name": "Borrow Book",
      "summary": "도서 대여 요청부터 알림 발송까지",
      "steps": [
        { "phase": "1. 요청 접수", "from": "members", "to": "web", "label": "HTTPS", "note": "대여 요청" },
        { "from": "web", "to": "srv-loans", "label": "actions", "note": "대여 한도 확인" },
        { "from": "srv-loans", "to": "db", "label": "SQL", "note": "대출 기록 저장" },
        { "phase": "2. 비동기 알림", "from": "srv-notify", "to": "ext-email", "label": "API", "note": "안내 메일 발송" }
      ]
    }
  ]
}
```

## CLI 실행 예시

아래 명령으로 순수 모델 초안, 저장소 결합 지도, 드릴다운, 상황별 플로우, 변경 오버레이를 렌더링한다.

```sh
# 순수 모델 모드 (저장소 없이 설계안 초안 렌더링)
python3 scripts/render_ascii.py examples/shelf.json --view containers

# 저장소 팩트 결합 + 진단 요약 출력 (3개 이상 컨테이너 공통 외부 간선은 시스템 경계로 자동 번들링)
python3 scripts/render_ascii.py model.json --repo . --view containers --summary

# 특정 컨테이너 또는 Datastore 드릴다운
python3 scripts/render_ascii.py model.json --repo . --view drill --target server
python3 scripts/render_ascii.py model.json --repo . --view drill --target db

# 상황별 실행 플로우 (특정 ID 또는 전체, --git-range와 함께 쓰면 [CHANGED] 자동 표시)
python3 scripts/render_ascii.py examples/shelf.json --view flow --target borrow-book
python3 scripts/render_ascii.py model.json --repo . --view flow --git-range main..HEAD

# Git 변경 오버레이 (PR 범위 / 최근 N커밋 / 워킹 트리)
python3 scripts/render_ascii.py model.json --repo . --view diff --git-range main..HEAD
python3 scripts/render_ascii.py model.json --repo . --view diff --commits 5
python3 scripts/render_ascii.py model.json --repo . --view diff --uncommitted

# 유니코드 상자 선, 폭 조절, 범례 생략, 외부 간선 개별 펼치기
python3 scripts/render_ascii.py examples/shelf.json --unicode --max-width 80 --no-legend --no-bundle-external
```
