# Penpot UI 설계·컴포넌트 구조화

Penpot에서 웹·모바일·폴더블 UI를 가장 좁은 화면 폭 기준의 공용 컴포넌트 1벌과 뷰포트별 외곽 셸(Shell) 보드로 나누어 설계하고 정리하는 플러그인입니다.
도형 이름 오류, 컴포넌트 폴더 중복, 배지 밖 글자 잘림, 인접 문구 겹침뿐 아니라 동심원 모서리 곡률 역전, 들쭉날쭉한 수직 키라인, 불규칙한 블록 간격, AI 특유의 합성 문구까지 코드로 먼저 검사해 시안 완성도를 높입니다.

```text
코드 색상·글꼴 확인 --> 컴포넌트 1벌 등록 (최소 폭 기준 · 동심원 곡률 · 키라인 정렬)
  --> 외곽 셸 기준 보드 (.instance() 배치 · 50% 힌지 회피 · Focus Area)
    --> penpot_guard.js 검사 (inspectBoardLayout + auditVisualCraft + 경로 감사)
      --> export_shape PNG 육안 확인 · 과도기 시안 정리
```

화살표(`-->`)는 토큰 확인부터 레이아웃·시각 완성도 검사와 이미지 확인까지의 실행 순서입니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [design-with-penpot 스킬](skills/design-with-penpot/SKILL.md) | 코드 색상·글꼴 확인, 최소 폭 기준 로컬 컴포넌트 1벌 등록, 폴더블 `50%` 힌지 회피, 동심원 곡률·키라인·도메인 문구 정돈, 자동 검사 및 PNG 확인 지침 |
| [반응형·폴더블 외곽 셸 가이드](skills/design-with-penpot/references/responsive-shells.md) | `Mobile`·`Fold & Duo`·`Desktop` 3단계 외곽 셸 배치 계약, 바텀시트 헤더 드래그 영역과 데스크톱 텍스트 선택 분리, `penpot_guard.js` 함수 명세 |
| [시각 완성도와 AI 티 제거 가이드](skills/design-with-penpot/references/visual-craft.md) | 교차 축 수평 정렬과 `4px` 간격 리듬, 수직 키라인·트리 연결선, 동심원 모서리 반경(`R_outer = R_inner + padding`), 요약 밀도 절제 및 실제 도메인 문구 기준 |
| [penpot_guard.js](skills/design-with-penpot/scripts/penpot_guard.js) | 도형 `name` 제어문자 제거(`safeShapeName`), 폴더 중복 없는 컴포넌트 등록(`registerLibraryComponent`), 보드·컴포넌트 초기화(`resetSectionAndComponents`), 글자 잘림·겹침(`inspectBoardLayout`) 및 시각 완성도 감사(`auditVisualCraft`) |

## 사용 방법

Penpot에서 대상 파일을 열어 Penpot MCP 플러그인을 연결한 뒤, 새 세션에서 설계하거나 정리할 화면 범위를 요청합니다.

```text
design-with-penpot으로 모바일과 폴드 펼침 화면의 바텀시트 시안을 그려줘.
design-with-penpot으로 중복된 화면 보드를 공용 컴포넌트 1벌과 3단계 외곽 셸 보드로 정리해줘.
design-with-penpot으로 이 대시보드 시안의 간격·모서리 곡률·키라인 정렬을 다듬어 AI 티를 없애줘.
```

`penpot_guard.js`의 레이아웃·시각 완성도 검사 동작과 문서 안의 ASCII 다이어그램 정렬을 함께 확인하려면 저장소 루트에서 아래 테스트를 실행합니다.

```sh
python3 -m unittest discover -s tests -p test_design_with_penpot.py -v
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
