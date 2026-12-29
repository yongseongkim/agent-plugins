# 개인 에이전트 플러그인

개발 문서·주석 작성, ASCII 시스템 구조도, 엔지니어링 원칙, 영상 분석, 서비스 로고·앱 아이콘 제작, 범용 콘텐츠 수집·정리에 쓰는 [에이전트 플러그인](plugins/)을 모았습니다.

## 설치

개발 문서와 주석을 작성·교정하는 `write-dev-docs` 플러그인을 설치하려면 사용하는 도구의 명령을 실행합니다.

Codex CLI에서는 마켓플레이스를 등록한 뒤 플러그인을 추가합니다.

```sh
codex plugin marketplace add yongseongkim/agent-plugins
codex plugin add write-dev-docs@yongseong-plugins
```

Claude Code에서는 마켓플레이스를 등록한 뒤 플러그인을 설치합니다.

```sh
claude plugin marketplace add yongseongkim/agent-plugins
claude plugin install write-dev-docs@yongseong-plugins
```

Antigravity CLI(`agy`)에서는 저장소를 내려받은 뒤 로컬 경로로 설치합니다.
이미 내려받았다면 저장소 루트에서 마지막 줄만 실행합니다.

```sh
git clone https://github.com/yongseongkim/agent-plugins.git
cd agent-plugins
agy plugin install ./plugins/write-dev-docs
```

## 사용 방법

설치한 뒤 작업할 프로젝트에서 새 세션을 열고 아래처럼 요청합니다.
Claude Code와 Antigravity에서는 주석, 한국어 문구, Markdown 파일을 처음 수정할 때 대화마다 한 번 자동으로 스킬을 읽도록 안내하며, Codex에서는 프롬프트로 스킬을 지정해 호출합니다.

```text
write-dev-docs로 이번 PR의 주석을 다듬어줘.
write-dev-docs로 온보딩 가이드 구조를 잡아줘.
source-intake로 이 YouTube 영상과 리서치 글을 source_item.json으로 정리해줘.
```

다른 플러그인의 설치 명령과 단독 설치 절차는 [플러그인 사용법](plugins/README.md)에 있으며, 범용 콘텐츠 수집·정리 사용법은 [source-intake 안내](plugins/source-intake/README.md)에서 볼 수 있습니다.
