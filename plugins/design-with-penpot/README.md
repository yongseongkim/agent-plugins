# Penpot UI 설계·컴포넌트 구조화

Penpot에서 웹·모바일·폴더블 UI를 가장 좁은 화면 폭 기준의 공용 컴포넌트 1벌과 뷰포트별 외곽 셸(Shell) 보드로 나누어 설계하고 정리하는 플러그인입니다.
도형 이름 오류, 컴포넌트 폴더 중복, 배지 밖 글자 잘림, 인접 문구 겹침을 코드로 먼저 검사해 시안이 깨지거나 구현 코드와 어긋나는 일을 막습니다.

```text
코드 색상·글꼴 확인 --> 컴포넌트 1벌 등록 (최소 폭 기준 createComponent)
  --> 외곽 셸 기준 보드 (.instance() 배치 · 50% 힌지 회피 · Focus Area)
    --> penpot_guard.js 레이아웃 검사 (글자 잘림·형제 겹침·경로 중복 0건)
      --> export_shape PNG 육안 확인 · 과도기 시안 정리
```

화살표(`-->`)는 토큰 확인부터 레이아웃 검사와 이미지 확인까지의 실행 순서입니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [design-with-penpot 스킬](skills/design-with-penpot/SKILL.md) | 코드 색상·글꼴 확인, 최소 폭 기준 로컬 컴포넌트 1벌 등록, 폴더블 `50%` 힌지 회피와 `Focus Area` 정렬, 레이아웃 검사 및 PNG 확인 지침 |
| [반응형·폴더블 외곽 셸 가이드](skills/design-with-penpot/references/responsive-shells.md) | `Mobile`·`Fold & Duo`·`Desktop` 3단계 외곽 셸 배치 계약, 바텀시트 헤더 드래그 영역과 데스크톱 텍스트 선택 분리, `penpot_guard.js` 함수 명세 |
| [penpot_guard.js](skills/design-with-penpot/scripts/penpot_guard.js) | 도형 `name` 제어문자 제거(`safeShapeName`), 폴더 중복 없는 컴포넌트 등록(`registerLibraryComponent`), 재실행용 보드·컴포넌트 초기화(`resetSectionAndComponents`), 글자 잘림·겹침 검사(`inspectBoardLayout`) |

## 사용 방법

Penpot에서 대상 파일을 열어 Penpot MCP 플러그인을 연결한 뒤, 새 세션에서 설계하거나 정리할 화면 범위를 요청합니다.

```text
design-with-penpot으로 모바일과 폴드 펼침 화면의 바텀시트 시안을 그려줘.
design-with-penpot으로 중복된 화면 보드를 공용 컴포넌트 1벌과 3단계 외곽 셸 보드로 정리해줘.
```

`penpot_guard.js`의 레이아웃 검사 동작과 문서 안의 ASCII 다이어그램 정렬을 함께 확인하려면 저장소 루트에서 아래 테스트를 실행합니다.

```sh
python3 -m unittest discover -s tests -p test_design_with_penpot.py -v
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
