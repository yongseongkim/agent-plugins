# 요즘 자꾸 뜨는 pstack 어설프게 말고 제대로 파헤쳐 보기

- 영상: [요즘 자꾸 뜨는 pstack 어설프게 말고 제대로 파헤쳐 보기](https://www.youtube.com/watch?v=u2oDdU6z4Bw)
- 채널: 김플립 - LLM 코딩
- 업로드: 2026-10-23
- 길이: 24:22 (1,462초)
- 기준 버전: `pstack` 0.15.28 (2026-10-18 기준, [cursor/plugins — pstack](https://github.com/cursor/plugins/tree/main/pstack))
- 분석 근거: 한국어 자동 생성 자막(`ko-orig`), MLX Whisper 한국어 전사, 1fps 화면 OCR 및 1080p 원본 프레임 직접 대조 (화면 하단 `y≈0.9`의 고정 자막은 발화 확인에만 쓰고 별도 근거로 중복 계산하지 않음)

Lauren Tan(`@poteto`)이 공개한 에이전트 스킬 묶음 `pstack`의 내부 구조를 뜯어보고, Claude Code에서 투두 앱을 예제로 0~7단계 실전 흐름을 시연한 뒤 한계와 핵심 원리를 짚는 영상입니다.
**영상 속 주당 1만 회 사용과 월 1,000~2,500 PR 같은 숫자는 Lauren Tan 본인의 주장이며 외부 검증은 없다고 영상 화면과 설명란에 명시되어 있습니다.**

## 핵심 요약: `gstack`과 다른 점과 `pstack`의 구조

진행자는 `pstack`을 이해하기 위해 Y Combinator 대표 Garry Tan이 만든 `gstack`과 먼저 비교합니다([02:41](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=161s)).
`gstack`이 같은 AI 모델에 CEO(`/plan-ceo-review`), 엔지니어링 매니저(`/plan-eng-review`), 디자이너, QA 리드(`/qa`) 페르소나를 번갈아 씌워 회사를 흉내 낸다면, `pstack`은 숙련된 선배 개발자 한 명의 작업 습관을 작업 유형별 레시피로 묶어 흉내 냅니다.
진행자는 `gstack`이 기획 단계에는 도움이 될 수 있어도 실제 코드 품질을 잡아 주는 힘은 약했다고 평가하며, `pstack`의 차별점을 모든 레시피 끝에 붙는 "이게 진짜 된다는 증거가 있는가?"라는 검증 요구에서 찾습니다.

`pstack`의 실체는 특별한 프로그램이 아니라 총 56개 `SKILL.md` 파일(영어 약 33,305단어)로 이루어진 마크다운 매뉴얼입니다([04:33](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=273s), [05:46](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=346s)).

```text
poteto-mode (라우터)
├── playbooks/     (23개)  bug fix, feature, refactoring, perf, prototype, investigation, ...
├── principle-*    (24개)  laziness-protocol, fix-root-causes, prove-it-works, model-the-domain, attack-the-premise, ...
├── skills/        (32개)  how, architect, setup-pstack, create-verification-skill, tdd, why, ...
└── agents/        (2개)   poteto-agent ("Delegate subagent for code-writing and helper tasks") 외 1개*
```

`*` 화면 전환 전에 두 번째 서브에이전트 이름은 표시되지 않았습니다.

## 구간별 요약

### 1. Lauren Tan 소개와 `pstack`을 다룬 이유 ([00:00](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=0s))

Lauren Tan은 Meta, Netflix, Cursor를 거쳐 SpaceX/xAI Grok Bot 팀에서 일하는 엔지니어입니다.
`pstack` README 첫 문장의 "나는 사장도 CEO도 아니다"는 표현은 YC 대표가 만든 `gstack`을 살짝 비튼 오마주로 해석합니다([03:18](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=198s)).
최근 `*stack`이나 `superpowers` 같은 스킬 묶음이 유행처럼 쏟아졌지만, `pstack`에는 AI 모델의 힘을 원하는 방향으로 제어하는 하네스(harness) 규칙이 촘촘히 담겨 있고 실전 시연 자료가 드물어 직접 분석하게 됐다고 설명합니다.

### 2. Grok 기반 배경과 Claude Code 설치·설정 ([06:05](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=365s))

`pstack`은 원래 Cursor 공식 플러그인입니다.
진행자는 Cursor가 2026년 6월 계약·8월 완료로 SpaceX에 인수됐고 xAI도 이미 합쳐진 배경을 짚으며, `setup-pstack/SKILL.md`의 기본 모델 배치를 보여 줍니다([06:22](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=382s)).

- 코드 작성·탐색·원인 조사(`feature, refactoring`, `bug-fix`, `perf-issue`, `hillclimb`, `how explorer`, `why investigators`): `grok-4.7-xhigh-fast`
- 판단·글쓰기·고난도 작업(`judgment and prose`, `hardest tasks`, `how explainer`): `claude-opus-5-5-xhigh`

2026년 10월 16일에 Claude Code 공식 설치 경로가 추가됐으며, 시연 환경(Claude Code v2.1.288, Opus 5.5 1M context)에서의 설치와 설정 절차는 다음과 같습니다([06:50](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=410s), [07:08](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=428s)).

```text
/plugin marketplace add cursor/plugins
/plugin install pstack@cursor-plugins
/pstack:setup-pstack
```

`/pstack:setup-pstack`은 역할별 모델 설정을 `~/.claude/rules/pstack-models.md`에 저장합니다.
다만 Claude Code에서는 Grok을 쓸 수 없어 Grok 역할이 현재 세션 모델(`inherit-parent`)로 대체되며, 이로 인해 여러 회사 모델이 서로 교차 리뷰하는 스킬도 사실상 같은 모델끼리 검토하게 될 수 있다는 점을 짚습니다.

### 3. 실전: 투두 앱 0~7단계 시연 ([07:46](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=466s))

**`pstack`에는 앱을 처음부터 만들어 주는 0-to-1 플레이북이 없습니다.**
이미 돌아가는 앱을 1에서 N으로 키우고 고치고 다듬는 도구이므로, 첫 뼈대는 평소처럼 만든 뒤 0단계(설치·설정)부터 적용합니다.

| 단계 | 명령 / 플레이북 | 시연 내용과 핵심 원칙 | 시점 |
| --- | --- | --- | --- |
| 1단계 디자인 정하기 | `Prototype` | 실제 소스와 분리된 `prototype/layouts.html`에 카드형·리스트형·칸반형을 빠르게 만들고 전환 버튼·스크린샷으로 비교합니다. 목적이 코드가 아니라 의사결정이므로 품질 규칙을 예외적으로 풀며, "계획을 믿지 않는다, 최고의 명세서는 코드다"라는 철학을 보여 줍니다. | [08:18](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=498s) |
| 2단계 검증 스킬 만들기 | `/pstack:create-verification-skill` | 기능 추가 전에 앱을 띄우고 눌러 보고 스크린샷 증거를 남기는 로컬 검증 스킬부터 생성합니다. | [09:33](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=573s) |
| 3단계 기능 추가 | `Feature` | 마감일 기능을 추가합니다. `how`로 구조를 읽고, `architect`에서 `model-the-domain` 원칙을 적용해 `done`과 `overdue` 불리언을 따로 두지 않고 날짜로 계산하게 설계합니다. 코드는 서브에이전트가 쓰고, 메인 에이전트가 검토·브라우저 검증 후 정해진 PR 본문 형식으로 정리합니다. | [10:04](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=604s) |
| 4단계 버그 수정 | `Bug fix` | 새로고침 시 완료 체크가 풀리는 버그를 일부러 심어 시연합니다. 브라우저에서 먼저 재현하고, 가설을 세워 원인을 좁히며(`localStorage`에는 `"done": true`가 남지만 불러올 때 덮어씀), 원인을 모른 채 덧붙이는 방어 코드("belt-and-suspenders")를 금지합니다. 실패하는 재현 커밋을 수정 커밋보다 먼저 쌓고 같은 화면에서 통과를 확인합니다. | [11:27](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=687s) |
| 5단계 구조 정리 | `Refactoring` | 흩어진 상태를 reducer 하나로 합칩니다. 기존 동작을 검증 스크립트로 고정한 뒤 `subtract-before-you-add` 원칙([13:10](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=790s))에 따라 불필요한 코드부터 덜어 내며 옮기고, 마지막에 읽기 쉬워지지 않았으면 되돌립니다. | [12:51](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=771s) |
| 6단계 스킬 단독 사용 | `/pstack:blast-radius` | `Todo` 타입에 `priority` 필드를 넣을 때 영향 범위를 찾고, 옛 저장값 불러오기 로직을 실제 실행해 안전성 근거를 증명합니다. | [13:31](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=811s) |
| 7단계 자는 동안 맡기기 | 병렬 `poteto-agent` + `/pstack:ketchup` | 태그와 검색 기능을 각각 `git worktree`(`feat/tags`, `feat/search`)에 맡기고 `show-me-your-work`로 결정 표(`.audit/tags-search.tsv`)를 남깁니다. 되돌릴 수 있는 작업은 묻지 않고 진행하되 원격 저장소 생성처럼 외부로 나가는 비가역 작업만 멈춰 두고, 아침에 `/pstack:ketchup`([14:19](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=859s))으로 요약받습니다. | [13:48](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=828s) |

### 4. 쓰지 말아야 할 때, `poteto-mode` 해부, 정직한 한계 ([14:25](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=865s))

버튼 색 변경 같은 한 줄 수정이나 `main`에 바로 푸시하는 1인 프로젝트에 `poteto-mode`를 돌리면 재현·검증·PR 절차 때문에 시간과 토큰만 낭비합니다.
팀 단위 프로덕션 코드베이스나 규모가 큰 저장소에서 제값을 합니다.

`poteto-mode`는 플레이북까지 합쳐 영어 약 17,000단어 분량이며 세 부분으로 구성됩니다([15:23](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=923s)).

1. 라우터: 요청에 맞는 23개 플레이북 중 하나를 고릅니다.
2. 작업 규칙: 어떤 상황에서 어떤 스킬과 원칙을 쓰고, 되돌릴 수 있는 일은 묻지 말고 진행하라는 기준을 정합니다.
3. 답변 규칙: 모든 주장에 **`Measured, inferred, or guess`(측정함·추론함·추측)** 근거 라벨을 같은 문장에 붙이고([16:23](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=983s)), 기본 맞장구(동의)를 금지합니다.

실전에서 효과가 큰 숨은 장치로는 세 가지를 꼽습니다.
- 대부분 스킬에 `disable-model-invocation: true`가 걸려 있어 키워드만으로 엉뚱한 스킬이 자동 호출되지 않습니다.
- 플레이북 단계를 할 일 목록에 글자 그대로 복사하고, 건너뛰는 단계도 삭제하지 않고 이유를 적게 해 AI가 검증을 슬쩍 빼먹지 못하게 막습니다.
- 서브에이전트(`poteto-agent`)가 작업 시작 전에 지시서를 전부 읽고 들어와 일관된 방식으로 일합니다.

이어 세 가지 한계를 짚습니다([18:15](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1095s)).

1. 모델 발전으로 인한 효용 축소: 제작자 본인도 2026년 9월 23일 커밋 `b0b9c7a`(`docs(pstack): cut 19 more instructions Opus 5.5 does not need (#419)`, [18:25](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1105s))처럼 모델이 스스로 지키는 지시를 계속 덜어 내고 있습니다.
2. 시간·토큰 비용 증가: *The Neuron* 사례에서 평소 30분 걸린 작업이 `pstack`으로 약 1시간 걸렸지만, 대신 AI의 거짓 보고를 잡아냈습니다.
3. 글로 된 규칙의 한계: "검증 없이 머지 금지" 같은 규칙 대부분이 코드가 아니라 문장이라 강제력이 절대적이지 않습니다.

### 5. 꼭 써 볼 스킬: `create-verification-skill` ([19:14](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1154s))

진행자는 56개 스킬 중 하나만 고른다면 `create-verification-skill`을 꼽습니다.
이 스킬은 사람이 아니라 저장소를 직접 인터뷰해 앱 실행(`Launch`), 상태 점검(`Doctor`), 조작(`Drive`), 증거 수집(`Evidence`), 정리(`Cleanup`) 방법을 코드에서 읽어 내어 프로젝트 전용 검증 스킬을 만들어 줍니다.
넘기기 전에 스스로 한 바퀴 실행해 보며("한 번도 실행 안 된 스킬은 초안이지 결과물이 아니다"), 투두 앱에서는 다음과 같은 폴더가 생성됩니다([20:15](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1215s)).

```text
.claude/skills/verify-todo/
├── features/
│   ├── README.md
│   ├── add-todo.md
│   ├── persistence.md
│   └── toggle-done.md
├── scripts/
│   ├── cleanup.sh
│   ├── doctor.sh
│   ├── drive.mjs
│   ├── serve.sh
│   └── server.mjs
└── SKILL.md
```

기존 회귀 E2E 테스트가 "원래 되던 기능이 안 깨졌는지" 본다면, 이 검증 스킬은 "방금 만든 기능이 실제로 동작하는지" AI가 직접 확인하는 용도입니다.
**다만 생성된 드라이버가 엉뚱한 버튼을 누르고 있어도 원리를 모르면 그럴듯한 스크린샷에 속을 수 있으므로, 모바일 시뮬레이터나 CLI에 맞게 직접 읽고 고칠 수 있어야 합니다.**

### 6. `pstack`에 숨은 하네스 5계층과 결론 ([21:14](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1274s))

영상 후반부에는 에이전트에게 같은 잔소리를 반복할 때 어느 층에 제약을 두느냐에 따른 강도 순서를 5단계로 정리합니다([21:55](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1315s)–[22:07](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1327s)).

1. 1층 코드베이스·아키텍처: 나쁜 패턴을 아예 못 쓰게 만듭니다(예: Dune 프레임워크의 주석 금지와 컨텍스트 계약 문서, [22:22](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1342s)).
2. 2층 정적 분석·린트·컴파일러·CI: `no-warning-comments`처럼 도구로 차단해 거의 무시할 수 없게 합니다.
3. 3층 규칙 파일·리뷰 봇(`rules / bugbot`): `CLAUDE.md`나 리뷰 봇에 적는 단계로 가끔 무시됩니다([22:05](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1325s)).
4. 4층 스킬(`skills`)
5. 5층 스타일 가이드

`pstack`의 `/correct` 스킬은 반복 지적한 실수를 찾아 가능한 강한 층으로 올려 고치는 역할을 합니다.
Slack이나 Sentry 버그 리포트를 AI 자동 수정에 연결하는 자동화는 저장소가 성숙한 뒤 맨 마지막에 붙여야 하며, 그렇지 않으면 슬롭 PR만 자동으로 증폭됩니다([22:52](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1372s)).
마지막으로 `/pstack:automate-me`로 내 대화 기록에서 내 모드를 만들 수 있음을 보여 주며([23:53](https://www.youtube.com/watch?v=u2oDdU6z4Bw&t=1433s)), 남의 `poteto-mode`를 그대로 깔기보다 원리를 이해해 자기만의 하네스를 설계하는 것이 목표라고 정리합니다.

## 함께 보면 좋은 영상

- [All Code Is Slop (Except Mine) — Lauren Tan, SpaceXSI (O_zcc6Xl12g)](O_zcc6Xl12g-all-code-is-slop-except-mine.md): 이 영상보다 3주 뒤에 공개된 Lauren Tan 본인의 AI Engineer 강연입니다. 이 영상에서 인용한 이전 발표의 5계층(스타일 가이드까지)이 정형·런타임 검증과 사람 리뷰를 포함한 역피라미드(`the poteto pyramid`)로 정돈됐고, Grok Bot 팀의 10월 PR·성능 수치와 `/statechart` 스킬이 추가됐습니다.
