# X 자료 수집과 한계 안내

공개 X 엔드포인트 수집 방식, 명시적 로컬 세션 폴백 조건, 스레드 복원 범위, 작업 디렉터리 구조와 미디어 다운로드 제한을 정리한다.
`$RUN`은 단일 X 스레드 작업 디렉터리, `$SKILL`은 이 스킬 디렉터리다.
임시 분석이라면 `RUN=$(mktemp -d "${TMPDIR:-/tmp}/x-analysis.XXXXXXXX")`로 작업 디렉터리를 만든다.

## 공개 엔드포인트와 스레드 복원 범위

`fetch_public_x.py`는 기본으로 인증 없는 공개 엔드포인트(`api.fxtwitter.com`, 폴백 `api.vxtwitter.com`)만 사용하며 JSON 응답 크기를 10 MiB로 제한한다.
공개 수집 결과에는 `"accessTier": "public"`과 `"publishable": true`가 기록된다.

- **부모 체인 역추적**: 게시물에 `replying_to_status`가 있으면 기본으로 같은 작성자의 부모 게시물을 최대 25단계(`--max-depth`)까지 거슬러 올라가 스레드 순서대로 정렬한다.
  다른 계정의 원문에 단 답글까지 함께 보려면 `--include-other-authors`를 붙인다.
- **후속 답글 한계**: 비인증 공개 단건 조회는 부모 게시물(`replyToId`) 링크만 제공하므로, 루트 게시물 URL만 입력하면 뒤에 이어지는 자가 스레드나 타인 답글은 자동 수집되지 않는다.
  스레드 전체가 필요하면 마지막 게시물 URL을 넘기거나, 여러 게시물 JSON 파일을 `x_evidence.py`에 함께 전달한다.
- **차단·비공개 처리**: 기본 모드에서 HTTP `401/403/404/429/451`을 만나면 쿠키·토큰·우회 수단을 쓰지 않고 `status: "blocked"` JSON과 종료 코드 `1`로 중단한다.
  첫 번째 엔드포인트가 차단 응답을 반환한 뒤 폴백 엔드포인트에서 네트워크 오류가 나더라도 앞선 차단 상태(`BlockedXError`)를 유지해 보고한다.

## 명시적 로컬 세션 폴백 (`--allow-local-session`)

사용자가 팔로우 중인 잠금 계정 게시물처럼 공개 엔드포인트가 `HTTP 401`을 반환하는 글에 한해 `--allow-local-session`으로 로컬 `twitter-cli` 폴백을 켤 수 있다.

- **발동 조건**: 시작 게시물의 공개 조회가 `HTTP 401`로 차단되고 `--allow-local-session`이 명시된 경우에만 실행한다.
  `HTTP 403/404/429/451`은 잠금 계정 승인이 아니므로 폴백하지 않고 `status: "blocked"`로 중단한다.
- **실행 도구와 환경변수**: `PATH`의 `twitter`(`twitter-cli`) 또는 `uvx --from twitter-cli`를 호출한다.
  `--cookie-env <파일>`을 지정하면 `TWITTER_AUTH_TOKEN`, `TWITTER_CT0`, `TWITTER_COOKIE_STRING` 세 키만 읽어 자식 프로세스 환경변수로 전달한다.
  `--cookie-env`는 `--allow-local-session` 없이는 사용할 수 없다.
- **시크릿 격리와 발행 금지 태그**: 출력 JSON에는 표준 게시물 필드만 정규화해 기록하고, 오류 메시지에 포함된 시크릿 값은 `[REDACTED]`로 치환한다.
  폴백 결과에는 `"accessTier": "protected_local_only"`, `"publishable": false`, `"providers": ["twitter_cli_local_session"]`을 기록한다.
  `x_evidence.py`는 여러 JSON 파일을 병합할 때 하나라도 `protected_local_only` 또는 `publishable: false`가 포함되면 전체 `evidence_thread.json`의 `access`를 `protected_local_only` / `publishable: false`로 강등한다.

## 작업 디렉터리 구조

```text
$RUN/
  raw_thread.json            # fetch_public_x.py 또는 호출자가 제공한 공개 원본 JSON
  evidence_thread.json       # 정규화된 스레드·X Articles·인용 트리·mediaManifest[]·inputFingerprint
  media/
    media-001-<id>.png       # 본문·인용 트윗에서 내려받은 공개 이미지
    media-002-<quotedId>.png
  summary.md                 # verify_markdown.py 검증을 통과한 요약 문서
  analysis.json              # 호출자 재사용용 구조화 분석 결과
```

## X Articles·인용 트윗·미디어 취급

- `x_evidence.py`는 장문 X Articles 게시물과 인용된 X Articles에서 `article.title`, `content.blocks`, `cover_media`, `media_entities`를 추출해 본문과 `mediaManifest[]`에 반영한다.
- 게시물 본문에 직접 붙은 미디어(`source: "post"`)와 인용 트윗에 붙은 미디어(`source: "quote"`)를 모두 `mediaManifest[]`에 번호순으로 모은다.
- `--download-media`는 `http`·`https` 공개 이미지 URL에 대해서만 파일당 20 MiB 상한으로 내려받으며, URL 쿼리의 `format` 파라미터(`?format=png` 등)를 경로 확장자보다 우선해 파일 확장자를 맞춘다.
  동영상(`kind: "video"`)이나 다운로드에 실패한 이미지는 `coverage.gaps`에 남기고, 영상 내용 분석이 필요하면 `video-analysis` 스킬로 넘긴다.
