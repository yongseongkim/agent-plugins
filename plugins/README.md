# 플러그인 사용법

이 저장소의 플러그인을 한 번만 참조하거나 도구에 설치·추가하는 절차를 안내합니다.

## 한 번만 참조할 때

에이전트에 스킬의 `SKILL.md` 링크나 파일 경로를 주고 작업 범위를 알려 줍니다.
예를 들어 [개발 문서·주석 지침](write-dev-docs/skills/write-dev-docs/SKILL.md)과 함께 “이번 변경에서 추가한 주석을 다듬어줘”라고 요청합니다.
[영상 분석](video-analysis/README.md), [PDF 분석](pdf-analysis/README.md), [X 스레드 분석](x-analysis/README.md)처럼 스크립트를 실행하는 작업은 스킬 폴더 전체를 내려받습니다.

## 플러그인으로 설치할 때

사용할 도구의 명령을 실행합니다.
아래 예시는 개발 문서·주석 작성 플러그인(`write-dev-docs`)을 설치합니다.
다른 플러그인을 쓰려면 설치 명령에서 `write-dev-docs`를 `video-analysis`, `pdf-analysis`, `x-analysis`, `engineering-principles`, `generate-icon`, `ascii-system-diagram`, `design-with-penpot`으로 바꿉니다.

### Codex

```sh
codex plugin marketplace add yongseongkim/agent-plugins
codex plugin add write-dev-docs@yongseong-plugins
```

### Claude Code

```sh
claude plugin marketplace add yongseongkim/agent-plugins
claude plugin install write-dev-docs@yongseong-plugins
```

### Antigravity CLI

```sh
git clone https://github.com/yongseongkim/agent-plugins.git
cd agent-plugins
agy plugin install ./plugins/write-dev-docs
```

## 영상 분석 스킬만 설치할 때

루트의 `skills/video-analysis` 경로는 [현재 스킬 폴더](video-analysis/skills/video-analysis/)를 가리키는 심볼릭 링크입니다.
저장소 루트에서 Python 3.9 이상으로 `install.py`를 실행해 `video-analysis` 스킬만 설치합니다.
여러 프로젝트에서 쓸 때는 사용자 계정에 설치합니다.

```sh
python3 install.py --user
```

팀과 공유할 때는 대상 프로젝트의 경로를 지정하고, 설치된 스킬 폴더를 그 프로젝트에 커밋합니다.

```sh
python3 install.py --project /path/to/project
```

기본 설치 대상은 세 도구이며, 하나만 고르려면 `--agent codex`, `--agent claude`, `--agent antigravity` 중 하나를 붙입니다.

| 도구 | 사용자 설치 경로 | 프로젝트 안의 설치 경로 |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/video-analysis/` | `.agents/skills/video-analysis/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/video-analysis/` | `.claude/skills/video-analysis/` |
| [Antigravity](https://antigravity.google/docs/skills) | `~/.gemini/config/skills/video-analysis/` | `.agents/skills/video-analysis/` |

이미 설치한 스킬의 내용이 같으면 그대로 사용합니다.
내용이 다르면 새 파일을 복사하기 전에 설치를 멈추고 충돌한 경로를 출력합니다.
그 폴더와 [배포할 스킬 폴더](video-analysis/skills/video-analysis/)를 비교해 로컬 수정 사항을 확인합니다.
설치한 뒤 새 세션에서 Codex는 `$video-analysis`, Claude Code와 Antigravity는 `/video-analysis`로 스킬을 호출합니다.
영상 링크나 파일 경로와 함께 질문을 적습니다.
준비할 도구와 입력 형식은 [자료 수집 안내](video-analysis/skills/video-analysis/references/collection.md)에 있습니다.

## 플러그인을 추가할 때

아래 경로와 명령은 저장소 루트 기준입니다.

1. `plugins/<플러그인 이름>/plugin.json`과 해당 폴더의 `.claude-plugin/plugin.json`에 같은 이름, 버전, 용도를 적습니다.
2. 그 폴더의 `skills/<스킬 이름>/SKILL.md`에 지침을 씁니다.
   함께 배포할 스크립트와 참고 자료는 해당 스킬 폴더에 둡니다.
3. [Codex 목록](../.agents/plugins/marketplace.json)과 [Claude Code 목록](../.claude-plugin/marketplace.json)에 플러그인을 등록합니다.
4. `agy plugin validate --strict ./plugins/<플러그인 이름>`과 `claude plugin validate .claude-plugin/marketplace.json`으로 구성을 확인합니다.
5. `python3 -m unittest discover -s tests -v`로 플러그인 목록, 훅, 스킬 설치, 아이콘·다이어그램·Penpot·영상·PDF·X 분석 테스트를 실행합니다.
   FFmpeg가 있으면 추출한 프레임의 재생 시각도 검사합니다.
   스킬의 YAML 메타데이터까지 검사하려면 PyYAML이 있는 환경에서 실행하거나 `uv run --with PyYAML python -m unittest discover -s tests -v`를 씁니다.
