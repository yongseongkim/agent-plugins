# 소스별 어댑터 추출·인용·한계 규칙

각 외부 소스를 `source_item.json`과 `content.md`로 변환할 때 지켜야 하는 식별자, 위치 인용, 시각 자료 판독, 실패 처리 기준을 정리한다.

## 공통 규칙

- **도메인 중립성**: `summary`, `sections[].summary`, `claims[]`에는 원문에서 확인한 사실과 발화만 적고, 투자 판단·분류 태그·개인 의견은 넣지 않는다.
- **결정론적 식별자**: 같은 소스를 다시 수집해도 동일한 `sourceKey`가 나오도록 URL 추적 파라미터(`utm_*`, `fbclid`, `gclid`, `si`, `ref` 등)와 프래그먼트를 제거한 `canonicalUrl` 또는 파일 바이트 SHA-256을 기준으로 계산한다.
- **로컬 파일 URL**: 로컬 PDF나 수기 노트에 공개 출처 URL이 없으면 `canonicalUrl`을 `null`로 두고 파일명은 `sourceMeta`에만 기록한다.
- **시크릿 차단**: 쿠키, 인증 헤더, API 키, JWT, 사용자 인증 정보가 포함된 URL(`https://user:pass@...`)은 추출 결과에 남기지 않으며 `validate_source_item.py`가 발견 시 실패 처리한다.
- **해시 동기화**: `content.md`는 UTF-8 LF(`\n`) 줄바꿈으로 저장하고, `payloadSha256`은 그 파일의 실제 바이트 SHA-256 16진수 64자리와 일치해야 한다.

## 1. RSS·Atom·YouTube 채널 피드 (`discover_feeds.py`)

- **지원 형식**: RSS 2.0(`<rss><channel><item>`), RSS 1.0(RDF), Atom 1.0(`<feed><entry>`), YouTube 채널 Atom 피드(`https://www.youtube.com/feeds/videos.xml?channel_id=<CHANNEL_ID>`).
- **항목 판별**: `<yt:videoId>`가 있거나 링크가 YouTube 영상 URL이면 `sourceType: "youtube"`와 `yt:<videoId>`를 부여한다.
  그 외 공개 웹 링크는 `sourceType: "web_article"`와 `web:<sha256_16>`을 부여한다.
- **날짜 필터(`--since`)**: `YYYY-MM-DD`는 해당 날짜 `00:00:00Z` 이상(포함)을 뜻한다.
  날짜가 없는 항목은 `--since`가 지정됐을 때 기본적으로 제외하며, 포함이 필요할 때만 `--include-undated`를 쓴다.
- **한계**: 피드에는 요약(excerpt)만 들어 있는 경우가 많으므로, 실제 본문 확보에는 각 항목의 `canonicalUrl`로 `fetch_web.py`나 `video-analysis`를 이어서 실행한다.

## 2. YouTube·로컬 영상 (`video-analysis` + `wrap_video_analysis.py`)

- **조합 원칙**: 자막·음성 전사·OCR·프레임 추출은 `video-analysis` 스킬을 그대로 사용한다.
  `wrap_video_analysis.py`는 `analysis.json`, `metadata.json`, `summary.md`, `evidence_timeline.json`을 읽어 표준 계약으로 무손실 매핑한다.
- **필드 매핑**:
  - `analysis.videoId` -> `sourceKey: "yt:<videoId>"`, `sourceMeta.video.videoId`
  - `analysis.timelineFingerprint` -> `sourceMeta.video.timelineFingerprint`
  - `analysis.coverage` -> `sourceMeta.video.coverage` (누락 트랙과 `gaps`는 `unverified[]`에도 전파)
  - `analysis.sections[]` -> `sections[]` (`location: "[MM:SS-MM:SS]"`, `startSeconds`, `endSeconds`, `evidence` 원본 보존)
  - `analysis.visualChecks[]` -> `visualEvidence[]` (`location: "[MM:SS]"`, `kind: "frame"`, `unresolved`, `sourceRef`, `evidence` 원본 보존)
  - `analysis.findings[]` -> `claims[]` (`text: conclusion`, `location`, `evidence` 원본 보존)
- **위치 인용**: 단일 시각은 `[MM:SS]`(1시간 이상 `[H:MM:SS]`), 구간은 `[MM:SS-MM:SS]`로 표기한다.
  설명란에만 있는 내용은 `location: null`로 둔다.
