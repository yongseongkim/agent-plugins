# Basics of Swarm Engineering | Build your first agent swarm

- 영상: [Basics of Swarm Engineering | Build your first agent swarm](https://www.youtube.com/watch?v=IDikbUi32zA)
- 채널: Vizuara (설명란 기준 강연자 Rajat Dandekar)
- 업로드: 2026-12-04
- 길이: 1:05:10 (3,910초)
- 참고 링크: [강의 정리 페이지](https://build-your-first-agent-swarm.vercel.app) · [실험 코드](https://github.com/RajatDandekar/build-your-first-agent-swarm) · [Hugging Face "Scaling Swarms to Thousands of Agents"](https://huggingface.co/spaces/HuggingFaceSwarms/scaling-swarms) · [semantic collapse 논문](https://arxiv.org/abs/2605.17193)
- 분석 근거: 업로더 자막이 없고 자동 자막은 PO 토큰 요구로 받지 못해, 로컬 Whisper(`mlx-community/whisper-large-v3-turbo`) 전사와 360p 화면의 OCR·원본 프레임을 대조해 정리함

Hugging Face가 에이전트 1,000개로 규칙 기반 챗봇 PyBot을 만든 과정을 해설하는 라이브 웨비나입니다.
앞부분 약 55분은 목표 정의, 병합 규칙, 운영 구조, 에이전트 간 소통, 병목을 다루고, 마지막 약 3분은 강연자가 직접 돌린 10-에이전트 실험 결과를 보여 줍니다.

## 핵심 요약

강연자는 메인 에이전트가 서브에이전트를 스스로 띄우는 구조와 스웜을 구분합니다.
스웜은 사람이 에이전트를 골라 각자의 컨테이너에서 병렬로 돌리고, 모든 에이전트가 같은 목표·평가·병합 규칙을 공유하는 방식입니다([03:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=190s)).
Hugging Face 실험에서 효과가 있었던 조율 방식은 "PR의 봇이 main 봇을 이겨야만 병합한다"는 객관적 규칙 하나였고, 상호 리뷰·계층·interviewer 방식은 5.0–8.2%에 그쳤습니다([18:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=1100s)).
에이전트를 늘려도 처리량은 병합 검사라는 직렬 관문에 묶였습니다: 검사 1건에 25분이 걸려 에이전트 10개의 실제 처리량은 시간당 1.94건이었습니다([52:38](https://www.youtube.com/watch?v=IDikbUi32zA&t=3158s)).
강연자의 10-에이전트 실험은 에이전트가 보는 연습 과제에서는 기준 하네스 Pi에 근접했지만, 숨긴 과제에서는 크게 뒤졌습니다([59:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=3550s)).

## 구간별 요약

### 1. 스웜의 정의 ([01:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=75s)–[03:28](https://www.youtube.com/watch?v=IDikbUi32zA&t=208s))

- 강연자도 Claude·Codex 하네스에서 에이전트 100–200개를 돌려 봤지만, 메인 에이전트가 서브에이전트를 띄우는 구조라 스웜이 아니라고 구분합니다.
- 스웜은 사람이 에이전트를 직접 골라 별도 컨테이너에 배치하고 병렬로 돌리는 방식이라고 정의합니다([03:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=190s)).

### 2. PyBot 데모와 문제 제기 ([03:28](https://www.youtube.com/watch?v=IDikbUi32zA&t=208s)–[09:43](https://www.youtube.com/watch?v=IDikbUi32zA&t=583s))

- PyBot은 LLM 없이 "if-else branches, regex patterns and lookup tables"로만 만든 Python 챗봇이며, 에이전트들이 640,000줄(화면 표기 "6,40,000")을 작성했습니다([05:55](https://www.youtube.com/watch?v=IDikbUi32zA&t=355s)).
- 에이전트 1,000개면 하네스·구독도 1,000개가 필요한지, 에이전트끼리 어떻게 소통하는지를 질문으로 던집니다.
- 강연자는 시작점으로 Anthropic의 "C compiler with a team of parallel Claudes"를 꼽습니다([09:45](https://www.youtube.com/watch?v=IDikbUi32zA&t=585s)).

### 3. 목표 정의 ([12:08](https://www.youtube.com/watch?v=IDikbUi32zA&t=728s)–[17:12](https://www.youtube.com/watch?v=IDikbUi32zA&t=1032s))

- 봇을 Understanding engine, Memory store, Knowledge base, Response composer 네 부분으로 나눕니다([13:30](https://www.youtube.com/watch?v=IDikbUi32zA&t=810s)).
- 첫째 전략은 모든 에이전트가 공유하는 단일 목표 프롬프트로, 친구처럼 "directly, concretely, warmly" 답하고 사용자가 한 말을 기억하도록 요구합니다([14:16](https://www.youtube.com/watch?v=IDikbUi32zA&t=856s)).
- 둘째 전략은 점수 대신 좋은 답변 예시와 예시 대화를 담은 Markdown style guide입니다([15:24](https://www.youtube.com/watch?v=IDikbUi32zA&t=924s)).
- 셋째 전략은 lane으로, 2–4개 에이전트 팀이 cooking·money·spelling 같은 좁은 영역을 맡고 "a team owns an outcome and not a file"을 지킵니다([16:11](https://www.youtube.com/watch?v=IDikbUi32zA&t=971s)).

### 4. 병합 규칙 ([17:12](https://www.youtube.com/watch?v=IDikbUi32zA&t=1032s)–[19:27](https://www.youtube.com/watch?v=IDikbUi32zA&t=1167s))

- 에이전트 상호 PR 리뷰, 투표, 3단계 관리자, interviewer, hierarchy는 혼란만 키웠다고 말합니다.
- 효과가 있었던 규칙은 "A pull request may merge only if its bot beats the main branch"입니다([18:09](https://www.youtube.com/watch?v=IDikbUi32zA&t=1089s)).
- 비교 막대그래프에서 interviewer 5.0%, hierarchy 7.4%, flat 8.2%, PyBot 26.7%(7,398 versions, 214 h)입니다([18:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=1100s)).

### 5. 평가 ([19:27](https://www.youtube.com/watch?v=IDikbUi32zA&t=1167s)–[27:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=1635s))

- 테스트셋은 SmolTalkBench이고, 더 큰 모델이 일상 대화 1,000개마다 PyBot 답과 참조 답 중 나은 쪽을 고릅니다([19:55](https://www.youtube.com/watch?v=IDikbUi32zA&t=1195s)).
- 결과는 267승 733패, 승률 26.7%입니다([23:30](https://www.youtube.com/watch?v=IDikbUi32zA&t=1410s)).
- 같은 평가에서 SmolLM-135M은 10.1%, SmolLM-360M은 26.6%, SmolLM-1.7B는 40.6%입니다([23:45](https://www.youtube.com/watch?v=IDikbUi32zA&t=1425s)).
- 26.7%까지 PyBot 7,398개 버전을 평가했고 214시간이 걸렸습니다([26:05](https://www.youtube.com/watch?v=IDikbUi32zA&t=1565s)).

### 6. 기계 구성과 비용 ([27:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=1635s)–[39:33](https://www.youtube.com/watch?v=IDikbUi32zA&t=2373s))

- 에이전트마다 닫힌 하네스를 구독하면 "$20 per month" × 에이전트 수로 비용이 커지므로, 오픈소스 하네스(Pi)와 자체 호스팅 모델을 씁니다([29:55](https://www.youtube.com/watch?v=IDikbUi32zA&t=1795s), [31:09](https://www.youtube.com/watch?v=IDikbUi32zA&t=1869s)).
- Hugging Face의 Legion은 Controller 아래 Worker job 108개가 각각 에이전트 8–12개를 돌리고, 에이전트마다 sandbox를 둡니다([33:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=2000s)).
- 모든 에이전트가 모델 서버 하나(vLLM, 8 GPU, 발화 기준 DeepSeek V4.1 Flash)를 공유합니다([32:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=1960s)).
- 에이전트가 공유하는 것은 main branch, 메시지 보드, 테스트 대화, 모델 서버 네 가지입니다([36:16](https://www.youtube.com/watch?v=IDikbUi32zA&t=2176s)).

### 7. 단계적 투입 ([39:33](https://www.youtube.com/watch?v=IDikbUi32zA&t=2373s)–[42:46](https://www.youtube.com/watch?v=IDikbUi32zA&t=2566s))

- 에이전트를 234 → 336 → 524 → 1,000개로 늘렸습니다([39:50](https://www.youtube.com/watch?v=IDikbUi32zA&t=2390s)).
- 웨이브마다 모델 서버와 CPU 여유를 확인했고, 도중에 PR 대기열을 관리하는 steward lane을 추가했습니다.
- 학생 30명에게 동시에 물으면 첫 답의 복사본 30개가 나온다는 비유로 단계적 투입을 설명합니다.

### 8. 에이전트 간 소통 ([42:46](https://www.youtube.com/watch?v=IDikbUi32zA&t=2566s)–[50:56](https://www.youtube.com/watch?v=IDikbUi32zA&t=3056s))

- 같은 모델 3개가 외부 정보 없이 1,000라운드 대화하면 표현은 바뀌어도 의미 다양성이 마지막 500라운드 평균 0.19에 머뭅니다(semantic collapse, [44:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=2680s)).
- 메시지 175,470개 중 75%가 다른 에이전트가 연 스레드의 답글이지만, 새로 연 스레드 28,900개 중 다른 에이전트가 답한 비율은 28%입니다([48:50](https://www.youtube.com/watch?v=IDikbUi32zA&t=2930s)).

### 9. 처리량과 병목 ([50:56](https://www.youtube.com/watch?v=IDikbUi32zA&t=3056s)–[55:07](https://www.youtube.com/watch?v=IDikbUi32zA&t=3307s))

- 에이전트 1개가 시간당 약 0.7건을 제안하므로 단순 계산이면 10개 × 0.7 = 7건입니다([51:25](https://www.youtube.com/watch?v=IDikbUi32zA&t=3085s)).
- 병합 검사는 1건에 25분이 걸리고 한 번에 1건만 처리하므로 시간당 최대 2.4건입니다([52:05](https://www.youtube.com/watch?v=IDikbUi32zA&t=3125s)).
- 실제로는 에이전트 10개가 시간당 1.94건을 냈습니다([52:38](https://www.youtube.com/watch?v=IDikbUi32zA&t=3158s)).
- 해결책은 서버가 rebase하기, 실제 충돌은 파일을 밝혀 작성자에게 알리기, test deck에 union merge 쓰기입니다([54:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=3280s)).

### 10. 강연자의 10-에이전트 실험 ([58:29](https://www.youtube.com/watch?v=IDikbUi32zA&t=3509s)–[1:01:44](https://www.youtube.com/watch?v=IDikbUi32zA&t=3704s))

- 10 agents가 227줄 하네스 "nib"을 고치며 Pi를 이기려 했습니다([59:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=3550s)).
- 에이전트가 보는 연습 과제에서는 main 53.4%, Pi 55.6%였습니다.
- 에이전트가 보지 못하는 숨긴 과제 27개에서는 seed 30.9%에서 main 43.2%로 올랐지만 Pi는 57.5%였습니다.
- 병합 기준은 "81 to 117 test runs per change, must beat main by 6 points"였고, 27건 중 3건이 병합됐습니다([1:01:15](https://www.youtube.com/watch?v=IDikbUi32zA&t=3675s)).
- 결과 PDF의 교훈은 다음 다섯 가지입니다([1:01:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=3680s)).
  - "Build the exam before the swarm."
  - "Keep one exam hidden."
  - "Ask for tested changes, not posts."
  - "Give different agents different lists." (같은 목록을 받은 같은 모델은 같은 아이디어를 냄)
  - "Show them a better example."

## `engineering-principles` 스킬과 연결되는 원칙

| 영상 핵심 내용 | 반영한 스킬과 원칙 | 기대 효과 |
| --- | --- | --- |
| "Give different agents different lists", semantic collapse | `harness-discipline`: 병렬 위임마다 서로 다른 관점·체크리스트·가설을 배정합니다. `review-changes`: 리뷰를 나눠 맡길 때 관점별로 배정합니다. | 같은 지시를 복제해 같은 결론을 여러 번 받는 낭비 방지 |
| "a team owns an outcome and not a file" | `harness-discipline`: 일을 결과 단위로 나누고, 위임마다 결과를 확인할 기준을 함께 넘깁니다. | 파일 경계에 맞춰 나눈 일이 서로 겹치거나 빈틈을 남기는 문제 방지 |
| 25분 직렬 병합 검사 → 10개여도 시간당 1.94건 | `harness-discipline`: 위임 수를 늘리기 전에 검증·병합 관문의 처리량을 계산합니다. | 검증이 따라가지 못하는 병렬화 방지 |
| "Build the exam before the swarm", "Keep one exam hidden" | `verify-and-measure`: 평가셋을 먼저 정하고, 반복 개선하는 에이전트가 보지 못하는 숨긴 평가셋 점수를 따로 보고합니다. | 보이는 평가에 맞춘 개선을 실제 개선으로 착각하는 문제 방지 |
| "Ask for tested changes, not posts" | 이미 `verify-and-measure`의 "서브에이전트의 요약 보고는 완료 근거가 아니다"에 반영돼 있어 추가하지 않았습니다. | 해당 없음 |

## 미확인 / 주의 사항

- 강연자 실험 점수는 출처마다 다릅니다.
  - 점수판 화면([59:10](https://www.youtube.com/watch?v=IDikbUi32zA&t=3550s)): Dec 1 03:55 PM 기준 숨긴 과제 main 43.2%, Pi 57.5%
  - 발화([1:01:25](https://www.youtube.com/watch?v=IDikbUi32zA&t=3685s)): "we started at 30 and we are at 48 right now"
  - 결과 PDF([1:01:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=3680s)): merged 38 of 80 runs, Pi 43 of 72 runs
  - 설명란: 숨긴 시험 종료 후 Pi 51 of 81, merged 34, 최고 단일 변경 49
- 논문 게재처는 발화가 "came out in Nature"이지만, 화면과 설명란에는 arXiv 2605.17193만 나옵니다([43:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=2620s)).
- 214시간을 발화로는 "roughly 10 days"라고 했지만, 계산하면 약 8.9일입니다([26:05](https://www.youtube.com/watch?v=IDikbUi32zA&t=1565s)).
- 모델명은 발화 "DeepSeq v4.1 flash", 손글씨 "DeepSeek-V41-Flash"이며, 360p 화면에서 버전 사이 점을 확인하지 못했습니다([32:40](https://www.youtube.com/watch?v=IDikbUi32zA&t=1960s)).
- interviewer·hierarchy·flat 막대의 versions 수치(149, 609, 1,865)는 360p에서 읽어 자릿수가 불확실합니다([18:20](https://www.youtube.com/watch?v=IDikbUi32zA&t=1100s)).
- "200개로도 같은 결과가 가능했을 것"은 에이전트 수를 바꿔 비교한 실험 없이 나온 강연자 추론입니다([57:42](https://www.youtube.com/watch?v=IDikbUi32zA&t=3462s)).
- 설명란의 Maven 링크는 자사 강의 홍보이고, 외부 유료 광고나 제휴 링크는 확인되지 않았습니다.
