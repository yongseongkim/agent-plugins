# 엔지니어링 원칙

데이터 모델링과 컴포넌트 경계 설계, 경계 기반 TDD, 근본 원인 디버깅, 변경 순서, 실행·수치 검증, 변경 리뷰와 위험 점검, 하네스 구조화 기준을 작업 단계별 스킬 7개로 묶은 플러그인입니다.
설계할 때나 TDD로 비즈니스 로직을 구현할 때처럼 필요한 시점의 스킬만 골라 적용할 수 있습니다.

```text
design-structure (데이터 모델 · 데이터 흐름 · 컴포넌트 역할/경계 · 제1원리 재설계)
  --> tdd (공개 시그니처와 SPEC 불변식 기준 실패 테스트 먼저 작성)
    --> debug-root-cause (재현 · 근본 원인 추적 · 2회 실패 시 전제 검증)
      --> sequence-and-simplify (추가 전 제거 · 호환 계층 금지 · 인지 부담 축소 · 단위 검증 · 멱등성 · 도구화)
        --> verify-and-measure (실제 산출물 실행 증명 · 수치 편차·병목 확인·교란 배제)
          --> review-changes (REVIEW.md 맥락 · 위험 등급 · 의도/필요성/설계 · blast radius · 도메인 테스트)
            --> harness-discipline (컨텍스트 보호 · 반복 교정을 타입·린트·스크립트로 고정)
```

화살표(`-->`)는 설계부터 하네스 정리까지의 작업 순서입니다.

## 포함된 스킬

| 스킬 | 다루는 작업 | 반영한 `pstack` 항목 |
| --- | --- | --- |
| [design-structure](skills/design-structure/SKILL.md) | 스펙 작성, 데이터 모델링, 런타임 호출 경계·흐름 선행 확인, ASCII 2안 비교, 제1원리 재설계 (`ascii-system-diagram` 연계) | `foundational-thinking`, `model-the-domain`, `architect`, `boundary-discipline`, `redesign-from-first-principles`, `exhaust-the-design-space` |
| [tdd](skills/tdd/SKILL.md) | 확정된 데이터·컴포넌트 공개 계약 기준 실패 테스트 먼저 작성, 버그 회귀 테스트 | `tdd`, `test-behavior-not-implementation` |
| [debug-root-cause](skills/debug-root-cause/SKILL.md) | 버그 수정, 테스트·빌드·런타임 실패 원인 추적, 반복 실패 시 전제 검증 | `fix-root-causes`, `attack-the-premise`, `bug-fix` |
| [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md) | 기능 추가, 리팩터링, 마이그레이션, 상태 변경·배치, 커밋·PR 순서, 반복 작업 도구화 | `subtract-before-you-add`, `migrate-callers-then-delete-legacy-apis`, `outcome-oriented-execution`, `minimize-reader-load`, `sequence-verifiable-units`, `make-operations-idempotent`, `build-the-lever` |
| [verify-and-measure](skills/verify-and-measure/SKILL.md) | 완료 전 실행 증명, 벤치마크·성능·평가 수치 검증 | `prove-it-works`, `explain-the-number` |
| [review-changes](skills/review-changes/SKILL.md) | 로컬 변경·브랜치·PR 리뷰, 위험 등급 분류, 의도·필요성·설계·blast radius·도메인 테스트 점검, `REVIEW.md` 참조 (`ascii-system-diagram` 연계) | `blast-radius` ([리뷰가 병목이다](../../docs/videos/OuiJiD18ndU-review-is-the-bottleneck.md), [AI 코드 리뷰 에이전트](../../docs/videos/Be5b6D1IoLI-ai-code-review-agent.md) 참고) |
| [harness-discipline](skills/harness-discipline/SKILL.md) | 대량 탐색·출력 컨텍스트 관리, 반복 교정을 타입·린트·스크립트로 고정 | `guard-the-context-window`, `encode-lessons-in-structure` |

