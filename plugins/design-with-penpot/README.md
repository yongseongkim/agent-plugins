# Penpot UI 설계·컴포넌트 구조화

Penpot MCP로 웹·모바일·폴더블 UI 시안을 최소 폭 기준 공용 컴포넌트 1벌과 반응형 외곽 셸(Shell Reference) 보드로 설계·정리하고, 텍스트 잘림·겹침·경로 중복을 자동 검사하는 플러그인입니다.

```text
코드 토큰·팔레트 확인 --> 컴포넌트 1벌 등록 (최소 폭 기준 createComponent)
  --> 외곽 셸 기준 보드 (.instance() 배치 · 50% 힌지 회피 · Focus Area)
    --> penpot_guard.js 기하 검사 (텍스트 클리핑·형제 겹침·경로 중복 0건)
      --> export_shape PNG 육안 검수 · 과도기 시안 정리
```

화살표(`-->`)는 토큰 확인부터 기하·시각 검증까지의 실행 순서입니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [design-with-penpot 스킬](skills/design-with-penpot/SKILL.md) | 코드 토큰 선추출, 최소 폭 기준 로컬 컴포넌트 1벌 등록, 폴더블 `50%` 힌지 회피 및 `Focus Area` 정렬, 기하·PNG 이중 검수 지침 |
| [반응형·폴더블 외곽 셸 가이드](skills/design-with-penpot/references/responsive-shells.md) | `Mobile`·`Fold & Duo`·`Desktop` 3단계 외곽 셸 계약, 바텀시트 헤더 전체 드래그 영역과 데스크톱 텍스트 선택 분리, 과도기 보드 정리 기준 |
| [penpot_guard.js](skills/design-with-penpot/scripts/penpot_guard.js) | `shape.name` 제어문자 제거(`safeShapeName`), 폴더 중복 없는 컴포넌트 등록(`registerLibraryComponent`), 멱등 보드 갱신(`resetSectionAndComponents`), 텍스트 잘림·형제 겹침 자동 검사(`inspectBoardLayout`) |

## 빠른 실행 예시

포함된 `penpot_guard.js`는 외부 의존성 없이 Penpot MCP의 `execute_code`(`storage.penpotGuard`)와 로컬 Node.js 테스트 환경 양쪽에서 그대로 동작합니다.

```sh
# Node.js에서 penpot_guard.js 모듈 로드 및 자가 검증 테스트 실행
python3 -m unittest discover -s tests -p test_design_with_penpot.py -v
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
