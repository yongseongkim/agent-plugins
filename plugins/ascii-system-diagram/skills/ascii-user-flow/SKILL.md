---
name: ascii-user-flow
description: >-
  특정 사용자 시나리오, API 요청, 비동기 큐·배치·웹훅이 어떤 순서로 컴포넌트를 호출하는지
  단계별 ASCII 플로우로 그릴 때 사용한다. README·설계 문서·온보딩 문서·PR 설명에서
  핵심 유스케이스의 호출 흐름과 변경 영향 단계([CHANGED])를 명확히 보여 줄 때 호출한다.
---

# 상황별 사용자·서비스 호출 플로우 (`ascii-user-flow`)

정적 구조도만으로는 "특정 상황에서 어떤 컴포넌트가 어떤 순서로 호출되는가"가 드러나지 않는다.
이 스킬은 핵심 유스케이스 하나씩을 떼어 내어 참여 컴포넌트, 호출 순서, 통신 프로토콜, 업무 의미를 번호 붙은 ASCII 플로우로 정리한다.

## `ascii-system-components`와 함께 문서를 구성한다

- 두 스킬은 역할을 나눠 서로 호출한다.
  - **전체 구조·호출 경계·드릴다운**: `ascii-system-components` 스킬 (`--view containers`, `--view drill`, `--view diff`)
  - **상황별 호출 순서·사용자 시나리오**: 이 스킬 `ascii-user-flow` (`--view flow`)
- 문서에 시스템 전체 경계 그림이 아직 없거나 플로우에 등장하는 컴포넌트의 소속을 먼저 잡아야 하면 **`ascii-system-components` 스킬을 먼저 호출**해 Level 1 컨테이너 지도와 `model.json`을 만든다.
- 반대로 `ascii-system-components`로 전체 지도를 그린 뒤 DB·큐·외부 API 호출이 여러 서비스에 겹쳐 동작 순서가 흐려 보이면 이 스킬로 핵심 시나리오 2~4개의 플로우를 이어서 추가한다.
- 플로우의 특정 단계 내부 모듈을 더 파고들어야 하면 해당 컨테이너 ID로 `ascii-system-components`의 `--view drill`을 호출한다.

## 실제 코드에서 호출 순서를 확인해 시나리오를 고른다

- 한 문서에 모든 경로를 나열하지 않고, 시스템을 이해하는 데 가장 중요한 시나리오 2~4개만 고른다.
  - **핵심 사용자 경로(Happy Path)**: 가장 자주 쓰이는 요청의 시작부터 응답까지
  - **비동기·배치·웹훅 경로**: 큐(SQS/Kafka), 크론잡, 외부 결제·알림 웹훅처럼 코드만 따라가면 흐름이 끊기는 경계
  - **변경 영향 경로**: PR·커밋 리뷰에서 이번 변경이 건드린 실제 실행 시나리오
- 컨트롤러, gRPC 서비스, 큐 프로듀서/컨슈머, 크론잡, 웹훅 핸들러 코드를 직접 읽어 실제 호출 순서와 프로토콜(`HTTPS`, `gRPC`, `REST`, `SQS`, `poll`, `webhook`, `JPA/Tx`)을 확인한다.
  확인하지 않은 호출이나 추측 단계는 넣지 않는다.
- 단계가 5개를 넘거나 동기 요청과 비동기 처리가 섞이면 `phase`로 구간을 나눈다.
  예: `[1. 호출 접수]`, `[2. 비동기 배차 매칭]`, `[3. 입금 완료 웹훅 정산]`
- 각 단계의 `note`는 10단어 이내로 "무엇이 달라지거나 결정되는지" 업무 결과 중심으로 쓴다.

## 같은 `model.json`으로 렌더링하고 검증한다

- 이 스킬은 같은 플러그인 안의 `ascii-system-components` 스크립트를 공유한다.
  `$SKILL`을 이 스킬의 절대 경로로 두고 `../ascii-system-components/scripts/` 경로를 사용한다.
- `model.json`의 `"flows"` 배열에 시나리오를 정의한다.
  `from`과 `to`에는 `root`에 정의한 노드 ID(`apps`, `api-main`, `svc-dispatcher`, `db`, `ext-pg` 등)를 그대로 써서 구조도와 이름을 일치시킨다.
  큐 소비(pull)처럼 화살표가 왼쪽으로 향해야 자연스러우면 `"arrow": "left"`를 지정한다(`Dispatcher <--poll-- AWS SQS`).

```sh
# 1. 특정 유스케이스 플로우 렌더링
python3 "$SKILL/../ascii-system-components/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view flow --target ride-dispatch

# 2. 모델에 정의한 모든 플로우 일괄 렌더링
python3 "$SKILL/../ascii-system-components/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view flow

# 3. PR·커밋 범위를 겹쳐 변경된 모듈을 지나는 단계에 [CHANGED] 자동 표시
python3 "$SKILL/../ascii-system-components/scripts/render_ascii.py" /tmp/ascii-diagram/model.json \
  --repo . --view flow --target penalty-va --git-range main..HEAD
```

- 단일 플로우는 48줄 이하, 모든 줄은 88칸 이하로 유지한다.
  단계가 12개를 넘으면 두 시나리오로 분리하거나 중간 내부 호출을 상위 컨테이너 단위로 묶는다.
- 참여자 상자 안에는 코드 이름·영어만 두고, 페이즈 제목과 단계 설명(`: ...`)에 한국어를 쓴다.
- **문서나 PR에 넣기 전에 반드시 `verify_ascii.py --strict`로 검증한다.**

```sh
python3 "$SKILL/../ascii-system-components/scripts/verify_ascii.py" --strict README.md docs/
```

- 상세 작성 기준과 스키마는 [ASCII 구조도 가이드](../ascii-system-components/references/guide.md)와 [모델 스키마](../ascii-system-components/references/model-schema.md)를 참고한다.
