---
name: ascii-system-components
description: >-
  코드베이스와 시스템 컴포넌트 구조를 호출 경계·컨테이너·드릴다운·커밋 변경 지도의 ASCII 다이어그램으로 그릴 때 사용한다.
  README·AGENTS.md·CLAUDE.md·주석·PR 본문에 구조도를 넣거나, git 변경 범위를 시스템 지도 위에 겹쳐 보고,
  ASCII 다이어그램의 열 정렬·한글 2칸 폭·줄 폭·화살표 범례·시크릿 노출을 자동 검증할 때 호출한다.
---

# ASCII 시스템 컴포넌트 구조도 (`ascii-system-components`)

긴 텍스트 설명을 쏟아 내는 대신, 독자가 몇 초 안에 시스템의 뼈대와 변경 위치를 파악하도록 **컨테이너와 관계(Containers & Relationships)** 중심의 ASCII 구조도를 만든다.
세부 작성 기준은 [ASCII 구조도 가이드](references/guide.md), JSON 모델 형식은 [모델 스키마](references/model-schema.md), 영감을 준 외부 레퍼런스 정리는 [Atlas 참고 문서](references/atlas-reference.md)를 본다.

## 에이전트는 의미를 정하고 스크립트는 사실을 모은다

- `$SKILL`을 이 스킬의 절대 경로로 두고, 그림을 그리기 전에 저장소 사실을 먼저 수집한다.
  추측으로 상자나 화살표를 만들지 않고, 소스·설정·git 기록에서 확인한 이름과 연결만 사용한다.

```sh
# 1. 디렉터리 파일 수, 매니페스트, 외부 호스트, 환경 변수 키, DB 테이블, 모듈 import, git 변경을 스캔한다.
python3 "$SKILL/scripts/scan_repo.py" . --exclude "tests/**"
python3 "$SKILL/scripts/scan_repo.py" . --exclude "tests/**" --commits 5
```

- 디렉터리 트리를 그대로 옮기지 않고 **역할과 의미 단위**로 묶는다.
  `lib/`이나 `src/` 대신 `Loan rules`, `Billing`, `Notifications`처럼 하는 일이 드러나는 1~3단어 이름을 붙인다.
- 구조가 여러 컨테이너에 걸치거나 저장소 코드·git diff를 반영할 때는 임시 폴더(예: `/tmp/ascii-diagram/model.json`)나 프로젝트 모델 파일에 구조를 적고 `render_ascii.py`로 결정론적 렌더링을 수행한다.

```sh
# 2. Level 1 컨테이너 지도 렌더링 (--summary로 미배치 파일과 빈 그룹 경고 확인)
python3 "$SKILL/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view containers --summary

# 3. Level 2 특정 컨테이너 또는 DB 테이블 드릴다운
python3 "$SKILL/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view drill --target server

# 4. 상황별 실행 플로우 (핵심 유스케이스 호출 순서)
python3 "$SKILL/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view flow --target checkout

# 5. PR·커밋·워킹 트리 변경 오버레이 (변경 컨테이너 강조 + 자동 드릴다운)
python3 "$SKILL/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view diff --git-range main..HEAD
```

- `--summary` 출력에서 설명할 수 없는 미배치 파일(unplaced)이나 빈 그룹·미사용 외부 서비스 경고가 없을 때까지 모델을 다듬는다.
  모든 그룹과 연결되는 유틸리티(`shared`, `utils`, `common`, `logger`)는 `"quiet": true`로 표시해 화살표 엉킴을 막는다.
- 단일 선형 흐름(예: `앱 --HTTP--> ALB --> server`)처럼 상자 정렬이 필요 없는 1~4줄 그림은 JSON 모델 없이 직접 작성해도 된다.

## 한 그림에 한 계층만 담는다

- `ascii-user-flow` 스킬과 역할을 나눠 문서를 구성한다.
  - **이 스킬 (`ascii-system-components`)**: 시스템의 정적 구조, 런타임 호출 경계, 컨테이너 내부 드릴다운, 커밋·PR 변경 위치를 그린다.
  - **형제 스킬 (`ascii-user-flow`)**: 특정 사용자 시나리오, 비동기 큐·배치, 웹훅이 어떤 순서로 컴포넌트를 호출하는지 단계별 플로우(`--view flow`)를 그린다.
  - 전체 구조도를 그린 뒤 "실제로 요청·결제·웹훅이 어떤 순서로 흐르는가"를 설명해야 하면 **`ascii-user-flow` 스킬을 호출**해 같은 `model.json`의 `"flows"`로 시나리오 플로우를 보완한다.