- **한계**: `summary.md`가 없으면 `analysis.json` 구조로 `content.md`를 자동 생성한다.
  Whisper나 자막이 누락된 구간은 `unverified[]`에 명시한다.

## 3. 공개 웹 아티클·뉴스레터 (`fetch_web.py`)

- **추출 범위**: 공개 접근 가능한 HTML에서 `<article>`, `<main>`, `<body>` 순으로 본문을 선택해 Markdown으로 변환하고, OpenGraph·Twitter Card·JSON-LD·`<link rel="canonical">`·`<time datetime>`에서 메타데이터를 정규화한다.
- **위치 인용**: 본문의 마크다운 제목(`heading`)을 `sections[].location`과 `sections[].heading`에 사용한다.
- **시각 자료**: 본문에서 발견한 이미지 URL을 `sourceMeta.web.imageUrls`에 모으고, 직접 판독하기 전까지 `unverified[]`에 안내를 남긴다.
  차트나 도표 이미지를 열어 수치를 확인한 경우에만 `visualEvidence[]`에 기록한다.
- **차단·유료벽 한계**: HTTP `401/402/403/407/429/451`, 로그인 페이지 리다이렉트, Cloudflare·reCAPTCHA·hCaptcha·Turnstile 챌린지, `isAccessibleForFree: false` JSON-LD, 잘린 본문과 구독 유료벽 조합을 감지하면 우회하지 않고 `status: "blocked"` JSON과 종료 코드 `1`로 중단한다.
  호출자는 차단 사유를 사용자에게 알리고 공개 원문이나 로컬 저장 HTML(`--html-file`) 제공 여부를 확인한다.

## 4. 로컬 PDF 리포트·논문 (`extract_pdf.py`)

- **식별자**: 원본 PDF 파일 전체 바이트의 SHA-256 앞 16자리로 `pdf:<sha256_16>`을 생성한다.
- **위치 인용**: 페이지 단위로 `p.1`, `p.2`처럼 표기하고 `content.md`에는 `## [p.N]` 소제목으로 구분한다.
- **추출과 폴백**: 설치된 경량 파서(`pypdf`, `PyPDF2`, `fitz`/PyMuPDF, `pdfplumber`, `pdftotext`)를 순서대로 시도한다.
  파서가 없거나 스캔본이라 텍스트가 비어 있으면 `fallbackRequired: true`와 안내 메시지를 포함한 초안을 생성한다.
  에이전트는 문서 읽기 도구로 PDF 페이지를 직접 읽어 `content.md`, `sections[]`, `visualEvidence[]`를 채운 뒤 `payloadSha256`을 갱신한다.
- **한계**: 텍스트 파서는 다단 레이아웃의 표나 그래프 축 수치를 잘못 합칠 수 있으므로, 핵심 차트·표 페이지는 반드시 페이지 이미지를 직접 열어 `visualEvidence[]`에 기록하고 읽을 수 없는 값은 `unresolved[]`에 남긴다.

## 5. 공개 X 스레드·게시물 번들 (`wrap_x_bundle.py`)

- **입력 형식**: 공개 `fxtwitter` API JSON(`{"tweet": {...}}`) 또는 호출자가 수집한 공개 스레드 JSON(`{"tweets": [...]}`, `{"posts": [...]}`).
- **인증·쿠키 제외**: `cookies`, `auth_token`, `ct0`, `authorization`, `bearer_token`, `oauth_token` 키가 포함된 입력은 즉시 거부한다.
  로그인 세션이나 비공개 계정 게시물은 수집 대상에서 제외한다.
- **위치 인용**: 스레드 순서대로 `post #1 (x:<statusId>)`, `post #2 (x:<statusId>)` 형식을 사용한다.
- **시각 자료**: 첨부 이미지 URL은 `sourceMeta.x.mediaUrls`에 기록한다.
  직접 판독 결과가 번들에 포함되지 않은 이미지는 `unverified[]`에 남겨 확인 누락을 방지한다.

## 6. 도서·수기 노트 (`book_note`)

- **식별자**: 안정적인 영문·숫자·하이픈 슬러그로 `note:<slug>`를 부여하고, 공개 URL이 없으면 `canonicalUrl`을 `null`로 둔다.
- **위치 인용**: 장·절 이름이나 쪽 번호(`ch.3 p.42`)를 `sections[].location`에 기록한다.
- **검증**: 직접 작성한 `source_item.json`과 `content.md`도 반드시 `validate_source_item.py`를 통과시켜 해시와 스키마를 검증한다.
