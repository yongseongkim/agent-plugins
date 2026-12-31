# X 스레드 분석

공개 X(Twitter) 게시물, 자가 스레드, X Articles(장문 아티클), 인용 트윗과 첨부·인용 이미지를 기본 공개 전용으로 정규화하고 인용(`post #N`, `x:<statusId>`)을 검증하는 플러그인입니다.
사용자가 명시적으로 허용한 경우에만 팔로우 중인 잠금 게시물(`HTTP 401`)에 로컬 세션 폴백을 적용하며, 해당 결과는 공개 발행 금지(`protected_local_only`)로 구분합니다.

```text
+-------------------------------------------------------------------------+
| x-analysis workflow                                                     |
|                                                                         |
|  X URL   --> fetch_public_x.py (public; opt-in local session on 401)    |
|          --> raw_thread.json   --> x_evidence.py                        |
|          --> evidence_thread.json (accessTier, mediaManifest[])         |
|          --> direct media view --> visualChecks[]                       |
|          --> verify_markdown.py + analysis.json                         |
+-------------------------------------------------------------------------+
```

화살표(`-->`)는 게시물 수집과 정규화, 첨부·인용 이미지 판독, 인용 검증과 `analysis.json` 생성까지의 실행 순서입니다.

## 분석 방식

`fetch_public_x.py`로 비인증 공개 엔드포인트(`fxtwitter`·`vxtwitter`)에서 게시물과 부모 자가 스레드를 수집하고, `x_evidence.py`로 스레드 순서, X Articles 본문, 인용 트리(`quotedPost`), 본문·인용 이미지 목록(`mediaManifest[]`), 접근 등급(`access`)을 `evidence_thread.json`에 정리합니다.
기본 모드에서는 쿠키·인증 토큰을 쓰지 않으며, 비공개·삭제·속도 제한 응답은 `status: "blocked"`로 중단합니다.
사용자가 팔로우 중인 잠금 게시물(`HTTP 401`)을 로컬에서 열람해야 할 때만 `--allow-local-session`(선택 `--cookie-env`)으로 로컬 `twitter-cli` 폴백을 켤 수 있으며, 결과에는 `accessTier: "protected_local_only"`와 `publishable: false`가 붙습니다.
쿠키·인증 토큰 키가 섞인 입력 JSON은 항상 거부하며, 최종 Markdown 요약은 `verify_markdown.py`로 `post #N`·`[post #N]` 범위, 인용한 `x:<statusId>`·링크의 실존 여부, 번호 목록 연속성, 시크릿·쿠키 혼입 여부를 감사합니다.
도메인 분류, DB 적재, 노트 저장 같은 후속 처리는 호출자에 맡깁니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [x-analysis 스킬](skills/x-analysis/SKILL.md) | 공개 접근 경계, 명시적 로컬 세션 폴백, 스레드·X Articles·인용 트리 정규화, 이미지 직접 판독, 발화자 귀속과 검증 지침 |
| [수집 가이드](skills/x-analysis/references/collection.md) | 공개 엔드포인트, `--allow-local-session` 조건, 부모 답글 역추적 한계, 작업 디렉터리 구조, 미디어 다운로드 정책 |
| [출력 프로파일](skills/x-analysis/references/profiles.md) | 장문 스레드, 차트 해설, 인용 반박, 발표 포스트별 요약 구성 |
| [analysis.json 예시](skills/x-analysis/references/analysis.json) | 호출자 재사용을 위한 camelCase 구조화 분석 결과 예시 |
| [fetch_public_x.py](skills/x-analysis/scripts/fetch_public_x.py) | 비인증 공개 엔드포인트 수집 및 HTTP 401 한정 명시적 로컬 세션 폴백 |
| [x_evidence.py](skills/x-analysis/scripts/x_evidence.py) | X JSON 번들을 스레드 순서·X Articles 본문·인용 트리·본문/인용 미디어 매니페스트·접근 등급으로 정규화 |
| [verify_markdown.py](skills/x-analysis/scripts/verify_markdown.py) | `post #N`, `x:<statusId>`, X 링크 실존 여부, 번호 목록 연속성, 쿠키·토큰 혼입 검사 |

## 빠른 실행 예시

포함된 스크립트는 Python 3.9 이상 표준 라이브러리만으로 실행할 수 있습니다.
아래 명령은 공개 스레드 수집, 정규화와 이미지 다운로드, 요약 인용 검증을 순서대로 실행합니다.

```sh
# 1. 공개 X 스레드(마지막 게시물 링크 권장)를 수집합니다.
python3 plugins/x-analysis/skills/x-analysis/scripts/fetch_public_x.py \
  "https://x.com/syseng_dev/status/1900000000000000002" \
  --out /tmp/x-run/raw_thread.json

# 2. 스레드·인용 트리·본문/인용 이미지 목록을 정규화하고 이미지를 내려받습니다.
python3 plugins/x-analysis/skills/x-analysis/scripts/x_evidence.py \
  /tmp/x-run/raw_thread.json --out-dir /tmp/x-run --download-media

# 3. 최종 요약의 post #N, x:<statusId> 인용과 시크릿 혼입 여부를 감사합니다.
python3 plugins/x-analysis/skills/x-analysis/scripts/verify_markdown.py \
  /tmp/x-run/summary.md --evidence /tmp/x-run/evidence_thread.json
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
