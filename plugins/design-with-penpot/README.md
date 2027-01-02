# Penpot UI 설계·컴포넌트 구조화

Penpot에서 웹·모바일·폴더블 UI를 최소 폭 기준 공용 컴포넌트 1벌과 뷰포트별 외곽 셸(Shell) 보드로 설계·정리하는 플러그인입니다.
사전 디자인 시스템 계약(레이아웃 변주·밀도 다이얼, 첫 화면 진입 구성)과 검증된 개인 디자인 프로파일을 적용해 일관된 기준선을 먼저 잡습니다.
이어서 레이아웃 충돌·동심원 곡률·카드 `3`중 중첩·유색 배경 위 회색 텍스트·수직 키라인·WCAG(Web Content Accessibility Guidelines) 명도 대비·이모지 아이콘·터치 타깃을 코드로 먼저 검사한 뒤 PNG 정성 비평으로 마감합니다.

```text
토큰·프로파일 확정 (코드 토큰 / 00 Tokens)
  --> 컴포넌트 1벌 등록 (최소 폭 기준 · 필수 상태 · 동심원 곡률 · 키라인)
    --> 외곽 셸 기준 보드 (.instance() 배치 · 50% 힌지 회피 · Focus Area)
      --> penpot_guard.js 검사 (레이아웃 · 시각 완성도 · WCAG 대비 · 경로 감사)
        --> export_shape PNG 육안 확인 · 과도기 시안 정리
```

화살표(`-->`)는 토큰·프로파일 확정부터 자동 검사와 이미지 확인까지의 실행 순서입니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [design-with-penpot 스킬](skills/design-with-penpot/SKILL.md) | 코드 토큰 확인·그린필드 계약 확정, 최소 폭 기준 로컬 컴포넌트 1벌과 상태 등록, 폴더블 `50%` 힌지 회피, 시각 완성도·접근성 자동 감사와 PNG 정성 비평 지침 |
| [디자인 시스템 계약과 검증 프로파일](skills/design-with-penpot/references/design-profiles.md) | `00 / Tokens & Style Spec` 사전 확정 기준(`LAYOUT_VARIANCE`·`VISUAL_DENSITY` 다이얼, 첫 화면 진입 구성)과 실전 검증 프로파일 2종(`sunrei` 웜 페이퍼 지도·폴더블 셸, `robinhood` 편집형 공공 데이터 하이라이터) 및 확장 규칙 |
| [반응형·폴더블 외곽 셸 가이드](skills/design-with-penpot/references/responsive-shells.md) | `Mobile`·`Fold & Duo`·`Desktop` 3단계 외곽 셸 배치 계약, 바텀시트 헤더 드래그 영역과 데스크톱 텍스트 선택 분리, `penpot_guard.js` 함수 명세 |
| [시각 완성도와 접근성 검수 가이드](skills/design-with-penpot/references/visual-craft.md) | 교차 축 수평 정렬·`4px` 간격 리듬, 광학 정렬·플로팅 다층 그림자·동심원 곡률, WCAG 명도 대비·카드 `3`중 중첩·유색 배경 위 회색 텍스트 기준, `auditVisualCraft` 9종 명세와 PNG 정성 비평(`critique`) 체크리스트 |
| [penpot_guard.js](skills/design-with-penpot/scripts/penpot_guard.js) | 도형 `name` 제어문자 제거(`safeShapeName`), 폴더 중복 없는 컴포넌트 등록(`registerLibraryComponent`), 보드·컴포넌트 초기화(`resetSectionAndComponents`), 글자 잘림·겹침(`inspectBoardLayout`), 대비 계산(`computeContrastRatio`) 및 시각·접근성 감사(`auditVisualCraft`) |

## 사용 방법

Penpot에서 대상 파일을 열어 Penpot MCP 플러그인을 연결한 뒤, 새 세션에서 설계하거나 정리할 화면 범위를 요청합니다.

```text
design-with-penpot으로 모바일과 폴드 펼침 화면의 바텀시트 시안을 그려줘.
design-with-penpot으로 robinhood 편집형 하이라이터 프로파일에 sunrei 폴더블 셸을 조합해 새 대시보드 시안을 잡아줘.
design-with-penpot으로 이 대시보드 시안의 간격·모서리 곡률·명도 대비·이모지 아이콘을 점검하고 다듬어줘.
```

`penpot_guard.js`의 레이아웃·시각 완성도·접근성 검사 동작과 문서 안의 ASCII 다이어그램 정렬을 함께 확인하려면 저장소 루트에서 아래 테스트를 실행합니다.

```sh
python3 -m unittest discover -s tests -p test_design_with_penpot.py -v
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
