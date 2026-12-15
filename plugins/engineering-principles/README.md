# 엔지니어링 원칙

데이터 모델링과 컴포넌트 경계 설계, 경계 기반 TDD, 근본 원인 디버깅, 변경 순서, 실행·수치 검증, 변경 리뷰와 위험 점검, 하네스 구조화 기준을 작업 단계별 스킬 7개로 묶은 플러그인입니다.
설계할 때나 TDD로 비즈니스 로직을 구현할 때처럼 필요한 시점의 스킬만 골라 적용할 수 있습니다.

```text
design-structure (데이터 모델 · 호출 경계 · 제1원리 재설계)
  --> tdd (공개 계약·SPEC 기준 실패 테스트 먼저 작성)
  --> debug-root-cause (재현 · 근본 원인 · 2회 실패 시 전제 검증)
  --> sequence-and-simplify (제거 우선 · 단순화 · 단위 검증 · 멱등성 · 도구화)
  --> verify-and-measure (실제 산출물 증명 · 병목 확인 · 교란 배제)
  --> review-changes (REVIEW.md · 위험 등급 · 설계 · blast radius · 테스트)
  --> harness-discipline (컨텍스트 보호 · 병렬 위임 분할 · 반복 교정을 구조로 고정)
```

화살표(`-->`)는 설계부터 하네스 정리까지의 작업 순서입니다.

## 포함된 스킬

| 스킬 | 다루는 작업 | 반영한 `pstack` 항목 |
| --- | --- | --- |
| [design-structure](skills/design-structure/SKILL.md) | 스펙 작성, 데이터 모델링, 런타임 호출 경계·흐름 선행 확인, ASCII 2안 비교, 제1원리 재설계 (`ascii-system-diagram` 연계) | `foundational-thinking`, `model-the-domain`, `architect`, `boundary-discipline`, `redesign-from-first-principles`, `exhaust-the-design-space` |
| [tdd](skills/tdd/SKILL.md) | 확정된 데이터·컴포넌트 공개 계약 기준 실패 테스트 먼저 작성, 버그 회귀 테스트 | `tdd`, `test-behavior-not-implementation` |
| [debug-root-cause](skills/debug-root-cause/SKILL.md) | 버그 수정, 테스트·빌드·런타임 실패 원인 추적, 반복 실패 시 전제 검증 | `fix-root-causes`, `attack-the-premise`, `bug-fix` |
| [sequence-and-simplify](skills/sequence-and-simplify/SKILL.md) | 기능 추가, 리팩터링, 마이그레이션, 상태 변경·배치, 커밋·PR 순서, 반복 작업 도구화 | `subtract-before-you-add`, `migrate-callers-then-delete-legacy-apis`, `outcome-oriented-execution`, `minimize-reader-load`, `sequence-verifiable-units`, `make-operations-idempotent`, `build-the-lever` |
| [verify-and-measure](skills/verify-and-measure/SKILL.md) | 완료 전 실행 증명, 벤치마크·성능·평가 수치 검증, 에이전트가 볼 수 없는 평가셋 분리 | `prove-it-works`, `explain-the-number` ([스웜 엔지니어링 기초](../../docs/videos/IDikbUi32zA-basics-of-swarm-engineering.md) 참고) |
| [review-changes](skills/review-changes/SKILL.md) | 로컬 변경·브랜치·PR 리뷰, 위험 등급 분류, 의도·필요성·설계·blast radius·도메인 테스트 점검, `REVIEW.md` 참조 (`ascii-system-diagram` 연계) | `blast-radius` ([리뷰가 병목이다](../../docs/videos/OuiJiD18ndU-review-is-the-bottleneck.md), [AI 코드 리뷰 에이전트](../../docs/videos/Be5b6D1IoLI-ai-code-review-agent.md) 참고) |
| [harness-discipline](skills/harness-discipline/SKILL.md) | 대량 탐색·출력 컨텍스트 관리, 병렬 위임을 관점·결과로 나누고 검증 속도에 맞춤, 반복 교정을 타입·린트·스크립트로 고정 | `guard-the-context-window`, `encode-lessons-in-structure` ([스웜 엔지니어링 기초](../../docs/videos/IDikbUi32zA-basics-of-swarm-engineering.md) 참고) |

## 참고 자료

스킬이나 원칙을 추가로 도입할 때 대조할 전체 항목은 [참고한 `pstack` 목록과 반영 현황](pstack-reference.md)에 분리해 두었습니다.

- [플러그인 설치](../README.md#플러그인으로-설치할-때)
- [참고한 `pstack` 목록과 반영 현황](pstack-reference.md)
- [Lauren Tan 강연 정리](../../docs/videos/O_zcc6Xl12g-all-code-is-slop-except-mine.md) · [pstack 분석 영상 정리](../../docs/videos/u2oDdU6z4Bw-pstack-deep-dive.md) · [리뷰가 병목이다 정리](../../docs/videos/OuiJiD18ndU-review-is-the-bottleneck.md) · [AI 코드 리뷰 에이전트 정리](../../docs/videos/Be5b6D1IoLI-ai-code-review-agent.md) · [스웜 엔지니어링 기초 정리](../../docs/videos/IDikbUi32zA-basics-of-swarm-engineering.md)
