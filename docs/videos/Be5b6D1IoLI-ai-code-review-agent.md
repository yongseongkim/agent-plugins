# 코드 리뷰가 병목이 되는 이유 | 메타 시니어 엔지니어가 AI 코드 리뷰 하는법

- 영상: [코드 리뷰가 병목이 되는 이유 | 메타 시니어 엔지니어가 AI 코드 리뷰 하는법](https://www.youtube.com/watch?v=Be5b6D1IoLI)
- 채널: 실밸개발자
- 업로드: 2026-09-26
- 길이: 38:23 (2,303초)
- 분석 근거: 한국어 자동 생성 자막(`ko-orig`)과 유튜브 챕터·설명란 기준 정리 (화면 OCR과 원본 프레임 직접 대조는 생략함)

AI가 코드를 빠르게 작성할수록 다음 병목은 코드 리뷰로 옮겨 갑니다.
이 영상은 패스트캠퍼스 강의 추석 무료 공개 2편으로, 저장소의 모든 PR에 자동으로 코멘트가 달리고 조건이 맞으면 머지까지 이어지는 코드 리뷰 에이전트 워크플로를 설계하고 직접 구축합니다.

## 핵심 요약

발표자가 강조하는 핵심은 **사람을 리뷰에서 빼는 것이 아니라, 반복 검토를 AI에 맡기고 사람을 더 중요한 판단에 재배치하는 것**입니다([02:32](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=152s)).
전체 워크플로는 네 가지 축으로 구성됩니다.

1. PR 전·후 2단계 리뷰: 로컬 `pre-push` 훅으로 명백한 실수를 먼저 거르고, PR 생성 후 GitHub Actions에서 정밀 1차 리뷰를 수행합니다([04:10](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=250s), [21:52](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1312s)).
2. 0~100 위험 점수 채점 기준표(rubric): 보안·변경 범위(scope)·하위 호환성 깨짐(breaking change)·테스트 커버리지·마이그레이션 기준으로 PR 위험도를 수치화합니다([08:32](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=512s)).
3. 위험 등급별 대응표(action matrix): 위험도(`low` / `medium` / `high` / `critical`)에 따라 자동 머지 후보, 사람 1명 필수 리뷰, 추가 리뷰 호출, 머지 차단을 나눕니다([11:25](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=685s)).
4. 도입 전 안전장치: 자동 머지를 바로 켜지 않고 팀 동의, 저위험 PR(문서 변경 등) 우선 적용, 보수적 임계치, 라벨링과 코멘트 전용 시범 운영(dry-run, 1~2주)을 거쳐 신뢰를 쌓습니다([14:30](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=870s)).

```text
로컬 작업 --> pre-push 훅 (Claude -p 사전 셀프 리뷰, 문제 시 푸시 중단)
  --> PR 생성/업데이트 --> GitHub Actions (GPT API 사후 리뷰 + 0~100 위험 점수)
    --> low: 1명 승인 시 머지 후보 / medium: 사람 필수 / high: 추가 리뷰 / critical: 머지 차단
```

화살표(`-->`)는 로컬 커밋부터 PR 리뷰·판정까지의 진행 순서입니다.

## 구간별 요약

### 1. 도입: 목표와 2024 vs 2026 리뷰 풍경 ([00:00](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=0s)–[02:48](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=168s))

추석 무료 공개 안내([00:00](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=0s))에 이어, 단순히 "클로드야 리뷰해 줘"라고 부르는 수준을 넘어 모든 PR에 자동 코멘트가 달리고 일정 조건에서 머지까지 연결되는 워크플로를 목표로 잡습니다([00:53](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=53s)).
발표자는 2024년과 2026년의 리뷰 풍경을 대비해 변화의 효과를 설명합니다([01:45](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=105s)).

- 2024년: 시니어 엔지니어 앞에 PR 14개(매우 큰 PR 1개 포함)가 쌓여 점심 전까지 3개만 검토하고 11개를 다음 날로 미루며, 동료들은 대기 상태에 놓입니다.
- 2026년: AI가 새벽 사이에 1차 리뷰와 코멘트를 마쳐 두고, 시니어 엔지니어는 사람 판단이 필요한 중요 PR 3개만 깊게 검토하고 끝냅니다.

### 2. AI 리뷰어의 4가지 강점 ([02:48](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=168s))

발표자는 사람 리뷰와 비교한 AI 코드 리뷰 에이전트의 강점을 네 가지로 정리합니다.

1. 24/7 즉시성: 새벽 2시에 PR이 올라와도 다음 날을 기다리지 않고 바로 리뷰가 실행됩니다.
2. 일관성: 컨디션, 일정, PR 작성자에 따라 깊이가 흔들리는 사람과 달리 매번 같은 기준으로 검토합니다.
3. 누락 없음: 부득이하게 700줄처럼 길어진 PR에서도 후반부 집중력이 떨어지지 않고 첫 줄과 마지막 줄을 같은 정밀도로 봅니다.
4. 사람 재배치: 컨벤션 위반 확인 같은 작업에서 벗어나 아키텍처 결정, 보안 모델, 비즈니스 트레이드오프 같은 중요한 의사결정에 시간을 쓰게 합니다.

### 3. 두 갈래 리뷰 시점: PR 전 / PR 후 ([04:10](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=250s))

코드 리뷰 에이전트는 PR 생성 전과 PR 생성 후 두 지점에서 함께 돌아야 합니다.
두 단계는 역할이 이어지므로 로컬 단계에서 기본 실수를 걸러야 CI 단계가 구조와 위험도 분석에 집중할 수 있습니다.

- PR 전(사전·예방): 로컬에서 Claude Code나 Codex 같은 에이전트의 코드 리뷰 스킬을 훅으로 강제합니다.
  명백한 실수, 빠뜨린 테스트, 컨벤션 위반을 먼저 걸러 내 동료의 시간을 아끼고 PR 신뢰도를 높입니다.
- PR 후(사후·정밀): PR이 열리거나 새 커밋이 푸시되면 GitHub Actions(또는 PR 리뷰 SaaS)에서 에이전트가 직접 코멘트를 남깁니다([05:32](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=332s)).
  팀 전체가 참고하는 정제된 1차 리뷰 역할을 맡습니다.

### 4. 리뷰 유형과 라벨 기반 리뷰 라우팅 ([06:34](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=394s))

리뷰 관점을 기법별로 나누고, 변경 영역에 따라 에이전트가 라벨을 붙여 알맞은 리뷰를 자동 호출하는 라우팅 기법을 소개합니다.

| 리뷰 유형 | 주요 검토 대상 | 라우팅 예시 |
| --- | --- | --- |
| 전체 훑기 | PR 전체를 빠르고 단순하게 점검 | 기본 1차 검토 |
| File-by-file | 파일 단위로 쪼개 서브에이전트 병렬 리뷰 | 변경 파일이 많은 PR |
| Security focus | 인증, 결제, 로그인 API 등 보안 민감 변경 | 인증 디렉터리 변경 시 필수 실행 |
| Performance focus | 지연 시간(latency), 성능 저하(regression), 메모리 누수 | 성능 민감 경로 변경 |
| Test coverage focus | 변경에 대응하는 테스트 유무 | 기능·버그 수정 PR |
| Architecture focus | 신규 모듈, 새 디렉터리, 의존성 그래프 변경 | 마이그레이션 변경 시 필수 실행 |

### 5. 0~100 위험 점수 채점 기준표와 등급별 대응표 ([08:32](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=512s)–[12:38](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=758s))

PR마다 0~100점 사이의 위험 점수를 매기는 채점 기준표(rubric)를 설계합니다([08:32](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=512s)).
이 점수표는 절대 기준이 아니라 팀 상황에 맞게 조정하는 출발점이며, 영상에서 언급된 주요 평가 축은 다음과 같습니다.

- 보안(30점 배정): 의존성, 권한, 암호화 관련 변경
- 변경 범위(scope): PR 규모가 클수록 불리하게 반영해 작은 PR을 유도
- 하위 호환성 깨짐(breaking change): API 시그니처, DB 스키마, 환경 변수 추가·제거
- 테스트 커버리지: 변경에 대응하는 테스트 유무
- 마이그레이션: 오류 발생 가능성이 높은 변경

점수가 90점처럼 높으면 반드시 사람이 검토해야 하고, 10점처럼 위험이 거의 없으면 채점 기준표와 과거 장애 패턴이 충분히 반영됐다는 전제 아래 사람 검토를 줄일 수 있습니다.
발표자는 개인 프로젝트에서 30점 이하 PR을 자동 머지해 생산성을 높이되, 장애가 발생하면 채점 기준표와 시스템 하네스를 계속 보완한다고 설명합니다([10:44](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=644s)).

위험 구간별 대응표는 다음과 같습니다([11:25](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=685s)).

| 위험 등급 | 기본 조치 | 비고 |
| --- | --- | --- |
| `low` | AI 코멘트 후 1명 승인으로 자동 머지 후보 | 발표자 개인 프로젝트에서는 즉시 자동 머지 |
| `medium` | AI 코멘트 + 사람 리뷰어 1명 필수 | 자동 머지 금지 |
| `high` | 추가 리뷰 호출 | 정밀 검토 필요 |
| `critical` | 사람 필수 호출 및 머지 차단 | 자동 진행 불가 |

**"자동 머지 후보"는 무조건 자동 머지한다는 뜻이 아니라 사람 1명이 승인하면 바로 머지할 수 있는 상태를 뜻합니다.**
도입 초기에는 모든 PR을 일단 `medium`으로 분류해 사람이 반드시 확인하게 두고, 데이터가 쌓인 뒤 점수 임계치를 조정할 것을 권장합니다.

### 6. 사람 vs AI 역할 경계와 리뷰 도구 ([12:38](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=758s)–[14:30](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=870s))

팀 안에서 사람과 AI의 검토 경계를 미리 합의해 두어야 합니다([12:38](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=758s)).

- 사람이 봐야 할 것: 아키텍처 결정, 보안 모델, 트레이드오프, 비즈니스 로직 적합성, API 설계, 도메인 컨텍스트, 미래 비용 추정
- AI에 맡길 것: 규칙·패턴 준수, 일관성, 누락 탐지

실제 도구와 교차 검증 전략도 함께 짚습니다([13:21](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=801s)).

- `/code-review`: Claude Code 슬래시 커맨드로, 작은 PR은 이 명령만으로 충분합니다.
- Ultra Review: 추가 비용(발표자는 약 5달러로 언급, 몇 회 무료 제공)을 들여 몇 분에 걸쳐 매우 정밀하게 검토하는 기능이며 발표자는 아직 사용하지 않았다고 밝힙니다.
- Codex ↔ Claude 교차 리뷰: 구현한 모델이 자기 코드를 리뷰하면 확증 편향이 생기고, 새 세션을 열어도 같은 모델이면 놓치는 지점이 남습니다.
  GPT 모델(Codex)과 Claude(Opus)를 교차해 한 모델로 구현하고 다른 모델로 리뷰한 뒤 다시 수정하는 흐름을 권장합니다.

### 7. 도입 전 안전장치 ([14:30](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=870s))

발표자는 이 구간을 **이 강의에서 가장 중요한 부분**으로 꼽습니다.
**프로덕션 장애를 막기 위해 처음부터 자동 머지를 켜서는 안 됩니다.**

1. 팀 동의를 먼저 확보합니다.
2. `.md` 문서 수정처럼 프로덕션 코드에 영향이 없는 저위험 PR부터 적용합니다.
3. 보수적 임계치로 시작하고, 처음에는 실제 자동 머지 대신 "자동 머지 후보" 라벨링만 붙여 정확도를 검증합니다.
4. 특정 작성자 허용 목록(opt-in)과 야간·주말 비활성화 같은 다중 게이트를 둡니다.
5. 첫 1~2주는 코멘트만 남기는 시범 운영(dry-run)으로 운영합니다.

### 8. 실습 ① PR 전 셀프 리뷰 훅 만들기와 검증 ([16:09](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=969s)–[27:41](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1661s))

먼저 로컬 사전 리뷰 훅을 구성합니다.
Claude Code 전용 훅 대신 Git 자체 훅을 선택해 Git 흐름과 직접 연동하고, 문제 발견 시 진행을 차단하도록 방향을 잡습니다([18:36](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1116s)).

- `pre-commit`에서 `pre-push`로 변경([20:56](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1256s), [21:52](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1312s)): 커밋마다 리뷰를 돌리면 토큰 소모가 크고 생산성이 떨어집니다.
  PR 생성 시점은 Git 라이프사이클 이벤트가 아니므로, 브랜치를 푸시할 때 `claude -p`로 코드 리뷰를 실행하고 문제가 있으면 푸시를 중단하는 `pre-push` 훅으로 구현합니다([23:54](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1434s)).
- 세션 `fork`와 버그 차단 테스트([24:30](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1470s), [26:18](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1578s)): 세션을 복제(`fork`)해 테스트를 진행하며, 일부러 명백한 버그를 심은 브랜치를 푸시해 훅 동작을 확인합니다.
  실행에는 약 1~3분이 걸렸으며, 훅이 심어 둔 버그 2건을 모두 잡아 `git push`를 중단하고 원격 저장소를 깨끗한 상태로 유지했습니다([29:46](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1786s)).
  이후 버그를 수정한 정상 상태로 다시 통과하는 것까지 확인합니다.

### 9. 실습 ② GitHub Actions + GPT PR 리뷰 스크립트 ([27:41](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1661s)–[36:03](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2163s))

병렬로 사후 PR 리뷰 자동화를 구성합니다.
Claude가 작성한 코드를 교차 검토한다는 취지로 GPT API(GPT-5 계열, 모델 ID는 환경 변수로 분리)를 사용하며, PR이 열리거나 업데이트될 때 단일 요약 코멘트와 채점 기준표 기반 위험 등급(`low` / `medium` / `high` / `critical`)을 남기도록 스크립트를 직접 작성합니다([17:34](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1054s), [19:23](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1163s), [22:17](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1337s), [27:57](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1677s)).
실습 범위에서는 2차 리뷰, 자동 리뷰어 요청, 알림 기능은 생략하고 코멘트 작성에 집중합니다([25:39](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1539s)).

- Secrets 등록과 API 키 노출 대응([28:14](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1694s), [31:06](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1866s)): 저장소 Secrets에 `OPENAI_API_KEY`가 비어 있어 등록하던 중 키가 노출되자, API 키는 집 문 열쇠와 같으므로 노출 즉시 폐기하고 새로 발급해야 한다고 강조합니다.
- `main` 머지 후 테스트 PR 검증([34:04](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2044s), [34:21](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2061s)): 워크플로 스크립트가 `main` 브랜치에 있어야 새 PR에서 동작하므로 먼저 머지한 뒤, `README`(`.md` 파일) 26줄을 추가한 테스트 PR을 올려 `risk low`(특이 사항 없음, 머지 무방) 자동 코멘트가 달리는 것을 확인합니다.

### 10. 숙제 및 정리 ([36:03](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2163s))

- 숙제: `risk low` 판정 시 실제로 자동 머지되도록 워크플로를 직접 수정해 보고, 위험 기반 자동 머지의 신뢰도를 직접 체감해 보라고 제안합니다.
- 트레이드오프와 다음 주제 예고([37:57](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2277s)): 자동화가 커질수록 에이전트 오판, 과도한 권한, 위험 명령 실행 같은 사고 가능성도 함께 커지므로 더 정교한 안전망이 필요하며, 다음 섹션에서 안전망을 다룬다고 마무리합니다.

## `engineering-principles`의 `review-changes` 스킬과 연결되는 핵심 원칙

이 영상에서 `engineering-principles`의 `review-changes` 스킬과 연결되는 원칙을 정리했습니다.

| 영상 핵심 내용 | `review-changes` 스킬 적용 원칙 | 기대 효과 |
| --- | --- | --- |
| PR 전(`pre-push`)·PR 후(CI) 2단계 분리 | 푸시·PR 생성 전 로컬 셀프 리뷰로 기본 결함(실수·누락 테스트·컨벤션)을 먼저 차단하고, 사후 리뷰는 구조·위험도 분석에 집중합니다. | 리뷰 노이즈 감소 및 리뷰어 시간 절약 |
| 0~100 위험 점수 채점 기준표 + 등급별 대응표 | 보안·변경 범위·breaking change·테스트 커버리지·마이그레이션 기준으로 변경 위험도를 구조화해 등급별(`low`/`medium`/`high`/`critical`) 게이트를 명시합니다. | 모든 변경을 같은 무게로 보지 않고 고위험 PR에 집중 |
| 변경 영역별 라벨 기반 리뷰 라우팅 | 인증·결제·마이그레이션·성능 민감 영역처럼 변경 파일의 성격에 따라 특화 점검 항목을 자동 분기합니다. | 도메인별 치명적 누락 방지 |
| 사람 vs AI 역할 경계 분리 | 규칙·일관성·누락 탐지는 AI 체크리스트로 점검하고, 아키텍처·보안 모델·비즈니스 트레이드오프·API 설계는 사람 확인 항목으로 분리해 보고합니다. | 사람 판단을 중요한 의사결정에 재배치 |
| Codex ↔ Claude 교차 리뷰 | 구현과 리뷰에 서로 다른 모델(또는 독립 컨텍스트)을 사용해 자기 코드에 대한 확증 편향을 줄입니다. | 단일 모델이 반복해 놓치는 결함 포착 |
| 도입 전 안전장치(dry-run·보수적 임계치) | 자동 머지·자동 수정처럼 되돌리기 어려운 작업은 기본 비활성화로 두고, 저위험 변경·라벨링·코멘트 전용 시범 운영(dry-run)으로 정확도를 검증한 뒤 단계적으로 완화합니다. | 자동화 확대에 따른 프로덕션 사고 예방 |
| 말로 하는 요청 대신 Git 훅·CI 강제 | 반복되는 리뷰 절차를 프롬프트 기억에 맡기지 않고 `pre-push` 훅과 CI 워크플로로 고정합니다(`harness-discipline` 연계). | 사람·에이전트의 리뷰 누락 차단 |

## 미확인 / 주의 사항

이 문서는 화면 OCR과 원본 프레임 대조 없이 한국어 자동 생성 자막(`ko-orig`)과 유튜브 챕터·설명란만으로 정리했으므로 아래 항목은 영상 화면을 직접 확인할 필요가 있습니다.

- 위험 점수 세부 배점 및 구간 임계치: 발화에서는 보안 `30점`과 개인 프로젝트 자동 머지 기준 `30점 이하`만 명시됐으며, 변경 범위·breaking change·테스트 커버리지·마이그레이션 각각의 배점과 `low` / `medium` / `high` / `critical`의 정확한 점수 경계는 슬라이드 화면 확인이 필요합니다.
- 실습 산출물 코드 전문: 생성된 `pre-push` 훅 스크립트, GitHub Actions 워크플로 YAML, GPT 리뷰 스크립트 파일 경로·코드, 의도적으로 심은 버그 2건의 구체적 내용은 자막에 드러나지 않습니다.
- 자동 생성 자막의 불분명한 고유명사·명령어:
  - [05:32](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=332s)의 "그랩 라인가"는 외부 PR 리뷰 SaaS 이름으로 보이나 발표자도 정확한 이름이 바로 떠오르지 않는다고 언급했습니다.
  - [00:53](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=53s)과 [37:24](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2244s)의 "푸기/푸인"은 문맥상 직전 강의에서 이어지는 플러그인 또는 워크플로 구성 요소를 가리키는 음성 인식 오표기로 보입니다.
  - [28:56](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=1736s)의 "GHE 오픈 AI API 키"는 GitHub CLI(`gh secret set OPENAI_API_KEY` 등) 명령을 실행하는 장면으로 추정되나 정확한 명령 문자열은 화면 확인이 필요합니다.
  - [13:22](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=802s)의 Ultra Review 가격("한 5불로 알고 있는데")과 [36:52](https://www.youtube.com/watch?v=Be5b6D1IoLI&t=2212s)의 "GPT 5.5 코덱스"는 발화·자막 기준 표기이며 실제 서비스 가격표 및 워크플로 모델 ID는 별도 확인이 필요합니다.
