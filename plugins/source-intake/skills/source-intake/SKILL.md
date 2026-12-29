---
name: source-intake
description: >-
  YouTube 영상, 웹 아티클·뉴스레터·RSS(유튜브 채널 피드 포함), PDF 리포트·논문, 공개 X 스레드 등 다양한 외부 소스를
  도메인에 구애받지 않는 표준 계약(source_item.json + content.md)으로 추출·정규화·검증할 때 사용한다.
  사실 기반 원문 정리, 시각 자료 판독 구조화, 스키마 검증까지 담당하며 후속 저장·분류·임베딩은 호출자에 맡긴다.
---

# 범용 소스 수집·정리

YouTube 영상, 웹 아티클·뉴스레터, RSS·Atom 피드, 로컬 PDF, 공개 X 스레드 번들을 단일 표준 계약(`source_item.json` + `content.md`, `schemaVersion: "1.0"`)으로 추출하고 검증한다.
계약 구조는 [표준 예시](references/source_item.json)와 [JSON 스키마](references/source_item.schema.json)에, 소스별 추출·인용·한계 규칙은 [소스별 어댑터 가이드](references/adapters.md)에 정의돼 있다.

## 책임 경계

- 이 스킬은 **사실 기반 원문 추출, 출처·메타데이터 정규화, 시각 자료 판독 결과 구조화, 스키마 검증**까지만 담당한다.
- DB 적재, RAG 임베딩, 투자·금융 도메인 분류·지표 바인딩, 노트 앱 저장 같은 후속 처리는 호출자에 맡긴다.
- `summary`와 `sections[].summary`는 도메인 해석이나 의견을 배제하고 소스에서 확인한 사실만 3~5문장으로 객관적으로 정리한다.
- 로그인·유료벽·CAPTCHA·안티봇 챌린지를 우회하지 않으며, 차단되면 우회 시도 없이 실패 상태와 사유를 그대로 보고한다.
- YouTube·로컬 영상의 자막·전사·OCR·프레임 판독을 새로 구현하지 않고, 기존 `video-analysis` 스킬을 호출해 얻은 산출물을 표준 계약으로 래핑한다.

## 1. 소스 유형 판별

`$SKILL`을 이 스킬의 절대 경로, `$OUT`을 결과 번들을 저장할 디렉터리로 둔다.
입력을 받으면 아래 표에 따라 `sourceType`과 `sourceKey` 규칙을 먼저 결정한다.

| 입력 | `sourceType` | `sourceKey` 규칙 | 실행 경로 |
| --- | --- | --- | --- |
| RSS·Atom·YouTube 채널 피드 | 항목별 판별 (`youtube` 또는 `web_article`) | 항목별 `yt:<videoId>` 또는 `web:<sha256_16>` | `discover_feeds.py`로 대상 목록을 탐색한 뒤 항목별 수집 |
| YouTube URL 또는 로컬 영상 | `youtube` | `yt:<videoId>` | `video-analysis` 실행 후 `wrap_video_analysis.py` |
| 공개 웹 아티클·뉴스레터 URL | `web_article` | `web:<sha256_16>` | `fetch_web.py` |
| 로컬 PDF 리포트·논문 | `pdf_report` | `pdf:<sha256_16>` | `extract_pdf.py` (파서 부재 시 에이전트 직접 읽기 폴백) |
| 공개 X 스레드·게시물 JSON 번들 | `x_thread` | `x:<statusId>` | `wrap_x_bundle.py` |
| 도서·수기 노트 | `book_note` | `note:<slug>` | 원문 Markdown 작성 후 표준 계약으로 조립 |

## 2. 소스별 추출

### RSS·Atom·YouTube 채널 피드 탐색

피드에서 기준일(`--since YYYY-MM-DD`) 이후 신규 항목만 걸러 JSON으로 받는다.
YouTube 채널은 `--channel-id`로 공식 Atom 피드(`https://www.youtube.com/feeds/videos.xml?channel_id=...`)를 바로 지정할 수 있다.

```sh
python3 "$SKILL/scripts/discover_feeds.py" \
  https://example.com/feed.xml \
  --channel-id UC_x5XG1OV2P6uZZ5FSM9Ttw \
  --since 2026-03-01
```

### YouTube·로컬 영상

