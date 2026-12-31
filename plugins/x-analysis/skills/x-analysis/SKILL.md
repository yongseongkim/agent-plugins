---
name: x-analysis
description: >-
  공개 X(Twitter) 게시물·자가 스레드·X Articles·인용 트윗과 첨부·인용 차트 이미지를 기본 공개 전용으로 분석하며, 명시적 허용 시에만 팔로우 중인 잠금 게시물(HTTP 401)에 로컬 세션 폴백을 적용한다.
  스레드·인용 트리 복원, 발화자 귀속 구분, 첨부·인용 이미지 직접 판독, post #N 및 x:<statusId> 인용 검증과 재사용용 analysis.json 생성에 사용한다.
---

# X 스레드 분석

공개 X 게시물·자가 스레드·X Articles(장문 아티클)·인용 트윗과 첨부 이미지를 발화자별로 정리하고, 인용 검증을 통과한 요약과 재사용 가능한 `analysis.json`을 만든다.
사용자의 질문으로 분석 범위를 정한다.
호출자가 지정한 출력 형식과 보관 정책을 따르며, 도메인 분류·DB 적재·노트 저장 같은 후속 처리는 호출자에 맡긴다.

## 접근 경계와 로컬 세션 폴백

- 기본 실행은 비인증 공개 엔드포인트(`fxtwitter`·`vxtwitter`)만 사용하며, 로그인 쿠키(`auth_token`, `ct0`)나 개인 세션 헤더를 쓰지 않는다.
- 비공개·삭제·속도 제한(`HTTP 401/403/404/429/451`)으로 공개 수집이 차단되면 기본 모드에서는 `status: "blocked"` 결과와 사유를 그대로 보고하고 멈춘다.
- 사용자가 이미 팔로우 중인 잠금 계정의 글을 로컬에서 직접 확인하겠다고 명시한 경우에 한해 `fetch_public_x.py`에 `--allow-local-session`(필요 시 `--cookie-env <파일>`)을 붙여 `HTTP 401` 응답일 때만 로컬 `twitter-cli` 세션으로 폴백한다.
  `HTTP 403/404/429/451`, CAPTCHA, 안티봇 챌린지는 `--allow-local-session`을 켜도 우회하지 않고 `status: "blocked"`로 중단한다.
- **비공개 보관 경계**: 로컬 세션 폴백으로 수집한 결과는 `access.accessTier: "protected_local_only"`와 `access.publishable: false`로 표시한다.
  호출자는 `publishable: false`인 원문과 첨부 이미지를 공개 웹사이트나 공개 DB에 발행하지 않고 로컬 열람·검토 용도로만 사용한다.
- `x_evidence.py`는 인증·쿠키 키(`cookies`, `auth_token`, `ct0`, `authorization`, `bearer_token`, `oauth_token`)가 들어 있는 입력을 즉시 거부한다.
  `fetch_public_x.py`는 시크릿 환경변수를 자식 프로세스에만 전달하고 오류 메시지에서 마스킹하며, 정규화 JSON에 쿠키·토큰 값을 기록하지 않는다.

## 1. 공개 스레드 수집과 정규화 (`evidence_thread.json`)

`$SKILL`은 이 스킬의 절대 경로, `$RUN`은 작업 디렉터리다.
세부 수집 옵션과 한계는 [수집 가이드](references/collection.md)를 참고한다.

아래 명령으로 공개 스레드를 내려받고 `evidence_thread.json`과 첨부 이미지 디렉터리를 만든다.

```sh
# 1. 공개 URL 또는 statusId로 게시물·부모 자가 스레드를 수집한다.
python3 "$SKILL/scripts/fetch_public_x.py" \
  "https://x.com/syseng_dev/status/1900000000000000002" \
  --out "$RUN/raw_thread.json"

# (선택) 사용자가 팔로우 중인 잠금 게시물(HTTP 401)에 한해 로컬 세션을 명시 허용할 때만 실행한다.
# python3 "$SKILL/scripts/fetch_public_x.py" \
#   "https://x.com/locked_account/status/1900000000000000099" \
#   --allow-local-session --cookie-env "$HOME/.config/x-local.env" \
#   --out "$RUN/raw_thread.json"

# 2. 하나 이상의 정규화 JSON 파일을 스레드·인용 트리·미디어 매니페스트로 변환한다.
python3 "$SKILL/scripts/x_evidence.py" "$RUN/raw_thread.json" \
  --out-dir "$RUN" --download-media
```

