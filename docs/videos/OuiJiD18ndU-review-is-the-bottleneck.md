# 리뷰가 병목이다 | 메타 시니어 엔지니어가 AI 코드를 리뷰하는 법 (리뷰 스킬 공개)

- 영상: [리뷰가 병목이다 | 메타 시니어 엔지니어가 AI 코드를 리뷰하는 법 (리뷰 스킬 공개)](https://www.youtube.com/watch?v=OuiJiD18ndU)
- 채널: 실밸개발자
- 업로드: 2026-12-04
- 길이: 21:18 (1,278초)
- 참고 저장소: [jha0313/skills_repo — pr-review-lite](https://github.com/jha0313/skills_repo/tree/main/pr-review-lite) (이전 편: [이해가 병목이다](https://youtu.be/G1JkA_W-dYM))
- 분석 근거: 한국어 자동 생성 자막(`ko-orig`), 유튜브 챕터 목록 및 영상 설명란 기준 정리 (화면 OCR과 원본 프레임 직접 대조는 생략함)

AI 에이전트가 PR을 생성하는 속도를 사람의 리뷰 속도가 따라가지 못하면서 코드 리뷰가 새로운 병목이 된 배경을 짚고, 좋은 코드 리뷰 순서를 에이전트 중심 시스템으로 옮기는 방법을 소개하는 영상입니다.
Meta에서의 운영 경험과 직접 만든 PR 리뷰 스킬(`pr-review-process`, `pr-reviewer`, 공개판 `pr-review-lite`)을 바탕으로 위험 등급 분류, Auto Merge, `REVIEW.md`·`LEARN.py`, PR 템플릿 구성을 설명합니다.

## 핵심 요약: 리뷰 병목을 푸는 3단계 아키텍처

진행자는 AI 시대 코드 리뷰 병목을 해결하는 첫 번째 조건으로 **사람이 봐야 하는 PR과 사람이 보지 않아도 되는 PR을 구분하는 것**을 꼽습니다([00:01](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1s), [07:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=455s)).
사람에게 가장 귀한 자원은 시간이므로 줄 단위 검토와 포맷·단순 버그 수정은 에이전트와 CI에 맡기고, 사람은 의도·필요성·설계(아키텍처)·도메인 테스트와 민감 영역 검토에 집중해야 합니다([04:38](https://www.youtube.com/watch?v=OuiJiD18ndU&t=278s), [09:36](https://www.youtube.com/watch?v=OuiJiD18ndU&t=576s)).
이를 시스템으로 옮긴 PR 리뷰 아키텍처는 로컬, GitHub, 배포 후(post-production) 세 단계로 나뉩니다([05:42](https://www.youtube.com/watch?v=OuiJiD18ndU&t=342s), [05:58](https://www.youtube.com/watch?v=OuiJiD18ndU&t=358s)).

```text
1. Local (Hook)  --> 로컬 테스트 + 로컬 리뷰 에이전트 실행 (PR 생성 전 사전 필터링)
2. GitHub (CI)   --> 위험 등급(risk score) 분류 + Codex 리뷰 + Auto Merge 또는 사람 리뷰(의도·아키텍처)
3. Post-Prod     --> 배포 후 에이전트 상시 모니터링 + 이슈 감지 시 자동 롤백 또는 forward fix
```

각 줄의 화살표(`-->`)는 해당 단계에서 실행하는 점검과 조치를 뜻합니다.
이 세 단계가 제대로 작동하려면 코드만 읽어서는 알 수 없는 팀의 암묵지와 장애 이력을 `REVIEW.md`에 담아 `LEARN.py`로 계속 갱신하고, PR 템플릿(`summary`, `test plan`, 스크린샷·화면 녹화)으로 검증 가능성을 높여야 합니다([10:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=635s), [15:45](https://www.youtube.com/watch?v=OuiJiD18ndU&t=945s)).

## 구간별 요약

### 1. 코드 리뷰가 새 병목인 이유와 에이전트 이전의 리뷰 ([00:00](https://www.youtube.com/watch?v=OuiJiD18ndU&t=0s)–[01:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=111s))

AI 에이전트가 PR을 만드는 속도를 사람이 리뷰하는 속도가 따라갈 수 없기 때문에 코드 리뷰가 AI 시대의 새로운 병목으로 자리 잡았습니다([00:37](https://www.youtube.com/watch?v=OuiJiD18ndU&t=37s)).
에이전트 이전 시대에는 코드 리뷰가 주니어가 시니어의 코드 작성법과 관례를 배우고, 시니어가 주니어의 실력을 끌어올리며, 설계와 코드 수준의 피드백을 주고받는 핵심 소통 창구였습니다([01:07](https://www.youtube.com/watch?v=OuiJiD18ndU&t=67s), [01:23](https://www.youtube.com/watch?v=OuiJiD18ndU&t=83s)).

### 2. 좋은 코드 리뷰의 순서: 의도·필요성·설계·도메인 테스트 ([01:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=111s)–[05:42](https://www.youtube.com/watch?v=OuiJiD18ndU&t=342s))

진행자는 좋은 코드 리뷰 순서를 ① 의도 → ② 필요성 → ③ 설계 → ④ 코드(문법·버그) → ⑤ 머지 전 테스트로 정리합니다([01:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=111s), [02:07](https://www.youtube.com/watch?v=OuiJiD18ndU&t=127s)).

- 의도 ([01:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=111s)): 에이전트 PR이 늘어날수록 가장 먼저 확인해야 할 항목입니다.
  사용자 입장에서 어떤 문제를 해결해야 하는지와 왜 지금 이 변경을 해야 하는지를 PR 요약(`summary`)에서 확인합니다([02:23](https://www.youtube.com/watch?v=OuiJiD18ndU&t=143s), [02:39](https://www.youtube.com/watch?v=OuiJiD18ndU&t=159s)).
- 필요성 ([03:16](https://www.youtube.com/watch?v=OuiJiD18ndU&t=196s)): 의도를 파악한 뒤 변경이 정말 필요한지 따집니다.
  문제 해결에 꼭 필요한 구간과 덜 필요하거나 불필요한 구간을 갈라 나중에 빼거나 다시 검토하도록 코멘트를 남깁니다([03:16](https://www.youtube.com/watch?v=OuiJiD18ndU&t=196s), [03:32](https://www.youtube.com/watch?v=OuiJiD18ndU&t=212s)).
- 설계 ([03:47](https://www.youtube.com/watch?v=OuiJiD18ndU&t=227s)): 프로덕션에서 이미 동작하는 서비스의 인터페이스·아키텍처·설계 원칙을 위반하거나 안티 패턴을 넣지 않았는지 봅니다([03:47](https://www.youtube.com/watch?v=OuiJiD18ndU&t=227s), [04:04](https://www.youtube.com/watch?v=OuiJiD18ndU&t=244s)).
  설계를 어기며 증상만 가리는 임시 패치 코드가 쌓이면 코드베이스의 아키텍처가 쉽게 무너집니다([04:04](https://www.youtube.com/watch?v=OuiJiD18ndU&t=244s), [04:19](https://www.youtube.com/watch?v=OuiJiD18ndU&t=259s)).
- 코드와 도메인 테스트 ([04:38](https://www.youtube.com/watch?v=OuiJiD18ndU&t=278s)): 큰 그림을 확인한 뒤 놓친 조건·버그·문법·포맷 같은 줄 단위 검토는 사람이 아니라 에이전트, 린트, CI 테스트가 맡습니다([04:38](https://www.youtube.com/watch?v=OuiJiD18ndU&t=278s)).
  사람은 단순 단위 테스트가 아니라 도메인 지식이 있어야 알 수 있는 테스트가 빠지지 않았는지 확인하고 추가 테스트를 요청한 뒤 배포합니다([04:54](https://www.youtube.com/watch?v=OuiJiD18ndU&t=294s), [05:09](https://www.youtube.com/watch?v=OuiJiD18ndU&t=309s)).

### 3. PR 리뷰 아키텍처: 로컬·GitHub·배포 후 ([05:42](https://www.youtube.com/watch?v=OuiJiD18ndU&t=342s)–[10:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=635s))

- 1단계 로컬 리뷰(훅) ([05:58](https://www.youtube.com/watch?v=OuiJiD18ndU&t=358s)): 코드를 수정한 뒤 로컬 테스트와 로컬 리뷰 에이전트를 반드시 돌리고 PR을 올리도록 훅으로 지정합니다([05:58](https://www.youtube.com/watch?v=OuiJiD18ndU&t=358s), [06:32](https://www.youtube.com/watch?v=OuiJiD18ndU&t=392s)).
  로컬 리뷰 없이 PR을 올리면 이후 리뷰 단계에서 더 많은 오류가 발견돼 사람과 에이전트의 시간을 모두 소모합니다([06:15](https://www.youtube.com/watch?v=OuiJiD18ndU&t=375s)).
- 2단계 GitHub 리뷰, 위험 등급과 Auto Merge ([06:32](https://www.youtube.com/watch?v=OuiJiD18ndU&t=392s), [07:01](https://www.youtube.com/watch?v=OuiJiD18ndU&t=421s)): PR이 올라가면 OpenAI API 기반 Codex 리뷰(회사 내부에서는 별도 도구 연동)가 실행됩니다([06:32](https://www.youtube.com/watch?v=OuiJiD18ndU&t=392s), [06:48](https://www.youtube.com/watch?v=OuiJiD18ndU&t=408s)).
  워크플로가 가장 먼저 하는 일은 스크립트나 코드로 PR의 위험 등급(risk score)을 매기는 것입니다([06:48](https://www.youtube.com/watch?v=OuiJiD18ndU&t=408s), [07:03](https://www.youtube.com/watch?v=OuiJiD18ndU&t=423s)).
  서비스 장애를 자주 일으키거나 영향 범위가 넓은 파일인지, 새 대시보드 추가처럼 위험도가 낮은 파일인지에 따라 등급을 나눕니다([07:03](https://www.youtube.com/watch?v=OuiJiD18ndU&t=423s), [07:20](https://www.youtube.com/watch?v=OuiJiD18ndU&t=440s)).
  Auto Merge 가능한 PR은 사람이 일일이 보지 않고 바로 배포하며, 신뢰할 만한 위험 등급 시스템이 있다는 전제 아래 Meta에서도 Auto Merge를 매우 많이 사용합니다([07:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=455s), [07:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=471s)).
  **위험 등급 시스템을 먼저 구축하지 않으면 에이전트 모델이 좋아져도 리뷰 병목 때문에 회사가 속도 향상의 이점을 얻지 못합니다([08:07](https://www.youtube.com/watch?v=OuiJiD18ndU&t=487s), [08:23](https://www.youtube.com/watch?v=OuiJiD18ndU&t=503s)).**
- Auto Merge가 안 되는 PR ([08:30](https://www.youtube.com/watch?v=OuiJiD18ndU&t=510s)): Auto Merge 대상 PR도 Codex 리뷰가 돌아 인라인 코멘트를 달고 에이전트가 반복 수정한 뒤 머지합니다([08:31](https://www.youtube.com/watch?v=OuiJiD18ndU&t=511s)).
  Auto Merge가 불가능한 PR에서는 리뷰 에이전트가 먼저 의도를 파악해 알려 주고, 의도가 불분명하면 별도로 표시해 PR 작성자에게 되돌립니다([09:03](https://www.youtube.com/watch?v=OuiJiD18ndU&t=543s), [09:18](https://www.youtube.com/watch?v=OuiJiD18ndU&t=558s)).
  사람은 의도와 아키텍처만 확인하고, 인라인 코멘트는 에이전트끼리 주고받으며 수정하게 맡깁니다([09:18](https://www.youtube.com/watch?v=OuiJiD18ndU&t=558s), [09:36](https://www.youtube.com/watch?v=OuiJiD18ndU&t=576s)).
- 3단계 배포 후 검증 ([09:50](https://www.youtube.com/watch?v=OuiJiD18ndU&t=590s)): 배포 뒤에는 에이전트가 상시 모니터링하며 알림(alert)이나 장애가 감지되면 자동으로 롤백하거나 forward fix를 수행합니다([09:50](https://www.youtube.com/watch?v=OuiJiD18ndU&t=590s), [10:05](https://www.youtube.com/watch?v=OuiJiD18ndU&t=605s)).
  위험도가 큰 변경은 배포 후 코드 수정 없이 기능을 끌 수 있는 feature gate로 감싸 빠르게 롤백할 수 있게 구성하는 것이 중요합니다([10:05](https://www.youtube.com/watch?v=OuiJiD18ndU&t=605s), [10:22](https://www.youtube.com/watch?v=OuiJiD18ndU&t=622s)).

### 4. `REVIEW.md`와 `LEARN.py`: 팀의 암묵지를 컨텍스트로 ([10:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=635s), [15:11](https://www.youtube.com/watch?v=OuiJiD18ndU&t=911s))

Claude Code 플러그인이나 Codex 같은 리뷰 스킬은 기본 상태에서 해당 코드베이스의 가이드와 규칙, 즉 컨텍스트가 없다는 한계가 있습니다([10:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=635s), [10:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=651s)).
신입이나 주니어의 리뷰와 팀 도메인 지식을 가진 시니어의 리뷰가 다른 이유도 같은 컨텍스트 차이에서 비롯됩니다([11:07](https://www.youtube.com/watch?v=OuiJiD18ndU&t=667s), [11:22](https://www.youtube.com/watch?v=OuiJiD18ndU&t=682s)).

진행자는 코드베이스와 과거 PR을 수집해 서비스 장애 패턴, 특정 파일을 수정했을 때 발생했던 이슈, 반드시 실행해야 하는 테스트처럼 코드를 봐도 알 수 없는 팀의 암묵지를 `REVIEW.md`에 정리합니다([10:51](https://www.youtube.com/watch?v=OuiJiD18ndU&t=651s), [11:22](https://www.youtube.com/watch?v=OuiJiD18ndU&t=682s)).
`LEARN.py` 스크립트는 `REVIEW.md`가 없는 초기 상태에서 파일을 생성하고, 매일 PR이 머지되거나 장애가 발생할 때마다 `REVIEW.md`에 내용을 누적해 갱신합니다([11:38](https://www.youtube.com/watch?v=OuiJiD18ndU&t=698s), [11:54](https://www.youtube.com/watch?v=OuiJiD18ndU&t=714s)).
이렇게 갱신된 `REVIEW.md`는 로컬과 GitHub 리뷰 에이전트가 반드시 읽어야 하는 핵심 컨텍스트가 됩니다([12:10](https://www.youtube.com/watch?v=OuiJiD18ndU&t=730s)).

사이드 프로젝트의 `REVIEW.md` 예시에는 관리자 사용 현황 집계 계산 방식, 데이터 처리 컨벤션, 과거에 있었던 일과 근거 같은 암묵지가 정리돼 있습니다([15:11](https://www.youtube.com/watch?v=OuiJiD18ndU&t=911s), [15:27](https://www.youtube.com/watch?v=OuiJiD18ndU&t=927s)).

### 5. 스킬 저장소와 실제 PR 화면 (`pr-review-process`, `pr-reviewer`, `pr-review-lite`) ([12:29](https://www.youtube.com/watch?v=OuiJiD18ndU&t=749s), [13:14](https://www.youtube.com/watch?v=OuiJiD18ndU&t=794s))

진행자는 개인화된 비공개 스킬 저장소와, 외부에서 가볍게 쓰기 쉽도록 정리한 공개 저장소(`pr-review-lite`)를 나누어 운영합니다([12:29](https://www.youtube.com/watch?v=OuiJiD18ndU&t=749s), [12:46](https://www.youtube.com/watch?v=OuiJiD18ndU&t=766s)).
스킬은 초기 설정과 실제 리뷰 두 역할로 나뉘어 있습니다([12:46](https://www.youtube.com/watch?v=OuiJiD18ndU&t=766s), [14:18](https://www.youtube.com/watch?v=OuiJiD18ndU&t=858s), [14:50](https://www.youtube.com/watch?v=OuiJiD18ndU&t=890s)).

- `pr-review-process`: GitHub Actions 워크플로, 위험 점수 계산, 리뷰 게이트, 외부 실행 연동, 설치·게이트·리뷰·CI 스크립트를 저장소에 설정하는 스킬입니다([13:02](https://www.youtube.com/watch?v=OuiJiD18ndU&t=782s), [14:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=875s)).
- `pr-reviewer`: `REVIEW.md`를 읽고 내 코드베이스를 아는 시니어 리뷰어처럼 실제 PR을 검토하는 스킬입니다([14:50](https://www.youtube.com/watch?v=OuiJiD18ndU&t=890s)).

실제 PR 시연 화면에서는 Codex 리뷰 에이전트가 위험 등급 `Orange`("머지 후 재검토" 안내)를 매기고 의도, 아키텍처 안티 패턴 여부, 테스트 상태, 인라인 코멘트를 점검합니다([13:15](https://www.youtube.com/watch?v=OuiJiD18ndU&t=795s), [13:30](https://www.youtube.com/watch?v=OuiJiD18ndU&t=810s)).
진행자의 개인 프로젝트에서는 `Label Risk Medium`(`Orange`) 수준이면 high risk가 아닌 이상 Auto Merge가 실행되도록 설정했습니다([13:47](https://www.youtube.com/watch?v=OuiJiD18ndU&t=827s)).
다만 큰 금액이 오가는 회사 프로덕션 환경에서는 조직의 위험 허용도에 맞게 기준을 더 보수적으로 조정해야 합니다([14:03](https://www.youtube.com/watch?v=OuiJiD18ndU&t=843s), [14:18](https://www.youtube.com/watch?v=OuiJiD18ndU&t=858s)).

### 6. PR 템플릿, `test plan`, 시각 증거와 사람이 꼭 봐야 할 PR ([15:45](https://www.youtube.com/watch?v=OuiJiD18ndU&t=945s), [16:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=995s))

- PR 템플릿과 `test plan` ([15:45](https://www.youtube.com/watch?v=OuiJiD18ndU&t=945s)): PR이 항상 같은 구조(`PR summary`, `test plan`)를 따르도록 템플릿을 쓰면 에이전트가 맥락을 빠르게 파악해 시간을 효율적으로 쓸 수 있습니다([15:46](https://www.youtube.com/watch?v=OuiJiD18ndU&t=946s), [16:02](https://www.youtube.com/watch?v=OuiJiD18ndU&t=962s)).
  특히 `test plan` 섹션에 도메인 테스트 명령이 포함돼 있는지가 에이전트의 자동 검증 가능 여부를 가르며, 더 근본적으로는 이를 CI에 미리 넣어 자동으로 실행되게 해야 합니다([16:02](https://www.youtube.com/watch?v=OuiJiD18ndU&t=962s), [16:18](https://www.youtube.com/watch?v=OuiJiD18ndU&t=978s)).
- 스크린샷과 화면 녹화 ([16:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=995s)): UI·프론트엔드 변경은 스크린샷과 화면 녹화를 첨부하면 코드를 직접 보지 않고도 직관적으로 동작을 리뷰할 수 있습니다([16:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=995s), [16:52](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1012s)).
- 사람이 꼭 봐야 할 PR ([16:52](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1012s)): UI·프론트엔드보다 백엔드 핵심 로직, 인프라, 결제, 로그인·인증(authentication), 과거 장애가 잦았던 민감 영역은 아직 사람이 어느 정도 직접 훑어볼 필요가 있습니다([16:52](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1012s), [17:08](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1028s), [17:23](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1043s)).
  진행자 본인도 개발할 때는 코드를 보지 않지만 리뷰할 때는 아키텍처와 민감 코드를 일부 확인하며, 최근에는 에이전트가 자신의 의도를 제대로 파악했는지 4가지 영역(known-known, unknown-unknown 등)으로 나누어 점검하는 방식도 쓰고 있다고 덧붙입니다([17:39](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1059s), [18:13](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1093s)).

### 7. 팀에서 먼저 정할 것과 다음 병목: 입력 ([18:31](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1111s), [20:08](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1208s))

팀에서 가장 먼저 합의할 일은 사람이 검토할 PR과 시스템이 넘길 PR의 기준을 정하는 것입니다([18:47](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1127s)).
AI 시대 사람의 역할은 좋은 시스템과 하네스를 설계하는 것이며, 그 토대가 되는 가이드·프로세스·프레임워크는 AI 이전 시대의 회사 문서와 책에 이미 많이 축적돼 있습니다([19:04](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1144s), [19:20](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1160s), [19:35](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1175s)).
진행자는 빠르게 배우는 "학습 민첩성"을 AI 시대의 핵심 덕목으로 꼽으며([19:53](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1193s)), 1편 "이해가 병목이다"(출력 이해)와 2편 "리뷰가 병목이다"(코드 리뷰 시스템화)에 이어 다음 병목은 작업 시작 단계의 입력(좋은 프롬프트·의도·전략을 시스템으로 전달하는 방법)이라고 예고하며 마무리합니다([20:08](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1208s), [20:24](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1224s)).

## `engineering-principles`의 `review-changes` 스킬과 연결되는 핵심 원칙

| 영상의 핵심 개념 | `review-changes` 스킬과 연결되는 검토 기준 |
| --- | --- |
| 리뷰 순서: 의도 → 필요성 → 설계 → 도메인 테스트 | diff를 줄 단위로 훑기 전에 변경 의도, 범위의 필요성(불필요한 변경 분리), 기존 아키텍처·인터페이스 위반(임시 패치·안티 패턴) 여부를 먼저 판정합니다. |
| 위험 등급 분류와 리뷰 깊이 차등화 | 변경 파일의 영향 범위, 장애 이력, 민감 영역(결제·로그인·인증·인프라·백엔드 핵심 로직)에 따라 위험도를 구분하고 고위험 변경에 검토 깊이를 집중합니다. |
| 줄 단위 자동화와 역할 분리 | 문법·포맷·단순 버그·인라인 수정은 린트·CI·로컬 훅·에이전트 루프에 위임하고, 사람 리뷰어는 아키텍처와 도메인 지식 기반 테스트 누락 확인에 집중합니다. |
| `REVIEW.md`와 `LEARN.py` 기반 암묵지 축적 | 코드만 보고 알 수 없는 장애 패턴, 필수 실행 테스트, 도메인 컨벤션을 리뷰 컨텍스트 문서로 유지하고 PR·장애 이력에 따라 지속적으로 갱신합니다. |
| PR 템플릿, `test plan`, 시각 증거 | PR 요약에 의도를 명시하고, 실행 가능한 도메인 테스트 명령(가능하면 CI 연동)과 UI 변경 시 스크린샷·화면 녹화를 포함해 검증 비용을 낮춥니다. |
| feature gate와 배포 후 안전망 | 머지 전 수동 검토에만 의존하지 않고, 고위험 변경은 feature gate로 보호하며 배포 후 모니터링·롤백·forward fix 경로까지 함께 점검합니다. |

## 미확인 / 주의 항목

- 화면 직접 대조 생략: `pr-review-process`와 `pr-reviewer`의 실제 `SKILL.md` 원문, GitHub Actions 워크플로 설정, `REVIEW.md` 예시 전문은 화면 OCR·프레임 대조를 수행하지 않아 발화와 설명란에 나온 범위만 정리했습니다.
- 위험 등급 전체 색상 표기: 발화에서는 `Orange`, `Label Risk Medium`, `high risk`가 직접 언급되며, 나머지 등급(예: Green·Red)의 정확한 명칭과 점수 기준은 화면 확인이 필요합니다([13:15](https://www.youtube.com/watch?v=OuiJiD18ndU&t=795s)–[14:03](https://www.youtube.com/watch?v=OuiJiD18ndU&t=843s)).
- Codex 모델명(`6.2 솔로`, [06:48](https://www.youtube.com/watch?v=OuiJiD18ndU&t=408s)): 자동 생성 자막에 "6.2 솔로"로 기록됐으나 실제 모델 식별자는 화면 확인이 필요합니다.
- 자동 자막 오인식 추정 표현: 자막의 "슬로우"([04:04](https://www.youtube.com/watch?v=OuiJiD18ndU&t=244s)), "VM 등급"([08:30](https://www.youtube.com/watch?v=OuiJiD18ndU&t=510s)), "유출"([15:46](https://www.youtube.com/watch?v=OuiJiD18ndU&t=946s)), "CIA"([16:18](https://www.youtube.com/watch?v=OuiJiD18ndU&t=978s))는 문맥상 각각 `slop`, 위험 등급, 유추, CI로 해석해 정리했습니다.
- 미확인 고유명사: `REVIEW.md` 예시로 언급된 프로젝트명("오토클릭", [15:27](https://www.youtube.com/watch?v=OuiJiD18ndU&t=927s))과 "학습 민첩성"을 언급한 인물명("이면선 님", [19:53](https://www.youtube.com/watch?v=OuiJiD18ndU&t=1193s))은 자동 자막 표기 그대로이며 정확한 철자는 화면·외부 확인이 필요합니다.
- `LEARN.py` 표기: 자막에는 "런 닷 파일"로 인식됐으나 영상 설명란과 챕터 제목의 `LEARN.py` 표기를 따랐습니다([11:38](https://www.youtube.com/watch?v=OuiJiD18ndU&t=698s)).