1. `video-analysis` 스킬로 자막·음성 전사·OCR·필요한 프레임 판독을 수행해 실행 디렉터리(`$RUN`)에 `analysis.json`, `metadata.json`, `summary.md`를 확보한다.
2. `wrap_video_analysis.py`로 `$RUN`을 읽어 `timelineFingerprint`, `visualChecks`, `sections`, `findings`를 손실 없이 표준 번들로 변환한다.

```sh
python3 "$SKILL/scripts/wrap_video_analysis.py" "$RUN" --out-dir "$OUT"
```

### 공개 웹 아티클·뉴스레터

공개 HTML을 내려받아 본문 Markdown, 메타데이터, 본문 이미지 URL 목록을 추출한다.
유료벽·로그인 리다이렉트·CAPTCHA 응답을 만나면 `status: "blocked"` JSON을 출력하고 종료 코드 `1`로 멈춘다.

```sh
python3 "$SKILL/scripts/fetch_web.py" "https://example.com/research/q1-note" --out-dir "$OUT"
```

### 로컬 PDF 리포트·논문

로컬 PDF에서 페이지별 텍스트(`[p.N]`)와 메타데이터를 추출해 초안을 만든다.
경량 PDF 파서가 없거나 스캔본이라 텍스트가 비어 있으면 `fallbackRequired: true`와 안내 메시지를 반환한다.
이 경우 에이전트가 문서 읽기 도구로 페이지를 직접 읽어 `content.md`와 `sections[]`를 채운다.

```sh
python3 "$SKILL/scripts/extract_pdf.py" "/path/to/report.pdf" --out-dir "$OUT"
```

### 공개 X 스레드·게시물 번들

호출자나 공개 `fxtwitter` 응답에서 얻은 JSON 번들을 변환한다.
쿠키·인증 토큰(`cookies`, `auth_token`, `ct0`, `authorization`)이 포함된 입력은 거부한다.

```sh
python3 "$SKILL/scripts/wrap_x_bundle.py" "/path/to/thread.json" --out-dir "$OUT"
```

## 3. 시각 자료 직접 판독

텍스트 추출만으로 차트·표·슬라이드·첨부 이미지의 수치를 추정하지 않는다.

- 영상은 `video-analysis`의 `visualChecks[]` 결과가 `visualEvidence[]`로 그대로 들어오며, 미해결 항목은 `unresolved[]`와 `unverified[]`에 남는다.
- 웹 아티클(`sourceMeta.web.imageUrls`), PDF 페이지의 도표·차트, X 첨부 이미지(`sourceMeta.x.mediaUrls`) 중 핵심 근거를 담은 이미지는 직접 열어 확인한다.
- 직접 확인한 결과만 `visualEvidence[]`에 `{location, kind, question, observation, unresolved, sourceRef}` 형식으로 기록한다.
- 해상도 부족, 잘림, 축 라벨 누락, 접근 불가로 읽지 못한 수치는 추정하지 않고 `unresolved[]`와 `unverified[]`에 그대로 남긴다.

## 4. `source_item.json`과 `content.md` 마무리

- `content.md`를 보강하거나 `summary`, `sections[]`, `visualEvidence[]`, `claims[]`, `unverified[]`를 정교하게 다듬는다.
- 위치 표기는 영상 `[MM:SS]`(또는 `[MM:SS-MM:SS]`), PDF `p.N`, 웹 섹션 제목, X `post #N (x:<statusId>)`으로 통일한다.
- `content.md`를 수정했다면 UTF-8 LF 정규화 바이트의 SHA-256을 다시 계산해 `payloadSha256`에 맞춘다.
- 접근 불가·유료벽·미확인 시각 자료·누락 트랙처럼 확인하지 못한 항목은 숨기지 않고 `unverified[]`에 남긴다.

## 5. 결정론적 검증 게이트

작업을 마치기 전에 반드시 `validate_source_item.py`로 번들을 검사한다.
필수 필드, `sourceKey` 접두사, ISO-8601 날짜, `payloadSha256` 일치, 동반 `content.md` 존재, 시크릿·토큰 혼입 여부를 모두 통과해야 한다.

```sh
python3 "$SKILL/scripts/validate_source_item.py" "$OUT/source_item.json"
```

오류가 나오면 원인 항목을 수정하고 종료 코드 `0`을 확인할 때까지 다시 실행한다.