- 호출자가 이미 수집한 공개 JSON(`fxtwitter`, `vxtwitter`, 스레드 배열)이 있으면 1단계를 건너뛰고 바로 `x_evidence.py`에 넘긴다.
- `x_evidence.py`는 `text`가 비어 있는 X Articles 게시물에서도 `article.title`, `article.content.blocks`, `cover_media`를 함께 추출한다.
- `coverage.gaps`에서 누락된 부모 답글(`replyToId`), 중단된 부모 체인, 미수집 후속 답글을 확인하고 숨기지 않는다.
- `fetch_public_x.py`는 부모 답글 링크를 역추적하므로, 자가 스레드의 마지막 게시물 링크를 주면 전체 자가 스레드를 복원할 수 있다.
  첫 게시물 링크만 있으면 뒤에 이어지는 후속 답글은 공개 API 제약으로 자동 탐색되지 않으므로 누락 여부를 `coverage.gaps`에 명시한다.

## 2. 첨부·인용 이미지 직접 판독

`evidence_thread.json`의 `mediaManifest[]`에는 본문 첨부 이미지(`source: "post"`)와 인용 트윗 첨부 이미지(`source: "quote"`)가 모두 번호(`mediaIndex`)와 함께 정리된다.

- 차트, 표, 코드 스크린샷, 발표 슬라이드가 포함된 이미지는 반드시 이미지를 직접 열어 수치를 읽는다.
- 본문 텍스트가 인용 차트의 수치를 요약하거나 해석했더라도, 실제 차트 이미지의 축·단위·기준 시점을 직접 대조한다.
- 원문 텍스트 주장과 이미지 속 수치가 어긋나면 양쪽을 모두 기록하고 출처(`post text`, `post media`, `quote media`)를 밝힌다.
- 해상도 부족, 잘림, 축 라벨 누락, 다운로드 실패로 확인하지 못한 항목은 추정하지 않고 `unresolved[]`와 `gaps[]`에 남긴다.

## 3. 발화자 귀속과 사실 정리

- **원저자 발화**(`posts[]`)와 **인용 원문 발화**(`quotedPost`)를 한 사람의 주장으로 섞지 않는다.
  각 주장에 `@handle`과 위치(`post #N`, `x:<statusId>`)를 함께 적는다.
- 단축 링크나 외부 참조 URL은 `links[]`에서 확인하고, 본문이 인용한 외부 기사·리포트를 직접 열지 않았다면 "외부 링크 원문 미확인"을 구분해 적는다.
- 호출자 지정 템플릿이 없으면 [출력 프로파일](references/profiles.md)에서 스레드 성격(`thread-breakdown`, `chart-commentary`, `quote-debate`, `release-announcement`)에 맞는 구성을 따른다.

## 4. 검증과 재사용 산출물

최종 요약 파일(`$SUMMARY_MD`)을 돌려주기 전에 `verify_markdown.py`로 `post #N`·`[post #N]` 범위, 인용한 `x:<statusId>`·X 링크의 실존 여부, 번호 목록 연속성, 쿠키·토큰 혼입 여부를 감사한다.
게시물 번호 검증은 `post` 접두어가 붙은 표기만 검사하므로 GitHub PR·이슈 번호(`[#23]`)와 충돌하지 않는다.

```sh
python3 "$SKILL/scripts/verify_markdown.py" "$SUMMARY_MD" --evidence "$RUN/evidence_thread.json"
```

호출자가 결과를 재사용할 때는 [예시 계약](references/analysis.json)의 필드명(`rootStatusId`, `purpose`, `threadFingerprint`, `access`, `coverage`, `sections[]`, `visualChecks[]`, `findings[]`)에 맞춰 `analysis.json`을 저장한다.
`evidence_thread.json`의 `access.publishable`이 `false`이면 `analysis.json`에도 같은 `access` 값을 그대로 전파한다.
후속 검토, 도메인 분류, DB 적재와 저장은 호출자에 맡긴다.
