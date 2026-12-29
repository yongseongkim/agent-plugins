# 반응형·폴더블 외곽 셸 가이드

공용 내부 컴포넌트 1벌을 `Mobile`·`Fold & Duo`·`Desktop` 3단계 외곽 셸에 배치할 때 지킬 레이아웃 계약과 `penpot_guard.js` 사용 패턴을 정리한다.

## 3단계 외곽 셸 배치 계약

실제 애플리케이션 코드와 Penpot `02 / 3-Layout Shell Reference` 보드는 아래 5가지 축만 뷰포트별로 분기하고, 내부 카드·상세·필터 컴포넌트는 한 벌을 공유한다.

```text
+--------------------------------------------------------------------------+
| Shared UI Components (min-width Base, e.g. 320px)                        |
| Card / Detail Panel / Sheet Peek / SheetModal -> .instance()             |
+--------------------------------------------------------------------------+
             |                         |                         |
             v                         v                         v
+------------------------+ +------------------------+ +--------------------+
| Shell 01: Mobile       | | Shell 02: Fold & Duo   | | Shell 03: Desktop  |
| - 1-row AdaptiveTopBar | | - Left Search Pill     | | - 408px Sidebar    |
| - Full-width PeekSheet | | - Left PeekSheet 320px | | - Header drag OFF  |
| - Modal: bottom-full   | | - Right Focus Area     | | - Modal: center    |
+------------------------+ +------------------------+ +--------------------+
```

화살표(`->`, `v`)는 단일 컴포넌트 라이브러리가 3단계 외곽 셸의 인스턴스로 배치되는 방향이다.

| 항목 | `Mobile` (소형 단일 화면) | `Fold & Duo` (펼침·소형 태블릿) | `Desktop` (데스크톱 웹) |
| --- | --- | --- | --- |
| 상단 크롬 | 1줄 통합 상단 바 (탐색 시 상단 풀탭으로 접힘) | 좌상단 플로팅 검색 필(시트와 같은 폭) + 우상단 컨트롤 | 사이드바 내부 브랜드·검색 + 캔버스 상단 컨트롤 |
| 패널 그릇 | 전체 폭 드래그 바텀시트 (`peek`·`half`·`full`) | 좌측 도킹 드래그 바텀시트 (`Mobile`과 단일 `Snap` 공유) | 좌측 고정 풀하이트 사이드바 (접기 핸들 없음) |
| 헤더 터치 | `[data-sheet-header]` 전체 드래그·탭 ON | `[data-sheet-header]` 전체 드래그·탭 ON | 드래그 OFF (제목·주소 텍스트 드래그 선택 유지) |
| 전역 오버레이 | `bottom-full` (전체 폭 하단 시트) | `bottom-left` (좌측 시트 축 도킹 · `50%` 힌지 회피) | `center` (화면 중앙 모달) |
| 유효 영역 여백 | 하단 시트 높이 + 상단 바 높이 제외 | 좌측 시트 폭 + 여백을 뺀 우측 `Focus Area` 기준 | 좌측 고정 사이드바 폭을 뺀 우측 캔버스 기준 |

## 폴더블 경계값과 힌지·Focus Area 설계

- 실제 폴더블 기기(예: Galaxy Z Fold 시리즈 펼침 세로 모드)의 브라우저 CSS 뷰포트 폭(`window.innerWidth`)은 화면 배율 설정에 따라 `673px ~ 768px` 사이에 걸친다.
  일반 바형 스마트폰과 커버 화면 세로 폭은 `~440px` 이하이므로, 브레이크포인트를 정할 때는 기기 실측 CSS 폭과 Android Medium Window Size Class(`600dp`)를 함께 검토한다.
- `Fold & Duo` 시안 보드에는 중앙 `50%` 세로 힌지 기준선과 우측 `Focus Area` 점선 프레임을 명시해 시트, 검색 패널, 필터·로그인 모달이 힌지를 침범하지 않음을 시각적으로 증명한다.
- 포인터 캡처(`setPointerCapture`)를 쓰는 바텀시트 헤더 위임 드래그에서는 브라우저가 합성 `click` 이벤트의 `target`을 컨테이너로 재지정할 수 있다.
  탭 토글은 `pointerup`(`!moved && |deltaX| < threshold`)에서 바로 처리하고 버튼 `onClick`은 짧은 타임스탬프 창(`~120ms`)으로 중복 실행만 막아 키보드 `Enter`·`Space` 접근성을 함께 지킨다.

## `penpot_guard.js` 실행 패턴

`execute_code` 첫 호출에서 `scripts/penpot_guard.js`의 함수를 `storage.penpotGuard`에 등록해 두면 이후 단계에서 그대로 재사용할 수 있다.

```javascript
// 1. 멱등 초기화 (기존 섹션 보드와 같은 카테고리의 컴포넌트를 정리)
storage.penpotGuard.resetSectionAndComponents(penpot, sysPage, {
  sectionPrefixes: ['01 /', '02 /'],
  componentPaths: ['Chrome', 'Sheet', 'Card', 'Panel', 'Modal'],
});

// 2. 안전한 도형 이름과 중복 폴더 없는 컴포넌트 등록
board.name = storage.penpotGuard.safeShapeName(rawTitle, 'Card');
storage.penpotGuard.registerLibraryComponent(
  penpot,
  cardBoard,
  'Card / Place Card (320px Base)',
  '3개 레이아웃 공용 장소 카드',
);

// 3. 레이아웃 반영 대기 후 기하·경로 무결성 자동 검사
await penpot.waitForLayoutUpdate();
const layoutReport = storage.penpotGuard.inspectBoardLayout(sectionBoard);
const pathIssues = storage.penpotGuard.auditComponentPaths(
  penpot.library.local.components,
);
return { layoutReport, pathIssues };
```

`layoutReport.ok`가 `false`이거나 `pathIssues`가 비어 있지 않으면 `export_shape`를 호출하기 전에 잘린 배지 폭(`resize`)이나 겹친 캡션 좌표·폭을 먼저 고친다.