- **호출 경계(런타임)를 기준으로 계층을 나눈다.**
  - **상단 (`actor` · `client`)**: 시스템을 호출하는 사용자·모바일 앱·브라우저 SPA·CLI. 프런트엔드 코드가 같은 모노레포에 있더라도 별도 프로세스(브라우저)에서 HTTP/REST로 백엔드를 부르면 상단 `client` 계층으로 둔다(`paths`를 유지하면 diff 배지도 함께 표시된다).
  - **중앙 (`system` 안의 `container`)**: 실제 배포·실행되는 애플리케이션 프로세스와 핵심 모듈 3~8개.
  - **하단 (`datastore` · `outside`/`external`)**: 애플리케이션 프로세스 바깥에서 네트워크로 통신하는 관리형 DB·캐시·큐(`RDS`, `DynamoDB`, `Redis`, `SQS`)와 외부 SaaS·API.
    임베디드 저장소이거나 저장소 소유 구조를 표현할 때만 `datastore`를 `system` 안에 둔다.
- **Level 1 (컨테이너 지도)**: `Actors/Clients -> System(Containers) -> Datastores & Outside Services` 순으로 서비스 호출 경계와 프로토콜을 보여 준다.
  3개 이상 내부 컨테이너가 공통으로 붙는 DB·큐 같은 인프라는 시스템 경계(`System --JPA/Tx--> Primary DB`)로 묶어 하단 게이트웨이 노이즈를 줄인다.
- **Level 2 (드릴다운)**: 특정 컨테이너 내부의 기능 그룹 3~8개나 Datastore의 테이블·FK를 보여 주고, 바깥과의 연결은 입출력 게이트웨이로 묶어 표시한다.
- **상황별 플로우 (Flow)**: 핵심 유스케이스의 호출 순서를 보여 줄 때는 `ascii-user-flow` 스킬을 호출해 `--view flow`로 작성한다.
- **변경 오버레이 (Diff)**: PR이나 여러 커밋에 걸친 작업을 리뷰·설명할 때 `--view diff`로 변경이 시스템 어디에 놓이는지(`~ +A -D (N files)`)와 추가·삭제된 간선(`[NEW]`, `[DEL]`)을 함께 보여 준다.
- 문서별 배치 원칙을 지킨다.
  - `README.md`: 프로젝트 소개 아래에 `ascii-system-components`로 Level 1 컨테이너 지도를 두고, 핵심 유스케이스 호출 순서가 중요하면 `ascii-user-flow`로 대표 플로우 1~3개를 이어서 둔다.
  - `AGENTS.md` · `CLAUDE.md`: 작업별로 진입점을 찾기 위한 컨테이너·그룹 지도나 README 그림 링크를 둔다.
  - 코드 주석: 코드만 읽어서는 드러나지 않는 프로세스 경계, 비동기 순서, 불변 제약만 작은 흐름도로 적는다.
  - PR·리뷰 요약: 변경 범위(`--git-range`, `--commits`, `--uncommitted`)를 겹친 Diff 지도와 영향받은 시나리오 플로우(`[CHANGED]`)를 둔다.
- 같은 그림을 여러 문서에 복사하지 않고 한 곳에 둔 뒤 다른 문서에서는 링크한다.

## 한글 폭과 정렬·보안 규칙을 기계로 검증한다

- **정렬된 상자 안에는 코드 이름과 영어만 쓰고, 한글 설명은 그림 아래 `Legend:`에 둔다.**
  한글은 고정폭 글꼴에서 2칸으로 그려져 상자 우측 변(`|`)이나 세로선과 열이 어긋나기 쉽다.
  다른 줄과 열을 맞추지 않는 한 줄 흐름(`앱 --HTTP--> ALB --> server`)에는 한글을 써도 된다.
- 줄 폭은 88칸 이하로 유지하고 탭 문자를 쓰지 않는다.
- 모든 화살표에는 `--HTTPS-->`, `--SQL-->`, `--webhook-->`처럼 통신 수단·동작 라벨을 붙이거나 그림 바로 아래에 범례를 남긴다.
- 실제 API 키, 토큰, 비밀번호, 인증 정보가 포함된 URL은 그림에 넣지 않고 환경 변수 키 이름만 표기한다.
- **문서나 코드에 ASCII 그림을 넣거나 고친 뒤에는 반드시 `verify_ascii.py --strict`로 검증한다.**

```sh
python3 "$SKILL/scripts/verify_ascii.py" --strict README.md AGENTS.md
python3 "$SKILL/scripts/verify_ascii.py" --strict --stdin < /tmp/ascii-diagram/diagram.txt
```

- 오류가 나오면 문장을 덧붙여 타협하지 말고 상자 폭·라벨·계층 분리를 고쳐 통과시킨다.
- 샘플 실행과 스키마 확인은 [examples/shelf.json](examples/shelf.json)과 [references/model-schema.md](references/model-schema.md)를 본다.
