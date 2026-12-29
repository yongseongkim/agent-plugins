# 범용 소스 수집·정리

YouTube 영상, 웹 아티클·뉴스레터, RSS·Atom 피드, 로컬 PDF, 공개 X 스레드를 도메인에 구애받지 않는 단일 표준 계약(`source_item.json` + `content.md`)으로 추출·정규화·검증하는 플러그인입니다.

```text
+----------------------------------------------------------------------+
| source-intake workflow                                               |
|                                                                      |
|  RSS/Atom/YouTube Feed  --> discover_feeds.py  --> candidate list    |
|  YouTube / Local Video  --> video-analysis     --> wrap_video...     |
|  Public Web Article     --> fetch_web.py       --> source_item.json  |
|  Local PDF Report       --> extract_pdf.py     --> + content.md      |
|  Public X JSON Bundle   --> wrap_x_bundle.py   --> validate_source.. |
+----------------------------------------------------------------------+
```

화살표(`-->`)는 소스 탐색·추출부터 `source_item.json` + `content.md` 생성과 검증까지의 데이터 흐름입니다.

## 책임 경계

이 플러그인은 사실 기반 원문 추출, 출처·메타데이터 정규화, 시각 자료 판독 결과 구조화, 스키마·해시·시크릿 검증까지만 담당합니다.
DB 적재, RAG 임베딩, 도메인 분류·지표 바인딩, 노트 앱 저장은 호출자에 맡깁니다.
YouTube·로컬 영상 분석은 새로 구현하지 않고 기존 [video-analysis](../video-analysis/README.md) 산출물을 무손실로 래핑합니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [source-intake 스킬](skills/source-intake/SKILL.md) | 소스 유형 판별, 추출 실행, 시각 자료 판독, 사실 요약, 결정론적 검증 워크플로 지침 |
| [표준 계약 스키마](skills/source-intake/references/source_item.schema.json) | `source_item.json`(`schemaVersion: "1.0"`) JSON Schema 정의 |
| [표준 계약 예시](skills/source-intake/references/source_item.json) | `video-analysis` 산출물과 호환되는 camelCase 예시 계약 |
| [소스별 어댑터 가이드](skills/source-intake/references/adapters.md) | RSS·YouTube·웹·PDF·공개 X·노트별 식별자, 인용, 시각 판독, 차단 처리 규칙 |
| [discover_feeds.py](skills/source-intake/scripts/discover_feeds.py) | RSS 2.0, Atom 1.0, YouTube 채널 Atom 피드에서 `--since YYYY-MM-DD` 이후 신규 항목 탐색 |
| [fetch_web.py](skills/source-intake/scripts/fetch_web.py) | 공개 웹 아티클·뉴스레터 HTML 본문 Markdown, 메타데이터, 이미지·링크 추출(차단·유료벽·CAPTCHA 우회 금지) |
| [wrap_video_analysis.py](skills/source-intake/scripts/wrap_video_analysis.py) | `video-analysis` 실행 디렉터리를 `yt:<videoId>` 표준 번들로 무손실 변환 |
| [extract_pdf.py](skills/source-intake/scripts/extract_pdf.py) | 로컬 PDF 페이지별 텍스트(`[p.N]`) 추출 및 파서 부재 시 에이전트 직접 읽기 폴백 초안 생성 |
| [wrap_x_bundle.py](skills/source-intake/scripts/wrap_x_bundle.py) | 공개 X 스레드·게시물 JSON(`fxtwitter` 또는 호출자 번들)을 `x:<statusId>` 표준 번들로 변환 |
| [validate_source_item.py](skills/source-intake/scripts/validate_source_item.py) | 필수 필드, `sourceKey` 접두사, ISO-8601 날짜, `payloadSha256`, 동반 `content.md`, 시크릿 혼입 여부 검증 |

## 빠른 실행 예시

포함된 스크립트는 Python 3.9 이상 표준 라이브러리만으로 실행할 수 있으며, PDF 로컬 파싱은 설치된 경량 파서가 있으면 자동으로 활용합니다.

```sh
# 1. RSS 피드와 YouTube 채널 피드에서 기준일 이후 신규 항목을 찾습니다.
python3 plugins/source-intake/skills/source-intake/scripts/discover_feeds.py \
  https://example.com/feed.xml \
  --channel-id UC_x5XG1OV2P6uZZ5FSM9Ttw \
  --since 2026-03-01

# 2. 공개 웹 아티클을 표준 번들로 추출합니다.
python3 plugins/source-intake/skills/source-intake/scripts/fetch_web.py \
  https://example.com/research/q1-note \
  --out-dir /tmp/intake/web-q1

# 3. video-analysis 실행 디렉터리를 표준 번들로 래핑합니다.
python3 plugins/source-intake/skills/source-intake/scripts/wrap_video_analysis.py \
  /tmp/video-run \
  --out-dir /tmp/intake/yt-demo

# 4. 생성한 번들의 스키마, 해시, 시크릿 혼입 여부를 검증합니다.
python3 plugins/source-intake/skills/source-intake/scripts/validate_source_item.py \
  /tmp/intake/yt-demo/source_item.json
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
