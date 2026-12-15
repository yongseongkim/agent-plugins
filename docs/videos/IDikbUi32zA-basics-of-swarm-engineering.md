# Basics of Swarm Engineering | Build your first agent swarm

- 영상: [Basics of Swarm Engineering | Build your first agent swarm](https://www.youtube.com/watch?v=IDikbUi32zA)
- 채널: Vizuara (설명란 기준 강연자 Rajat Dandekar)
- 업로드: 2026-12-04
- 길이: 1:05:10 (3,910초)
- 참고 링크: [강의 정리 페이지](https://build-your-first-agent-swarm.vercel.app) · [실험 코드](https://github.com/RajatDandekar/build-your-first-agent-swarm) · [Hugging Face "Scaling Swarms to Thousands of Agents"](https://huggingface.co/spaces/HuggingFaceSwarms/scaling-swarms) · [semantic collapse 논문](https://arxiv.org/abs/2605.17193)
- 분석 근거: 로컬 Whisper(`mlx-community/whisper-large-v3-turbo`) 전사를 360p 영상의 OCR·원본 프레임과 대조해 정리 (업로더 자막이 없고, 자동 자막은 YouTube가 PO(Proof of Origin) 토큰을 요구해 받지 못함)

Hugging Face가 에이전트 1,000개로 규칙 기반 챗봇 PyBot을 만든 과정을 해설하고, 강연자가 에이전트 10개로 직접 돌린 실험 결과를 덧붙인 라이브 웨비나입니다.
`engineering-principles`의 병렬 위임 기준과 숨긴 평가셋 기준이 강의의 어느 장면에서 나왔는지, 영상 속 수치 가운데 무엇이 측정값이고 무엇이 출처마다 다른지 확인할 때 읽습니다.

## 핵심 요약

강연자는 메인 에이전트가 서브에이전트를 스스로 띄우는 구조와 에이전트 스웜(swarm)을 구분합니다.
스웜은 사람이 에이전트를 골라 각자의 컨테이너에서 병렬로 돌리는 방식입니다([03:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=190s)).
스웜의 에이전트들은 main branch, 메시지 보드, 테스트 대화, 모델 서버를 공유합니다([36:16](https://www.youtube.com/watch?v=IDikbUi32zA&t=2176s)).
Hugging Face 실험에서 효과가 있었던 조율 방식은 "PR의 봇이 main 봇을 이겨야만 병합한다"는 규칙이었습니다([18:09](https://www.youtube.com/watch?v=IDikbUi32zA&t=1089s)).
이 규칙으로 PyBot은 일상 대화 평가에서 승률 26.7%에 도달했고, interviewer·hierarchy·flat 방식은 5.0–8.2%에 그쳤습니다([18:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=1100s)).
에이전트를 늘려도 병합되는 변경 수는 병합 검사(merge check)가 정합니다.
강연자의 계산으로는 병합 검사가 1건에 25분이 걸리고 한 번에 1건만 검사해, 에이전트 10개가 병합하는 변경은 시간당 1.94건입니다([52:38](https://www.youtube.com/watch?v=IDikbUi32zA&t=3158s)).
강연자의 실험에서 에이전트 10개가 고친 하네스 nib은 에이전트가 점수를 보는 연습 과제에서 53.4%로 오픈소스 하네스 Pi(55.6%)에 가까웠습니다.
에이전트가 보지 못하는 숨긴 과제에서는 43.2%로 Pi(57.5%)보다 14.3%p 낮았습니다([59:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=3550s)).

## 구간별 요약

### 1. 스웜의 정의 ([01:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=75s)–[03:28](https://www.youtube.com/watch?v=IDikbUi32zA&t=208s))

- 강연자도 Claude·Codex 하네스에서 에이전트 100–200개를 돌려 봤지만, 메인 에이전트가 서브에이전트를 띄우는 구조라 스웜이 아니라고 말합니다.
- 강연자는 사람이 에이전트를 직접 골라 별도 컨테이너에 배치하고 병렬로 돌리는 방식을 스웜이라고 정의합니다([03:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=190s)).

### 2. PyBot 데모와 문제 제기 ([03:28](https://www.youtube.com/watch?v=IDikbUi32zA&t=208s)–[12:08](https://www.youtube.com/watch?v=IDikbUi32zA&t=728s))

- PyBot은 LLM 없이 "if-else branches, regex patterns and lookup tables"로만 만든 Python 챗봇입니다([05:55](https://www.youtube.com/watch?v=IDikbUi32zA&t=355s)).
- 에이전트들이 PyBot의 코드 640,000줄(화면 표기 "6,40,000")을 작성했습니다.
- 강연자는 에이전트가 1,000개면 하네스와 구독도 1,000개가 필요한지, 에이전트끼리 어떻게 소통하는지를 묻습니다.
- 강연자는 에이전트 스웜이 주목받은 계기로 Anthropic의 "C compiler with a team of parallel Claudes"를 꼽습니다([09:45](https://www.youtube.com/watch?v=IDikbUi32zA&t=585s)).

### 3. 목표 정의 ([12:08](https://www.youtube.com/watch?v=IDikbUi32zA&t=728s)–[17:12](https://www.youtube.com/watch?v=IDikbUi32zA&t=1032s))

- Hugging Face는 봇을 Understanding engine, Memory store, Knowledge base, Response composer 네 부분으로 나눴습니다([13:30](https://www.youtube.com/watch?v=IDikbUi32zA&t=810s)).
- 에이전트 1,000개에 좋은 답이 무엇인지 알리는 방법은 세 가지입니다([14:16](https://www.youtube.com/watch?v=IDikbUi32zA&t=856s)).
  1. 목표 프롬프트: 모든 에이전트가 같은 프롬프트를 받습니다.
     프롬프트는 봇이 친구처럼 "directly, concretely, warmly" 답하고 사용자가 한 말을 기억하도록 요구합니다.
  2. style guide: 점수 대신 좋은 답변 예시와 예시 대화를 담은 Markdown 파일을 줍니다([15:24](https://www.youtube.com/watch?v=IDikbUi32zA&t=924s)).
  3. lane: 에이전트 그룹마다 영역(lane) 하나를 맡습니다.
     lane 안에서는 에이전트 2–4개가 팀을 이뤄 cooking·money·spelling 같은 좁은 주제를 맡습니다.
     프롬프트는 "a team owns an outcome and not a file"을 강조합니다([16:11](https://www.youtube.com/watch?v=IDikbUi32zA&t=971s)).

### 4. 병합 규칙 ([17:12](https://www.youtube.com/watch?v=IDikbUi32zA&t=1032s)–[19:27](https://www.youtube.com/watch?v=IDikbUi32zA&t=1167s))

- 강연자는 에이전트끼리 PR을 리뷰해 승인하는 방식은 승인과 거절이 뒤섞여 혼란스러웠다고 말합니다.
- 투표, 3단계 관리자, 팀, interviewer, hierarchy도 시도한 방식으로 꼽습니다.
- 효과가 있었던 규칙은 "A pull request may merge only if its bot beats the main branch"입니다([18:09](https://www.youtube.com/watch?v=IDikbUi32zA&t=1089s)).
- 비교 막대그래프의 방식별 승률은 interviewer 5.0%, hierarchy 7.4%, flat 8.2%, PyBot 26.7%(7,398 versions, 214 h)입니다([18:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=1100s)).
  승률을 재는 방법은 5번 구간에 나옵니다.

### 5. 평가 ([19:27](https://www.youtube.com/watch?v=IDikbUi32zA&t=1167s)–[27:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=1635s))

- 테스트셋은 Hugging Face의 SmolTalkBench입니다([19:55](https://www.youtube.com/watch?v=IDikbUi32zA&t=1195s)).
- 일상 대화 1,000개마다 심사 모델(LLM judge)이 PyBot의 답과 데이터셋의 참조 답 중 나은 쪽을 고릅니다.
  PyBot의 답이 뽑힌 비율이 승률입니다.
- PyBot은 267승 733패로 승률 26.7%입니다([23:30](https://www.youtube.com/watch?v=IDikbUi32zA&t=1410s)).
- 같은 평가에서 SmolLM-135M은 10.1%, SmolLM-360M은 26.6%, SmolLM-1.7B는 40.6%입니다([23:45](https://www.youtube.com/watch?v=IDikbUi32zA&t=1425s)).
- 26.7%에 이르기까지 PyBot 7,398개 버전을 평가했고 214시간이 걸렸습니다([26:05](https://www.youtube.com/watch?v=IDikbUi32zA&t=1565s)).

### 6. 기계 구성과 비용 ([27:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=1635s)–[39:33](https://www.youtube.com/watch?v=IDikbUi32zA&t=2373s))

- 강연자가 든 예로, 에이전트마다 Claude 같은 유료 하네스를 구독하면 월 $20 × 에이전트 수만큼 비용이 듭니다([29:55](https://www.youtube.com/watch?v=IDikbUi32zA&t=1795s)).
- 그래서 오픈소스 하네스 Pi와 오픈소스 모델을 쓰고, 모델을 올릴 GPU만 시간 단위로 빌립니다([31:09](https://www.youtube.com/watch?v=IDikbUi32zA&t=1869s)).
- Hugging Face는 Legion이라는 도구로 에이전트를 띄우고 관리합니다.
  Legion의 Controller가 Worker job 108개를 관리하고, Worker job 하나가 에이전트 8–12개를 각자의 sandbox에서 돌립니다([33:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=2000s)).
- 모든 에이전트가 모델 서버 하나를 호출합니다.
  이 서버는 GPU 8개짜리 노드에서 vLLM으로 DeepSeek V4.1 Flash(발화 기준 표기)를 서빙합니다([32:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=1960s)).
- 에이전트가 공유하는 것은 main branch, 메시지 보드(Slack과 비슷한 에이전트용 채팅), 테스트 대화, 모델 서버 네 가지입니다([36:16](https://www.youtube.com/watch?v=IDikbUi32zA&t=2176s)).

### 7. 단계적 투입 ([39:33](https://www.youtube.com/watch?v=IDikbUi32zA&t=2373s)–[42:46](https://www.youtube.com/watch?v=IDikbUi32zA&t=2566s))

- Hugging Face는 에이전트를 네 차례(wave)에 걸쳐 234 → 336 → 524 → 1,000개로 늘렸습니다([39:50](https://www.youtube.com/watch?v=IDikbUi32zA&t=2390s)).
- 차례마다 새 컨테이너를 받을 만큼 모델 서버와 CPU에 여유가 있는지 확인했습니다.
- 도중에 PR 대기열을 관리하는 steward lane을 추가했습니다.
- 강연자는 한꺼번에 투입하면 에이전트들이 같은 생각을 내놓는다고 설명합니다.
  학생 30명에게 동시에 물으면 가장 먼저 떠오른 답의 복사본 30개를 받는다는 비유를 듭니다.

### 8. 에이전트 간 소통 ([42:46](https://www.youtube.com/watch?v=IDikbUi32zA&t=2566s)–[50:56](https://www.youtube.com/watch?v=IDikbUi32zA&t=3056s))

- 강연자가 소개한 논문(Kong 외, arXiv 2605.17193)은 같은 모델 3개가 과제·역할·외부 정보 없이 1,000라운드 대화하게 했습니다([43:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=2620s)).
- 대화에서 새 단어는 계속 나오지만 의미는 제자리였습니다.
  대화가 처음 의미에서 멀어진 정도(0이면 처음과 같은 의미)는 마지막 500라운드 평균 0.19였습니다([44:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=2680s)).
  논문은 이 현상을 semantic collapse라고 부릅니다.
- PyBot 스웜의 메시지 175,470개 중 75%는 다른 에이전트가 연 스레드에 단 답글입니다.
- 그러나 스레드를 여는 글 28,900개 중 다른 에이전트의 답을 받은 것은 28%입니다([48:50](https://www.youtube.com/watch?v=IDikbUi32zA&t=2930s)).

### 9. 처리량과 병목 ([50:56](https://www.youtube.com/watch?v=IDikbUi32zA&t=3056s)–[55:07](https://www.youtube.com/watch?v=IDikbUi32zA&t=3307s))

- 강연자는 에이전트 수에 따른 처리량을 직접 계산합니다.
  에이전트 1개가 혼자 시간당 변경 약 0.7건을 제안한다고 두면, 10개는 단순 계산으로 7건입니다([51:25](https://www.youtube.com/watch?v=IDikbUi32zA&t=3085s)).
- 그러나 모든 변경은 병합 검사를 거치고, 병합 검사는 1건에 25분이 걸리며 한 번에 1건만 검사합니다.
  그래서 병합은 시간당 최대 2.4건입니다([52:05](https://www.youtube.com/watch?v=IDikbUi32zA&t=3125s)).
- 강연자의 계산으로는 에이전트 10개가 시간당 1.94건을 병합합니다([52:38](https://www.youtube.com/watch?v=IDikbUi32zA&t=3158s)).
- 강연자는 Hugging Face 스웜에서 먼저 막힌 곳이 GPU가 아니라 git과 병합 검사였다고 말합니다([54:08](https://www.youtube.com/watch?v=IDikbUi32zA&t=3248s)).
  대응은 세 가지입니다([54:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=3280s)).
  1. 서버가 rebase합니다.
     에이전트는 병합만 요청하고, 서버가 PR을 rebase하고 테스트한 뒤 병합합니다.
  2. 실제 충돌은 위치를 알립니다.
     두 PR이 같은 줄을 바꾸면 서버가 병합을 거부하고, 충돌한 파일 목록을 작성자에게 알립니다.
  3. test deck에는 union merge를 씁니다.

### 10. 강연자의 10-에이전트 실험 ([58:29](https://www.youtube.com/watch?v=IDikbUi32zA&t=3509s)–[1:01:44](https://www.youtube.com/watch?v=IDikbUi32zA&t=3704s))

- 에이전트 10개가 227줄짜리 코딩 하네스 nib을 고쳐 가며 Pi보다 높은 점수를 내려 했습니다([59:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=3550s)).
- 연습 과제는 에이전트가 점수를 볼 수 있습니다.
  연습 과제 통과율은 nib의 main 브랜치가 53.4%, Pi가 55.6%였습니다.
- 숨긴 과제 27개는 에이전트가 볼 수 없습니다.
  숨긴 과제 통과율은 시작 시점 30.9%에서 43.2%로 올랐지만 Pi는 57.5%였습니다.
  이 점수는 81회 중 35회만 실행한 시점의 값입니다.
- 병합 기준은 "81 to 117 test runs per change, must beat main by 6 points"였고, 병합 검사는 변경 27건 중 3건을 통과시켰습니다([1:01:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=3675s)).
- 결과 PDF는 교훈 다섯 가지를 적습니다([1:01:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=3680s)).
  - "Build the exam before the swarm.": 어떤 개선이 가능한지는 평가가 정합니다.
  - "Keep one exam hidden.": 연습 과제에서는 Pi와 비슷해 보였지만 숨긴 과제에서는 그렇지 않았습니다.
  - "Ask for tested changes, not posts.": 에이전트는 지시를 글자 그대로 따릅니다.
  - "Give different agents different lists.": 같은 목록을 받은 같은 모델은 같은 아이디어를 냅니다.
  - "Show them a better example.": 후반의 좋은 아이디어는 Pi의 동작 방식을 읽고 나서 나왔습니다.

## `engineering-principles` 스킬과 연결되는 원칙

강의 내용 중 `engineering-principles` 스킬의 기준이 된 것을 정리했습니다.

| 영상 핵심 내용 | 연결되는 스킬과 원칙 | 기대 효과 |
| --- | --- | --- |
| "Give different agents different lists", semantic collapse | `harness-discipline`: 병렬 위임마다 서로 다른 관점·체크리스트·가설을 배정합니다. `review-changes`: 리뷰를 여럿에게 맡길 때 관점을 하나씩 나눠 줍니다. | 같은 지시를 복제해 같은 결론을 여러 번 받는 낭비 방지 |
| "a team owns an outcome and not a file" | `harness-discipline`: 일을 결과 단위로 나누고, 위임마다 결과를 확인할 기준을 함께 넘깁니다. | 파일은 고쳤지만 결과는 아무도 확인하지 않는 상황 방지 |
| 병합 검사가 1건에 25분, 한 번에 1건이면 병합은 시간당 최대 2.4건 | `harness-discipline`: 위임 수를 늘리기 전에 검증·병합 단계가 시간당 몇 건을 끝낼 수 있는지 계산합니다. | 검증 속도를 넘는 위임으로 대기만 늘어나는 문제 방지 |
| "Build the exam before the swarm", "Keep one exam hidden" | `verify-and-measure`: 평가셋을 먼저 정하고, 반복 개선하는 에이전트가 볼 수 없는 평가셋의 점수를 따로 보고합니다. | 보이는 평가에 맞춘 개선을 실제 개선으로 착각하는 문제 방지 |
| "Ask for tested changes, not posts" | `verify-and-measure`의 "서브에이전트의 요약 보고는 완료 근거가 아니다"가 같은 원칙입니다. | 보고 글만 받고 완료로 판단하는 문제 방지 |

## 미확인 / 주의 사항

- 강연자 실험 점수는 출처마다 다릅니다.
  - 점수판 화면([59:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=3550s)): Dec 1 03:55 PM 기준 숨긴 과제 main 43.2%, Pi 57.5%
  - 발화([1:01:25](https://www.youtube.com/watch?v=IDikbUi32zA&t=3685s)): "we started at 30 and we are at 48 right now"
  - 결과 PDF([1:01:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=3680s)): merged 38 of 80 runs, Pi 43 of 72 runs
  - 설명란: 숨긴 시험 종료 후 Pi 51 of 81, merged 34, 가장 좋은 단일 변경 49
- 시간당 0.7건, 25분, 1.94건은 강연자가 보드에 적은 계산의 값입니다.
  어느 실험에서 잰 값인지는 영상에서 밝히지 않습니다([51:25](https://www.youtube.com/watch?v=IDikbUi32zA&t=3085s), [52:38](https://www.youtube.com/watch?v=IDikbUi32zA&t=3158s)).
- 강연자는 논문이 Nature에 실렸다고 말하지만("came out in Nature"), 화면과 설명란에는 arXiv 2605.17193만 나옵니다([43:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=2620s)).
- 강연자는 214시간을 "roughly 10 days"라고 말하지만, 214시간은 약 8.9일입니다([26:05](https://www.youtube.com/watch?v=IDikbUi32zA&t=1565s)).
- 모델명은 전사에 "DeepSeq v4.1 flash"로, 화면 손글씨에 "DeepSeek-V41-Flash"로 나옵니다.
  360p 화면에서는 손글씨의 4와 1 사이에 점이 있는지 확인하지 못했습니다([32:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=1960s)).
- test deck이 무엇인지는 영상에서 설명하지 않습니다([54:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=3280s)).
- "maybe 200 agents could have achieved the same thing"은 에이전트 수를 바꿔 비교한 실험 없이 나온 강연자 추론입니다([57:42](https://www.youtube.com/watch?v=IDikbUi32zA&t=3462s)).
- 설명란의 Maven 링크는 자사 강의 홍보이고, 외부 유료 광고나 제휴 링크는 확인되지 않았습니다.
