# 참고 문서: Visualizing code helps a lot & Atlas

이 플러그인의 설계는 아래 두 자료에서 출발해 평문 ASCII 문서·PR·터미널 환경에 맞게 발전시켰다.

- [Visualizing code helps a lot](https://www.robimoller.com/blog/article/2026/12/visualizing-code-helps-a-lot) (Robi Möller, 2026-12)
- [papapitufo/atlas](https://github.com/papapitufo/atlas) (Claude Code·Pi용 인터랙티브 코드베이스 시각화 플러그인)

## 원문에서 가져온 핵심 문제의식

1. **텍스트 덤프 피로(Text Dump Fatigue) 해소**
   LLM이 코드를 설명하며 긴 글이나 과밀한 아티팩트를 쏟아 내면 독자의 해석 에너지가 빠르게 고갈된다.
   익숙하고 고정된 틀(**컨테이너와 관계**, `Containers & Relationships`)로 먼저 뼈대를 보여 주는 편이 훨씬 빨리 이해된다.
2. **의미(Meaning)와 사실(Facts)의 역할 분리**
   Atlas는 에이전트와 결정론적 빌더의 일을 엄격히 나눈다.
   - **에이전트(의미)**: 디렉터리 트리가 아니라 역할 단위로 묶기, 1~3단어 이름, 10단어 이내 요약, 정적 import에 안 잡히는 연결(사용자·웹훅·크론), 공용 유틸리티의 `quiet` 처리.
   - **빌더(사실)**: 파일 배치·미배치(unplaced) 진단, 실제 import 간선, 외부 서비스 탐지(`detect`), DB 테이블·FK 추출, git 커밋 범위의 변경량과 간선 변화 계산.
3. **계층 드릴다운과 경계 게이트웨이**
   한 화면에 모든 깊이를 담지 않고 상위 컨테이너 지도에서 특정 컨테이너 내부 그룹·테이블로 내려간다.
   경계를 넘는 다수의 파일 간선은 경계에서 하나로 합쳐 프로토콜 라벨(`HTTPS`, `SQL`, `actions`, `webhook`)을 붙인다.
4. **변경(PR·커밋·세션)을 시스템 지도 위에 겹쳐 보기**
   파일 단위 diff를 고립해서 보지 않고, 전체 시스템의 어느 컨테이너와 그룹이 바뀌었는지(`+added -removed`)와 새로 생기거나 사라진 간선을 함께 확인한다.

## 이 플러그인에서 ASCII 환경에 맞게 바꾼 점

| 항목 | Atlas (웹 HTML 뷰어) | `ascii-system-diagram` (평문 ASCII) |
| --- | --- | --- |
| 출력 매체 | ELK.js 기반 인터랙티브 `atlas.html` | README·AGENTS.md·PR·주석에 바로 넣는 평문 ASCII (88칸·48줄 상한) |
| 경계 기준 | 저장소 코드 소유 중심 (`System` 안에 프런트엔드·DB 포함) | **런타임 호출 경계 우선** (`client` 상단, 배포 백엔드 중앙, 관리형 `datastore`·외부 인프라 하단; 필요 시 내부 배치도 지원) |
| 외부 인프라 밀도 제어 | 캔버스 줌·드래그로 분산 | 3개 이상 컨테이너가 공통 참조하는 DB·큐 간선을 시스템 경계 하나로 자동 번들링 |
| 동적 실행 순서 | 정적 의존 그래프 중심 | `ascii-user-flow` 스킬과 `--view flow`로 상황별 번호 호출 흐름(페이즈·역방향 `poll`·`[CHANGED]`)을 별도 렌더링 |
| 한국어·정렬 검증 | 브라우저 SVG 렌더링 | `verify_ascii.py`로 상자 열 정렬, 한글 2칸 폭(`east_asian_width`), 탭, 범례, 시크릿 노출을 자동 검사 |
