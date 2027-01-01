# 영상 분석

YouTube 영상이나 로컬 동영상의 자막·음성 전사·화면 OCR(광학 문자 인식)과 원본 프레임을 재생 시각에 맞춰 대조하고, 타임스탬프 링크와 재사용용 `analysis.json`을 만드는 플러그인입니다.
예를 들어 “새로고침한 뒤에도 입력한 값이 남아 있는 장면이 어디야?”라고 물으면 근거가 된 장면의 재생 시각과 링크를 함께 돌려줍니다.

```text
+-----------------------------------------------------------------------+
| video-analysis workflow                                               |
|                                                                       |
|  Video / URL --> captions + Whisper + Vision OCR --> video_evidence   |
|              --> evidence_timeline.json                               |
|              --> contact_sheet / local_vlm (opt) --> inspect_frames   |
|              --> verify_markdown.py + analysis.json (caller reuse)    |
+-----------------------------------------------------------------------+
```

화살표(`-->`)는 자막·전사·OCR 수집과 타임라인 정규화, 격자·로컬 VLM(선택)·원본 프레임 판독, 인용 검증과 `analysis.json` 생성까지의 실행 순서입니다.

## 분석 방식

자막, Whisper 음성 전사, Vision OCR 화면 글자를 하나의 재생 타임라인(`evidence_timeline.json`)에 모아 대조합니다.
화면 아래 같은 자리에서 발표자의 말에 맞춰 글자가 바뀐다면 화면에 입힌 자막으로 판단하고 중복 근거로 세지 않습니다.
장면 전환이 많거나 대사가 적은 영상은 `contact_sheet.py`로 컷별 프레임을 격자 이미지로 먼저 훑고, 작은 UI 글자나 수치가 모호한 구간만 `inspect_frames.py`로 원본 해상도로 잘라 확인합니다.

확인할 프레임이 많거나 글자 없는 UI 영역의 위치가 필요하면 프로젝트 로컬 체크포인트(`.video-analysis/local-vlm.json`·`models/`) 또는 머신 공용 캐시에 준비된 로컬 VLM(Qwen 3.5·Qwen 4·Gemma 4)으로 후보 구간과 크롭 좌표를 먼저 좁힙니다.
모델이 없거나 저장 공간이 부족하면 사용자 확인 없이 대용량 가중치를 내려받지 않고 기본 격자·원본 프레임 경로로 바로 이어 갑니다.
머신 전체에서 로컬 VLM을 끄려면 `local_vlm.py config --disable`(`~/.config/video-analysis/local-vlm.json`)을 실행하거나 `VIDEO_ANALYSIS_LOCAL_VLM=off`를 설정합니다.

여행 영상에서 식당에 들렀는지 물었는데 간판만 보이면 간판만 확인했다고 적고, 입장 장면이나 방문 발언을 찾으면 그 구간을 함께 제시합니다.
설명란에서만 소개한 곳은 설명란을 출처로 밝힙니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [video-analysis 스킬](skills/video-analysis/SKILL.md) | 타임라인 구축, 사실 로그 기록, 2단계 프레임 판독, 출처 태그(`captions`·`whisper`·`OCR`·`local-vlm`·`frame`), 요약 검증 지침 |
| [자료 수집 안내](skills/video-analysis/references/collection.md) | `yt-dlp` 미디어·자막·댓글 분리 수집, 차단·프록시·429 우회, MLX Whisper·Vision OCR 실행 명령과 입력 우선순위 |
| [로컬 VLM 가이드](skills/video-analysis/references/local-vlm.md) | `mlx-vlm`(macOS)·`ollama`·OpenAI 호환 서버(Linux/macOS) 설정, 메모리별 모델 선택, `scan`·`locate` 실행 방법 |
| [출력 프로파일](skills/video-analysis/references/profiles.md) | 항목 나열(`catalog`), 작업 절차(`workflow`), 사례 분석(`teardown`), 화면 연출(`visual-breakdown`)별 요약 구성 |
| [analysis.json 예시](skills/video-analysis/references/analysis.json) | 호출자 재사용을 위한 구조화 분석 결과 예시 |
| [video_evidence.py](skills/video-analysis/scripts/video_evidence.py) | 자막·전사·OCR 트랙을 Python 표준 라이브러리만으로 `evidence_timeline.json`에 병합하고 지문(`inputFingerprint`)을 계산 |
| [contact_sheet.py](skills/video-analysis/scripts/contact_sheet.py) | 장면 전환(`--scene-threshold`) 또는 고정 간격(`--interval`)으로 프레임을 격자 시트와 `sheets.json`으로 렌더링 |
| [inspect_frames.py](skills/video-analysis/scripts/inspect_frames.py) | 지정 시각의 원본 해상도 프레임과 정규화 `--crop` 영역을 추출하고 `frames.json`에 기록 |
| [local_vlm.py](skills/video-analysis/scripts/local_vlm.py) | 로컬 VLM 준비 상태 확인(`status`), 다량 프레임 선별(`scan`), 비텍스트 영역 좌표 추출(`locate`), 설정 저장(`config`) |
| [transcribe.py](skills/video-analysis/scripts/transcribe.py) | Apple Silicon에서 MLX Whisper로 단어·구간 타임스탬프 전사(`asr.json`)를 생성 |
| [ocr.swift](skills/video-analysis/scripts/ocr.swift) | macOS Vision으로 프레임 디렉터리에서 정규화 좌표(`boundingBox`)가 포함된 `ocr.jsonl`을 추출 |
| [verify_markdown.py](skills/video-analysis/scripts/verify_markdown.py) | 타임스탬프 링크 초 계산, 영상 길이 초과 여부, 번호 목록 연속성을 자동 감사 |

## 제공 결과와 실행 환경

YouTube 영상은 근거가 된 장면부터 열리는 링크를, 로컬 파일은 플레이어에서 찾아볼 재생 시각을 제공합니다.
최종 Markdown 문서는 `verify_markdown.py`로 타임스탬프 초 계산, 영상 길이 범위, 목록 번호 연속성을 검사한 뒤 돌려줍니다.
다른 작업에 결과를 넘길 때는 `evidence_timeline.json`을 공유하고, 질문별 결론·직접 확인한 장면·미확인 항목을 작업별 `analysis.json`에 기록합니다.

YouTube 자료 수집에는 `yt-dlp`, 원본 프레임 추출에는 FFmpeg를 씁니다.
이미 수집한 자막·전사·OCR을 타임라인으로 묶는 작업과 `ollama`·OpenAI 호환 로컬 VLM 호출은 Python 표준 라이브러리만으로 실행할 수 있습니다.

[플러그인 설치](../README.md#플러그인으로-설치할-때) · [영상 분석 스킬 단독 설치](../README.md#영상-분석-스킬만-설치할-때)
