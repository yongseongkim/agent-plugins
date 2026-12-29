# X 공개 자료 수집과 한계 안내

`$RUN`은 단일 X 스레드 작업 디렉터리, `$SKILL`은 이 스킬 디렉터리다.
임시 분석이라면 `RUN=$(mktemp -d "${TMPDIR:-/tmp}/x-analysis.XXXXXXXX")`로 작업 디렉터리를 만든다.

## 공개 엔드포인트와 스레드 복원 범위

`fetch_public_x.py`는 인증 없는 공개 엔드포인트(`api.fxtwitter.com`, 폴백 `api.vxtwitter.com`)만 사용한다.

- **부모 체인 역추적**: 게시물에 `replying_to_status`가 있으면 기본으로 같은 작성자의 부모 게시물을 최대 25단계(`--max-depth`)까지 거슬러 올라가 스레드 순서대로 정렬한다.
  다른 계정의 원문에 단 답글까지 함께 보려면 `--include-other-authors`를 붙인다.
- **하위 답글 한계**: 비인증 공개 단건 조회는 상위(`replyToId`) 링크만 제공하므로, 첫 번째 게시물 URL만 입력하면 그 아래 이어진 자가 스레드나 타인 댓글은 자동 수집되지 않는다.
  스레드 전체가 필요하면 마지막 게시물 URL을 넘기거나, 여러 게시물 JSON 파일을 `x_evidence.py`에 함께 전달한다.
- **차단·비공개 처리**: HTTP `401/403/404/429/451`을 만나면 쿠키·토큰·우회 수단을 쓰지 않고 `status: "blocked"` JSON과 종료 코드 `1`로 중단한다.

## 작업 디렉터리 구조

```text
$RUN/
  raw_thread.json            # fetch_public_x.py 또는 호출자가 제공한 공개 원본 JSON
  evidence_thread.json       # 정규화된 스레드·인용 트리·mediaManifest[]·inputFingerprint
  media/
    media-001-<id>.png       # 본문·인용 트윗에서 내려받은 공개 이미지
    media-002-<quotedId>.png
  summary.md                 # verify_markdown.py 검증을 통과한 요약 문서
  analysis.json              # 호출자 재사용용 구조화 분석 결과
```

## 인용 트윗과 미디어 취급

- `x_evidence.py`는 게시물 본문에 직접 붙은 미디어(`source: "post"`)와 인용 트윗에 붙은 미디어(`source: "quote"`)를 모두 `mediaManifest[]`에 번호순으로 모은다.
- `--download-media`는 `http`/`https` 공개 이미지 URL에 대해서만 파일당 20 MiB 상한으로 내려받는다.
  동영상(`kind: "video"`)이나 다운로드에 실패한 이미지는 `coverage.gaps`에 남기고, 영상 내용 분석이 필요하면 `video-analysis` 스킬로 넘긴다.
