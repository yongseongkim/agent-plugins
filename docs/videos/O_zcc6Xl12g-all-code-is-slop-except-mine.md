# All Code Is Slop (Except Mine) — Lauren Tan, SpaceXSI

- 영상: [All Code Is Slop (Except Mine) — Lauren Tan, SpaceXSI](https://www.youtube.com/watch?v=O_zcc6Xl12g)
- 채널: AI Engineer (AI Engineer Code Summit)
- 업로드: 2026-11-14
- 길이: 17:31 (1,051초)
- 발표자: Lauren Tan (`@poteto`, SpaceXSI Grok Bot 팀 Principal Engineer)
- 관련 저장소: [cursor/plugins — pstack](https://github.com/cursor/plugins/tree/main/pstack)
- 분석 근거: 영어 자동 생성 자막(`en-orig`), MLX Whisper 영어 전사, 1fps 화면 OCR 및 1080p 원본 프레임 직접 대조

SpaceXSI의 Grok Bot 팀이 코드베이스 설계, 린트 규칙, 런타임·정형 검증을 통해 품질을 유지하면서 AI 코딩 에이전트의 PR 처리량을 늘린 과정을 정리한 강연입니다.
**강연에 등장하는 PR 수, 되돌림 비율, 성능 수치는 발표자가 공개한 내부 집계이며 외부에서 독립 검증된 수치는 아닙니다.**

## 핵심 구조: poteto 피라미드와 신뢰 루프

발표자는 에이전트를 1개에서 수천 개로 늘리는 문제를 맹목적 신뢰가 아니라 환경 투자로 얻는 신뢰의 문제로 봅니다.
에이전트가 나쁜 코드를 쓰고 사람이 검증하는 저신뢰 루프에 머물면 사람이 병목이 됩니다.
목표는 에이전트가 좋은 코드를 쓰고 스스로 검증하는 고신뢰 루프로 옮겨 간 뒤, 그 위에 자동 트리거를 얹는 것입니다.

```text
[저신뢰 루프]                    [고신뢰 루프]                    ["소프트웨어 팩토리"]
에이전트가 슬롭 코드 작성   -->   에이전트가 좋은 코드 작성   -->   외부 이벤트로 자동 트리거
       ^         |                     ^         |                       ^         |
       |         v                     |         v                       |         v
   문제 발견 <-- 사람이 검증        문제 발견 <-- 에이전트가 검증      문제 발견 <-- 에이전트가 검증
```

에이전트 환경에 시간을 어디부터 투자할지는 역피라미드(`the poteto pyramid`)로 정리합니다([02:15](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=135s)).
위쪽 층일수록 결정론적이고 PR당 유지 비용이 낮으며, 아래로 내려갈수록 비용(`cost`)이 커집니다.

```text
  비용(cost)
      |    \===================================================/
      |     \ 1. codebase (좋은 API 설계, 아키텍처, 리팩터링) /
      |      \-----------------------------------------------/
      |       \ 2. static analysis (린트, 타입, 컴파일러, 테스트, CI) /
      |        \-------------------------------------------/
      |         \ 3. verification (정형 검증, 런타임 검증) /
      |          \---------------------------------------/
      |           \ 4. prose (규칙 파일, 스킬, AGENTS.md) /
      |            \-------------------------------------/
      v             \          5. human review           /
                     \==================================/
```

## 구간별 요약

### 1. 슬롭을 금으로 바꾸기 ([00:00](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=0s))

에이전트 이전에는 극소수의 개발자만 대량의 코드를 빠르게 낼 수 있었지만, 이제는 누구나 코딩 머신이 될 수 있습니다.
따라서 소프트웨어 엔지니어의 핵심 과제는 생산성을 크게 높이면서도 코드 품질을 유지하거나 개선하는 일로 바뀌었습니다.
발표자는 6개월간 환경을 다듬은 결과 2026년 10월 한 달 동안 개인 기준으로 프로덕션 PR 3,127건을 배포했고, 2026년 3월부터 10월까지 누적 10,732건을 배포했다고 소개합니다([00:48](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=48s)).

| 월 | 3월 | 4월 | 5월 | 6월 | 7월 | 8월 | 9월 | 10월 | 합계 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 개인 배포 PR 수 | 68 | 254 | 352 | 685 | 1,113 | 2,401 | 2,732 | 3,127 | 10,732 |

### 2. 신뢰 피라미드와 코드베이스 가꾸기 ([02:03](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=123s))

에이전트는 입력을 보고 출력을 만들며, 코드베이스는 에이전트가 받는 가장 큰 입력입니다.
2024년에는 하루 3건 정도이던 리뷰 대상 PR이 이제는 수백 건 규모로 연속해서 들어오기 때문에, 코드베이스 관리는 정원 가꾸기에 가까워집니다.
임시방편, 안티패턴, 폐기된 코드가 남아 있으면 다음 에이전트가 그것을 저장소의 표준 패턴으로 보고 복사합니다.
따라서 에이전트를 교정할 때마다 규칙 파일이나 `AGENTS.md`에 문장을 덧붙이기 전에, 코드 구조나 결정론적 검사로 바꿀 수 있는지 먼저 살펴야 합니다.

### 3. Dune과 강제 가능한 아키텍처 ([05:00](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=300s))

Grok Bot 팀은 데스크톱 앱을 위해 Electron 기반 내부 프레임워크인 Dune을 만들었습니다([05:08](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=308s)).
내비게이션, 렌더링, IPC 같은 앱 프레임워크 기능에 더해 다음 세 가지 제약을 기본으로 강제합니다.

- 기능 하나당 폴더 하나(`one folder per feature`)
- 엄격한 import 금지(`strict import bans`)
- 코드 안의 주석 금지(`no comments in code`)

미묘한 맥락 판단이 필요한 API는 에이전트가 쉽게 잘못 쓰기 때문에 아예 제품 코드에서 막습니다.
대표적으로 React의 `useEffect`는 제품 코드에서 금지하고 Dune 내부 API의 일부 위치에서만 허용해, 코드 리뷰에서 해당 실수를 잡을 일 자체를 없앴습니다.

디렉터리 구조와 파일 이름도 에이전트에 맥락을 전달하는 수단으로 씁니다([06:50](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=410s)).
과거 Cursor(Electron 앱)에서는 에이전트가 메인 스레드 코드를 렌더러 스레드에 import해 긴 작업과 화면 끊김을 일으키는 문제가 반복됐습니다.
Dune은 최상위 디렉터리를 `electron-renderer/`와 `electron-main/`으로 나누고 두 트리 사이의 import를 타입까지 포함해 의존성 그래프 분석기와 린트로 차단합니다.

```text
Dune 디렉터리 격리:
  electron-renderer/ (features/, client/, primitives/)
        |                                     ^
        | (직접 import 금지, 타입도 불가)      X
        v                                     |
     shared/ (공유 타입만 위치) <-------- electron-main/ (startup/, notifications/, update/)

사이드 프로젝트 tibo.dog의 파일명 규약:
  src/sim/tick.hot.ts  --> 매 틱 실행됨 / 메모리 할당 금지
```

### 4. 주석을 린트 규칙으로 바꾸기 ([06:56](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=416s))

에이전트는 요청하지 않은 마크다운 문서나 코드 주석을 정석대로 고치지 않은 이유를 합리화하는 도피처로 쓰곤 합니다.
Cursor 시절의 사례가 이를 잘 보여 줍니다([07:45](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=465s)).
VS Code의 명령형 구조와 React의 선언형 구조가 충돌하자, 에이전트가 9월 9일에 깜빡임을 덮으려고 `// release later, in case it comes back` 주석과 함께 `setTimeout(() => release(id), 0)`을 넣었습니다.
10월 3일에는 그 패턴이 공용 모듈로 복사됐고, 10월 17일에는 타이머가 183개까지 번지면서 가비지 컬렉션 지연과 끊김을 일으켰습니다.

Grok Bot에서는 이 경험을 바탕으로 주석의 99%를 금지했습니다.
주석은 쉽게 낡고, 강제할 수 없으며, 사람이 어차피 읽지 않기 때문입니다.
2026년 7월 31일 65,824개였던 주석을 발표 시점 기준 1,227개로 줄였고(`pstack`의 `/no-comments` 스킬 참고, [08:35](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=515s)), 대신 근본 원인을 고치도록 안내하는 에러 메시지를 담은 린트 규칙을 2026년 7월 1일 7개에서 11월 1일 167개까지 늘렸습니다([09:25](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=565s)).

- 린트 규칙 누적 추이 (2026년 7월 1일~11월 1일): `7 -> 17 -> 38 -> 90 -> 139 -> 149 -> 157 -> 167`

### 5. 런타임 검증과 기능 지도 ([09:40](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=580s))

코드 리뷰는 코드를 한 줄씩 읽는 일에서 영상, 스크린샷, 다이어그램, 정형 증명 같은 검증 산출물을 확인하는 일로 줄어들었습니다.
런타임 검증은 에이전트가 Chrome DevTools Protocol 같은 디버깅 도구를 통해 실제 앱을 직접 실행하고 조작하게 만드는 방식입니다([10:42](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=642s)).

- 기능 지도(feature map): 사용자 관점에서 앱에 어떤 기능이 있고, 어떻게 도달하며, 무엇을 보면 정상 동작으로 증명되는지 정리한 지도입니다.
  사람과 에이전트가 UI 요소를 가리킬 때 공통 어휘 역할을 합니다.
- 전용 CLI: `app aria-click --accessible-name "Settings"`, `app snapshot`, `app screenshot proof.png`처럼 재사용 가능한 드라이버 CLI를 스킬 안에 두어 토큰 소모를 줄이고 드라이버 자체도 테스트할 수 있게 합니다(`pstack`의 `/create-verification-skill` 참고).

### 6. 정형 검증과 UI 속성 기반 테스트 ([10:50](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=650s))

정형 검증과 UI 퍼징도 검증 계층으로 추가했습니다([11:05](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=665s)).

- TLA+: 상태 머신을 모델링해 모든 상태 전이가 규칙을 지키는지 검사합니다.
  여러 기기와 플랫폼에 걸친 알림 흐름 등에 적용했습니다.
- Lean: 코드에 대한 수학적 증명을 작성해 논리 단계마다 버그를 찾습니다.
  자체 작성한 가상화(virtualization) 라이브러리에서 깜빡임이나 떨림이 생기지 않음을 검증하는 데 썼습니다(`pstack`의 `/create-formal-verification-skill` 참고).
- Bombadil (`github.com/antithesishq/bombadil`): Antithesis에서 만든 UI 속성 기반 테스트 도구로, Grok Bot 화면을 빠르게 무작위 탐색하며 UI 버그를 찾는 데 사용합니다([11:35](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=695s)).

발표자는 정형 검증이 만능 해결책은 아니며 이미 여러 버그를 잡은 유용한 추가 계층으로 다룬다고 덧붙입니다.

### 7. 검증에 토큰 쓰기와 `/statechart` ([11:51](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=711s))

Cindy Sridharan(`@copyconstruct`)의 2026년 5월 15일과 11월 5일 게시물을 인용합니다([12:05](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=725s)).
6개월 전에는 에이전트 PR의 미묘한 버그 때문에 속도가 오르지 않는다고 적었지만, 검증 프로세스를 갖춘 뒤에는 하루 토큰의 70%를 패치 검증에, 20~30%만 코드 작성에 쓰며 그 문제가 사라졌다는 내용입니다.
발표자 역시 토큰 대부분을 검증에 쓰고 있으며, 예전에는 작성·유지 비용이 커서 못 쓰던 테스트 기법을 에이전트가 경제적으로 만들어 주었다고 설명합니다.

이어 `pstack`에 새로 추가한 `/statechart` 스킬을 보여 줍니다([13:05](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=785s)).
사용자 관점의 상태 머신을 시각화해 스크린샷·영상과 함께 리뷰하기 쉽게 만들며, 슬라이드 배경에는 `tibo.dog` 스토리 모드에서 TLA+가 잡아낸 버그 11건(`#943`, `#1080`, `#933`, `#1191`, `#988`, `#1094`, `#929`, `#1013` 등)이 표시됩니다.

### 8. 팀 월 11,000 PR과 0.5% 되돌림 비율 ([13:32](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=812s))

Grok Bot 팀 전체 지표는 다음과 같습니다([13:38](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=818s)–[14:22](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=862s)).

| 항목 | 6월 | 7월 | 8월 (8/11 출시) | 9월 | 10월 | 비고 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 팀 병합 PR 수 | 809 | 1,784 | 4,203 | 5,648 | 10,926 | 누적 23,370건 |
| 데스크톱 릴리스 수 (간격 중앙값) | — | — | 7회 (44시간) | 19회 (25시간) | 15회 (28시간) | 누적 41회 |
| PR 1건 이상 기여 인원 | 15명 | 48명 | 95명 | 163명 | 227명 | 10월: 1,000+ PR 1명, 100~999 PR 22명, 10~99 PR 77명, 2~9 PR 78명, 1 PR 49명 |
| 커밋 되돌림 비율 | 0.98% | 0.61% | 0.47% | 0.48% | 0.47% | PR 증가에도 약 0.5% 유지 |

5월 출시 시점과 발표 시점의 Electron 앱 성능 비교 슬라이드([14:55](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=895s))는 주요 반응 속도가 크게 빨라진 점과 함께 일부 리소스·지연 증가도 함께 보여 줍니다.

| 영역 | 측정 항목 | 5월 | 현재 | 변화 |
| --- | --- | ---: | ---: | ---: |
| startup | cold launch | 2,304 ms | 1,395 ms | -39% |
| startup | relaunch | 1,348 ms | 829 ms | -39% |
| startup | first paint, cold | 2,268 ms | 1,379 ms | -39% |
| typing | short chat, median | 3.8 ms | 2.8 ms | -26% |
| typing | long chat, median | 8.4 ms | 2.9 ms | -65% |
| typing | long chat, p90 | 9.7 ms | 3.4 ms | -65% |
| opening | settings | 112 ms | 92 ms | -18% |
| opening | long chat, cold | 153 ms | 165 ms | +8% |
| opening | long chat, warm | 138 ms | 86 ms | -38% |
| switching, resizing | to a short chat | 88 ms | 49 ms | -44% |
| switching, resizing | back to long chat | 105 ms | 63 ms | -40% |
| switching, resizing | resize the window | 3.0 ms | 6.9 ms | +130% |
| resources | memory, idle | 488 MiB | 545 MiB | +12% |
| resources | idle cpu | 0.40% | 0.80% | +100% |
| resources | js+css at startup | 2.0 MB | 7.7 MB | +285% |

슬라이드 하단에는 Electron 앱도 충분히 빨라질 수 있지만 한계는 있으며, Rust 재작성을 고민 중이라는 문구가 적혀 있습니다.

### 9. 소프트웨어 팩토리보다 기반이 먼저 ([15:11](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=911s))

**나쁜 내부 루프를 자동화하면 슬롭과 토큰 비용만 증폭됩니다.**
코드베이스 정리, 린트 규칙, 기존 안티패턴 제거, 검증 체계를 먼저 갖춘 뒤에야 외부 루프 자동화가 작동합니다([16:03](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=963s)).

기반이 갖춰진 뒤에는 Grok Bot(`x.ai/bot`)을 외부 루프로 삼아 X 피드백, Linear 티켓, Slack 메시지, 정기 스케줄(cron), Datadog/Sentry 알림을 계기로 Cursor 클라우드 에이전트를 수백~수천 개까지 실행합니다.
예시로 새 릴리스를 낼 때마다 `sandcastle` 에이전트가 Linux x64 `.deb` 빌드를 퍼징해 보고하는 스레드를 보여 줍니다([16:25](https://www.youtube.com/watch?v=O_zcc6Xl12g&t=985s)).
화면에는 중복 2쌍을 합친 뒤 총 50건의 버그(`NEW: 3건 [high 0, medium 2, low 1]`, `PRE-EXISTING: 47건 [high 1, medium 9, low 37]`, 답글 53개)가 정리되어 있으며, 빌드 버전·커밋 해시·내부 모듈명 두 곳은 모자이크 처리되어 확인할 수 없습니다.
에이전트는 여기서 찾은 버그마다 수정 PR을 열고 자동 병합까지 수행합니다.

## 함께 보면 좋은 영상

- [요즘 자꾸 뜨는 pstack 어설프게 말고 제대로 파헤쳐 보기 (u2oDdU6z4Bw)](u2oDdU6z4Bw-pstack-deep-dive.md): 이 강연보다 3주 앞서 공개된 한국어 분석 영상으로, `pstack`의 `SKILL.md` 구조와 Claude Code 실전 시연, 비용·강제력 한계를 자세히 다룹니다.