[플러그인 설치](../README.md#플러그인으로-설치할-때) · [Lauren Tan 강연 정리](../../docs/videos/O_zcc6Xl12g-all-code-is-slop-except-mine.md) · [pstack 분석 영상 정리](../../docs/videos/u2oDdU6z4Bw-pstack-deep-dive.md) · [리뷰가 병목이다 정리](../../docs/videos/OuiJiD18ndU-review-is-the-bottleneck.md) · [AI 코드 리뷰 에이전트 정리](../../docs/videos/Be5b6D1IoLI-ai-code-review-agent.md)

## 참고한 `pstack` 전체 목록과 반영 현황

스킬이나 원칙을 추가로 도입할 때 찾아보기 위한 참고 목록입니다.
[cursor/plugins/pstack](https://github.com/cursor/plugins/tree/main/pstack)의 `main` 브랜치(2026-12-02 확인)를 기준으로 작성했으며, 현재 이 플러그인에 반영한 23개 항목만 체크했습니다.

- 루트 문서: [pstack README](https://github.com/cursor/plugins/blob/main/pstack/README.md) · [가이드 문서](https://github.com/cursor/plugins/blob/main/pstack/docs/guide/README.md) · [Claude Code 어댑터](https://github.com/cursor/plugins/blob/main/pstack/docs/harness/claude-code.md) · [Benny 자동화 팩](https://github.com/cursor/plugins/blob/main/pstack/automations/benny/README.md)

### 작업 스킬 35개 (`pstack/skills/<name>/SKILL.md`)

#### 검증 · 안전 · 측정 (8개)
- [ ] [`create-verification-skill`](https://github.com/cursor/plugins/blob/main/pstack/skills/create-verification-skill/SKILL.md): 프로젝트 로컬 검증 스킬(`SKILL.md`, `features/` 기능 지도, 드라이버 CLI)을 생성해 앱 동작을 스크립트로 증명
- [ ] [`maintain-verification-skill`](https://github.com/cursor/plugins/blob/main/pstack/skills/maintain-verification-skill/SKILL.md): 앱 변화로 어긋난 로컬 검증 스킬과 기능 지도를 최신 상태로 동기화
- [ ] [`create-formal-verification-skill`](https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md): 일반 테스트로 잡기 어려운 경쟁 조건·재시도·상태 머신·파서 등을 정형 검증(TLA+/Lean 등)하고 재검사 스킬 생성
- [ ] [`maintain-formal-verification-skill`](https://github.com/cursor/plugins/blob/main/pstack/skills/maintain-formal-verification-skill/SKILL.md): 코드 변경에 맞춰 정형 검증 모델·하네스·속성을 갱신하고 실패가 모델 불일치(drift)인지 코드 버그인지 구분
- [ ] [`statechart`](https://github.com/cursor/plugins/blob/main/pstack/skills/statechart/SKILL.md): TLA+ 모델이나 Lean 4 증명을 검사해 Mermaid 상태도로 그리고 규칙 위반·미증명 구간과 최단 경로를 표시
- [x] [`blast-radius`](https://github.com/cursor/plugins/blob/main/pstack/skills/blast-radius/SKILL.md) → [review-changes](skills/review-changes/SKILL.md): 작아 보이는 변경이 diff 바깥에서 깨뜨릴 수 있는 지점을 찾고, 안전 근거 1건을 실제 코드 실행으로 증명
- [ ] [`benchmark-checklist`](https://github.com/cursor/plugins/blob/main/pstack/skills/benchmark-checklist/SKILL.md): 벤치마크·속도 향상·회귀 수치를 보고하거나 판단하기 전에 병목 요인(limiter)·튜닝·오차·반복 실행·전체 실행 경로(end-to-end) 관련성을 점검
- [x] [`tdd`](https://github.com/cursor/plugins/blob/main/pstack/skills/tdd/SKILL.md) → [tdd](skills/tdd/SKILL.md): 로컬 테스트 실행 비용이 작은 버그 수정과 경계 구현에서 실패하는 테스트를 먼저 작성한 뒤 구현

#### 코드 이해 · 설계 · 리뷰 (9개)
- [ ] [`how`](https://github.com/cursor/plugins/blob/main/pstack/skills/how/SKILL.md): 대상 서브시스템의 실제 동작과 흐름을 읽기 전용으로 정리·설명
- [ ] [`why`](https://github.com/cursor/plugins/blob/main/pstack/skills/why/SKILL.md): 코드가 아니라 커밋·PR 논의 등 기록을 추적해 왜 그렇게 만들어졌는지 근거와 추론을 구분해 답변
- [ ] [`teach`](https://github.com/cursor/plugins/blob/main/pstack/skills/teach/SKILL.md): `how`와 `why`를 합쳐 다이어그램 단계별로 변경 사항이나 서브시스템을 이해하기 쉽게 설명
- [ ] [`recall`](https://github.com/cursor/plugins/blob/main/pstack/skills/recall/SKILL.md): 최근 대화 기록과 공유 기록에서 특정 주제의 현재 맥락을 짧게 복원
- [x] [`architect`](https://github.com/cursor/plugins/blob/main/pstack/skills/architect/SKILL.md) → [design-structure](skills/design-structure/SKILL.md): 함수 경계를 넘는 코드를 쓰기 전에 호출 방식, 타입, 모듈 형태를 먼저 설계
- [ ] [`interrogate`](https://github.com/cursor/plugins/blob/main/pstack/skills/interrogate/SKILL.md): 서로 다른 모델 패널이 diff를 깨 보려 시도하고, 실제 실행으로 증명된 결함만 남김
- [ ] [`arena`](https://github.com/cursor/plugins/blob/main/pstack/skills/arena/SKILL.md): 같은 과제에 후보 N개를 병렬 시도한 뒤 가장 나은 후보를 기준으로 다른 후보의 장점을 반영
- [ ] [`swarm`](https://github.com/cursor/plugins/blob/main/pstack/skills/swarm/SKILL.md): N개 워커를 서로 다른 조각이나 경쟁 작업에 병렬 배치하고 하나의 보고서로 취합
- [ ] [`figure-it-out`](https://github.com/cursor/plugins/blob/main/pstack/skills/figure-it-out/SKILL.md): 번들 플레이북 중 맞는 것이 없을 때 해당 작업용으로 감사 가능한 임시 플레이북 설계

#### 메타 · 하네스 운영 (6개)
- [ ] [`poteto-mode`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/SKILL.md): 단순 편집을 넘는 작업의 메인 진입점으로, 플레이북 매칭·할 일 원문 복사·스킬 라우팅·답변 규칙 적용
- [ ] [`setup-pstack`](https://github.com/cursor/plugins/blob/main/pstack/skills/setup-pstack/SKILL.md): 사용 가능한 모델을 감지해 역할별 모델과 추론 예산을 규칙 파일(`pstack-models.md`)에 저장
- [ ] [`poteto-help`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-help/SKILL.md): 현재 상황에 맞는 스킬·플레이북·원칙을 안내하고 바로 입력할 프롬프트 제시
- [ ] [`automate-me`](https://github.com/cursor/plugins/blob/main/pstack/skills/automate-me/SKILL.md): 최근 대화 기록에서 실제 작업 방식을 추출해 개인 맞춤형 `<이름>-mode` 스킬 초안 생성
- [ ] [`correct`](https://github.com/cursor/plugins/blob/main/pstack/skills/correct/SKILL.md): 반복 교정한 실수를 찾아 아키텍처 → 타입/린트/CI → 테스트 → 문서 순으로 우회하기 어려운 계층에서 막고 대응표 유지
- [ ] [`reflect`](https://github.com/cursor/plugins/blob/main/pstack/skills/reflect/SKILL.md): 긴 작업이 끝난 뒤 배운 레시피를 스킬 수정으로 반영

#### 글쓰기 · 프롬프트 · 코드 위생 · 비동기 운영 (12개)
- [ ] [`show-me-your-work`](https://github.com/cursor/plugins/blob/main/pstack/skills/show-me-your-work/SKILL.md): 리뷰 가능한 결정 이력을 커밋 가능한 `.tsv` 파일로 기록
- [ ] [`ketchup`](https://github.com/cursor/plugins/blob/main/pstack/skills/ketchup/SKILL.md): 마지막 메시지 이후 바뀐 내용을 평이한 말·작은 시각 자료로 정리하고 사람 결정 대기 항목을 나열
- [ ] [`ketchup-video`](https://github.com/cursor/plugins/blob/main/pstack/skills/ketchup-video/SKILL.md): `/ketchup` 요약을 자막 달린 짧은 슬라이드 영상으로 만들고 결정 대기 항목을 아래 텍스트로 제공
- [ ] [`no-comments`](https://github.com/cursor/plugins/blob/main/pstack/skills/no-comments/SKILL.md): 리뷰 전 불필요한 주석을 걷어 내기 위해 `Comment Sicko`를 호출하고, 주석이 주장하던 제약을 코드나 린트 규칙으로 강제할 방법 제안
- [ ] [`typescript-best-practices`](https://github.com/cursor/plugins/blob/main/pstack/skills/typescript-best-practices/SKILL.md): TypeScript 읽기·편집 시 `type-system-discipline` 원칙을 구체 문법 패턴으로 적용
- [ ] [`unslop`](https://github.com/cursor/plugins/blob/main/pstack/skills/unslop/SKILL.md): AI 특유의 문체 흔적과 군더더기를 제거해 글 다듬기
- [ ] [`technical-writing`](https://github.com/cursor/plugins/blob/main/pstack/skills/technical-writing/SKILL.md): Diátaxis·Google 개발자 스타일·STE·Global English 기준을 적용해 문서·RFC·README·PR·커밋 메시지 작성
- [ ] [`sharpen`](https://github.com/cursor/plugins/blob/main/pstack/skills/sharpen/SKILL.md): 작업 실행 전에 프롬프트를 더 길게가 아니라 더 깊게(전문가 관점·재료·도구·외부 검증 기준 포함) 재작성
- [ ] [`reframe`](https://github.com/cursor/plugins/blob/main/pstack/skills/reframe/SKILL.md): 만들기 전에 대상을 명확히 부르기 어려울 때 전문 용어 8~12개와 인접 분야 개념을 찾아 설명을 재구성
- [ ] [`in-your-own-words`](https://github.com/cursor/plugins/blob/main/pstack/skills/in-your-own-words/SKILL.md): 작업 시작 전에 에이전트가 목표와 문제를 자기 말로 되짚어 확인
- [ ] [`bro`](https://github.com/cursor/plugins/blob/main/pstack/skills/bro/SKILL.md): 전문 용어를 빼고 평이한 사람 말로 직전 답변을 다시 설명
- [ ] [`make-bot-ui`](https://github.com/cursor/plugins/blob/main/pstack/skills/make-bot-ui/SKILL.md): 웹훅으로 Grok Bot을 깨우는 페이지·대시보드 구성(sender-key 핸드오프·Tailscale 포함)

### 엔지니어링 원칙 24개 (`pstack/skills/principle-*/SKILL.md`)

#### Core — 사고 · 문제 정의 · 단순화 (10개)
- [ ] [`principle-laziness-protocol`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-laziness-protocol/SKILL.md): 삭제와 문제를 해결하는 최소 변경을 우선
- [x] [`principle-foundational-thinking`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-foundational-thinking/SKILL.md) → [design-structure](skills/design-structure/SKILL.md): 로직 작성 전에 핵심 타입·자료구조·동시 주체 간 공유 상태를 먼저 바로잡기
- [x] [`principle-redesign-from-first-principles`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-redesign-from-first-principles/SKILL.md) → [design-structure](skills/design-structure/SKILL.md): 기존 구조에 덧붙이지 말고 처음부터 그 요구사항이 기본 전제였던 것처럼 재설계
- [x] [`principle-attack-the-premise`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-attack-the-premise/SKILL.md) → [debug-root-cause](skills/debug-root-cause/SKILL.md): 같은 전제를 공유한 수정이 같은 게이트에서 2회 이상 실패하면 전제를 적고 직접 검증
- [x] [`principle-subtract-before-you-add`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-subtract-before-you-add/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 죽은 코드·중복 검증기·stub 참조를 먼저 제거한 뒤 단순해진 기반 위에 구축
- [x] [`principle-minimize-reader-load`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-minimize-reader-load/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 질문과 답 사이 계층과 숨은 상태를 줄이고, 1회 호출 래퍼 제거 및 가변 범위 축소
- [x] [`principle-outcome-oriented-execution`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-outcome-oriented-execution/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 전면 재작성·마이그레이션 시 임시 호환 코드로 중간 상태를 유지하지 말고 목표 아키텍처로 수렴
- [ ] [`principle-experience-first`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-experience-first/SKILL.md): 구현 편의보다 사용자 경험을 우선하고, 거친 기능 여러 개보다 완성도 높은 적은 기능을 출시
- [x] [`principle-exhaust-the-design-space`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-exhaust-the-design-space/SKILL.md) → [design-structure](skills/design-structure/SKILL.md): 확정하기 전에 서로 다른 프로토타입 2~3개를 나란히 비교
- [x] [`principle-build-the-lever`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-build-the-lever/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 손으로 반복 작업하는 대신 재실행해 검증할 수 있는 도구(codemod·스크립트·생성기·스킬)를 제작

#### Architecture — 아키텍처 · 타입 · 상태 규율 (6개)
- [x] [`principle-model-the-domain`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-model-the-domain/SKILL.md) → [design-structure](skills/design-structure/SKILL.md): 흩어진 조건문 대신 데이터 구조로 도메인 규칙을 표현
- [x] [`principle-boundary-discipline`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-boundary-discipline/SKILL.md) → [design-structure](skills/design-structure/SKILL.md): 방어 검사는 시스템 경계(CLI·설정·네트워크·외부 API)에 모으고 내부 타입은 신뢰하며 비즈니스 로직은 순수 함수로 유지
- [ ] [`principle-type-system-discipline`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-type-system-discipline/SKILL.md): 불가능한 상태를 표현할 수 없게 만들고, 의미 원시 타입 브랜딩·경계 파싱·분기 완전성·단일 스키마 파생 적용
- [x] [`principle-make-operations-idempotent`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-make-operations-idempotent/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 부분 실행 이력과 무관하게 재실행 시 같은 최종 상태로 수렴하게 설계
- [x] [`principle-migrate-callers-then-delete-legacy-apis`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-migrate-callers-then-delete-legacy-apis/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 호환 계층을 남기지 않고 같은 작업 흐름에서 호출부 이전과 구 API 삭제를 함께 완료
- [ ] [`principle-separate-before-serializing-shared-state`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-separate-before-serializing-shared-state/SKILL.md): 공유 상태 자체를 먼저 없애고, 단일 공유 작성자가 진짜 불변식일 때만 구조적으로 직렬화

#### Verification — 검증 · 원인 분석 · 테스트 (5개)
- [x] [`principle-prove-it-works`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-prove-it-works/SKILL.md) → [verify-and-measure](skills/verify-and-measure/SKILL.md): 완료 선언 전에 컴파일·추측이 아니라 실제 산출물 실행·값 확인·diff 검사로 증명
- [x] [`principle-fix-root-causes`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-fix-root-causes/SKILL.md) → [debug-root-cause](skills/debug-root-cause/SKILL.md): 증상을 처음 잘못된 지점까지 거슬러 올라가 수정하고, 정당한 상태일 때만 방어 가드 허용
- [x] [`principle-sequence-verifiable-units`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-sequence-verifiable-units/SKILL.md) → [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md): 다단계 작업·커밋·PR 스택을 매 단위가 검증 가능한 상태로 끝나도록 분할하고 순서 배치
- [x] [`principle-test-behavior-not-implementation`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-test-behavior-not-implementation/SKILL.md) → [tdd](skills/tdd/SKILL.md): 내부 구현이 아니라 사용자가 관찰하는 동작을 검증해 리팩터링에 깨지지 않게 작성
- [x] [`principle-explain-the-number`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-explain-the-number/SKILL.md) → [verify-and-measure](skills/verify-and-measure/SKILL.md): 측정 수치를 보고·신뢰하기 전에 병목 요인을 찾고 엉뚱한 대상을 잰 것이 아닌지 검증

#### Delegation & Meta — 위임 · 거버넌스 (3개)
- [x] [`principle-guard-the-context-window`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-guard-the-context-window/SKILL.md) → [harness-discipline](skills/harness-discipline/SKILL.md): 대량 작업·원시 출력은 서브에이전트로 보내고 메인 스레드에는 요약만 유지
- [ ] [`principle-never-block-on-the-human`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-never-block-on-the-human/SKILL.md): 일단 진행해 결과를 제시하고 사후 교정하게 두며, 확인 요청은 비가역 작업에만 한정
- [x] [`principle-encode-lessons-in-structure`](https://github.com/cursor/plugins/blob/main/pstack/skills/principle-encode-lessons-in-structure/SKILL.md) → [harness-discipline](skills/harness-discipline/SKILL.md): 반복되는 규칙을 글로 늘리지 말고 린트·메타데이터 플래그·런타임 검사·스크립트로 고정

### 플레이북 22개 (`pstack/skills/poteto-mode/playbooks/*.md`)

#### 일상 개발 (6개)
- [ ] [`investigation.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/investigation.md): 코드를 수정하지 않고 동작 방식·설계 배경·확실성 여부를 읽기 전용으로 조사
- [x] [`bug-fix.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/bug-fix.md) → [debug-root-cause](skills/debug-root-cause/SKILL.md): 결함 재현 → 근본 원인 추적 → 런타임 증거와 함께 수정
- [ ] [`feature.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/feature.md): 데이터 형태를 먼저 이름 짓고 새 기능 또는 변경 동작을 구현·검증
- [ ] [`refactoring.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/refactoring.md): 동작을 유지하면서 코드 구조나 형태를 단순화
- [ ] [`prototype.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/prototype.md): 설계·동작 결정을 적은 비용으로 내리기 위한 폐기용 스케치 제작·비교
- [ ] [`visual-parity.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/visual-parity.md): 두 구현 간 UI를 픽셀 단위로 동일하게 맞춤

#### 성능 · 포렌식 (4개)
- [ ] [`perf-issue.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/perf-issue.md): 측정된 느림을 추적하고 기준선(baseline) 대비 개선 입증
- [ ] [`hillclimb.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/hillclimb.md): 단일 목표 지표에 대해 가설 → 전후 측정 → 개선 시 커밋을 반복하는 점진 최적화
- [ ] [`runtime-forensics.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/runtime-forensics.md): 누수·idle CPU 스핀·glitch 같은 실시간 증상을 계측해 진단
- [ ] [`trace-forensics.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/trace-forensics.md): 캡처된 프로파일 아티팩트(`cpuprofile`, trace, spindump, heap snapshot 등) 분석·진단

#### PR · 배송 · 자율 실행 (7개)
- [ ] [`opening-a-pr.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/opening-a-pr.md): 작고 순서 있는 커밋, conventional commits 제목, 브리핑 형식 본문으로 PR 생성(다른 플레이북 종료 시 호출)
- [ ] [`babysit.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/babysit.md): PR이나 PR 스택의 충돌·리뷰 스레드·CI를 정리해 머지 가능 상태로 유지
- [ ] [`shipping.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/shipping.md): 통과된 PR 스택을 독립 재검증한 뒤 기본 브랜치에 가장 가까운 PR부터 차례로 머지
- [ ] [`autonomous-run.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autonomous-run.md): 긴 작업을 중간에 멈추지 않고 완료까지 수행
- [ ] [`autopilot-full.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autopilot-full.md): 독립 PR마다 담당자를 붙여 머지까지 진행하고, 패치 변경마다 병렬 에이전트(swarm)로 재검증
- [ ] [`autopilot-stack.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autopilot-stack.md): 머지 전 단계까지 사람이 리뷰·머지할 수 있는 PR 스택 생성 및 검증
- [ ] [`multi-phase-plan.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/multi-phase-plan.md): 여러 단계나 스택 PR에 걸친 큰 작업 계획·수행

#### 세션 · 환경 · 스킬 관리 (5개)
- [ ] [`session-pickup.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/session-pickup.md): 이전 에이전트가 진행하던 작업 맥락을 이어받아 재개
- [ ] [`pause-safely.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/pause-safely.md): 나중에 깔끔히 재개할 수 있도록 진행 중인 작업을 안전하게 중단
- [ ] [`worktree-cleanup.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/worktree-cleanup.md): 머지되거나 버려진 git worktree와 오래된 iOS 시뮬레이터를 안전 게이트를 거쳐 정리
- [ ] [`authoring-a-skill.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/authoring-a-skill.md): `SKILL.md` 작성·수정 및 검증
- [ ] [`eval.md`](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/eval.md): 스킬이나 프롬프트 변경이 에이전트 행동에 미치는 영향을 블라인드 테스트로 평가

### 서브에이전트 2개 (`pstack/agents/*.md`)
- [ ] [`poteto-agent.md`](https://github.com/cursor/plugins/blob/main/pstack/agents/poteto-agent.md): 작업 시작 전에 `poteto-mode/SKILL.md`와 인라인 원칙 목록을 모두 읽고 들어가는 위임용 서브에이전트
- [ ] [`comment-sicko.md`](https://github.com/cursor/plugins/blob/main/pstack/agents/comment-sicko.md): `/no-comments`에서 호출되는 읽기 전용 주석·코드 위생 리뷰 에이전트
