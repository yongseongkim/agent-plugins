# 반응형·폴더블 외곽 셸 가이드

공용 내부 컴포넌트 1벌을 `Mobile`·`Fold & Duo`·`Desktop` 3단계 외곽 셸에 배치할 때 지킬 레이아웃 계약과 `penpot_guard.js` 함수 명세를 정리한다.

## 3단계 외곽 셸 배치 계약

애플리케이션 코드와 Penpot 외곽 셸 기준 보드(`02 / 3-Layout Shell Reference`)는 내부 카드·상세·필터 컴포넌트를 한 벌만 공유한다.
뷰포트에 따라 달라지는 요소는 아래 그림과 표의 다섯 가지 외곽 배치 규칙뿐이다.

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
| 패널 컨테이너 | 전체 폭 드래그 바텀시트 (`peek`·`half`·`full`) | 좌측 도킹 드래그 바텀시트 (`Mobile`과 단일 `Snap` 공유) | 좌측 고정 풀하이트 사이드바 (접기 핸들 없음) |
| 헤더 터치 | `[data-sheet-header]` 전체 드래그·탭 ON | `[data-sheet-header]` 전체 드래그·탭 ON | 드래그 OFF (제목·주소 텍스트 드래그 선택 유지) |
| 전역 오버레이 | `bottom-full` (전체 폭 하단 시트) | `bottom-left` (좌측 시트 축 도킹 · `50%` 힌지 회피) | `center` (화면 중앙 모달) |
| 포커싱 유효 영역 | 상단 바와 하단 시트 높이를 뺀 나머지 영역 | 좌측 시트 폭과 여백을 뺀 우측 `Focus Area` | 좌측 고정 사이드바 폭을 뺀 우측 캔버스 |

## 폴더블 경계값과 힌지·Focus Area 규칙

- 폴더블 기기(예: Galaxy Z Fold 시리즈 펼침 세로 모드)의 브라우저 CSS 뷰포트 폭(`window.innerWidth`)은 화면 배율 설정에 따라 `673px ~ 768px` 사이에 걸친다.
  일반 바형 스마트폰과 폴드 커버 화면의 세로 모드 CSS 폭은 `440px` 이하다.
  폴더블 전환 기준폭을 정할 때는 대상 기기의 실측 `window.innerWidth`와 Android Medium Window Size Class(`600dp`)를 함께 확인한다.
- `Fold & Duo` 시안 보드에는 중앙 `50%` 세로 힌지 기준선과 우측 `Focus Area` 점선 프레임을 함께 그려 시트, 검색 패널, 필터·로그인 모달이 힌지를 침범하지 않음을 보여 준다.
- 바텀시트 컨테이너에서 `setPointerCapture`를 호출하면 브라우저는 뒤이어 발생하는 합성 `click` 이벤트의 `target`을 원래 자식 요소 대신 컨테이너로 바꾼다.
  포인터 탭 토글은 `pointerup` 시점에 이동 거리가 임계값 미만(`!moved && Math.abs(deltaX) < thresholdPx`)일 때 바로 실행한다.
  핸들 `<button>`의 `onClick`은 `pointerup` 직후 `120ms` 동안만 무시해 중복 토글을 막고 키보드 `Enter`·`Space` 조작은 그대로 살린다.

## `penpot_guard.js` 함수 명세와 실행 예시

[`scripts/penpot_guard.js`](../scripts/penpot_guard.js)는 Penpot MCP `execute_code`의 `storage` 객체와 로컬 Node.js 테스트에서 동일하게 동작하는 순수 JavaScript 모듈이다.

| 함수 | 주요 매개변수와 기본값 | 반환값과 동작 |
| --- | --- | --- |
| `safeShapeName(raw, fallback = "Shape")` | 원본 문자열 `raw`, 빈 값 대체 문자열 `fallback` | 개행·탭·널 문자·백틱을 공백으로 치환하고 `60`자로 자른 안전한 도형 이름을 반환한다 |
| `registerLibraryComponent(penpot, board, fullName, annotation = null)` | `"Category / Name"` 형식 이름, 선택 설명 문자열 | 슬래시 기준 `path`와 `name`을 분리해 폴더 중복 없이 로컬 컴포넌트를 등록하고 설명을 `295`자로 제한한다 |
| `auditComponentPaths(components)` | `penpot.library.local.components` 배열 | 인접 중복 경로(`Category / Category`)나 미분리 슬래시가 남은 컴포넌트 목록을 반환한다(정상이면 `[]`) |
| `resetSectionAndComponents(penpot, page, options = {})` | `sectionPrefixes`, `componentPaths`, `componentPrefixes` | 일치하는 최상위 보드와 기존 컴포넌트를 삭제하고 `{ removedBoards, removedComponents }` 개수를 반환한다 |
| `inspectBoardLayout(rootBoard, options = {})` | 검사 대상 루트 보드, `tolerancePx = 2` (단위: `px`) | 숨김 도형을 제외하고 잘린 텍스트와 겹친 형제 텍스트를 찾아 `{ ok, textClipped, siblingTextOverlaps }`를 반환한다 |
| `computeContrastRatio(fgInput, bgInput)` | 전경·배경 HEX 문자열(`#RGB`·`#RRGGBB`·`#RRGGBBAA`) 또는 RGB 객체 | 알파 합성 뒤 WCAG 2.1 상대 휘도 명도 대비(`1`~`21`)를 반환한다(입력이 잘못됐거나 배경 불투명도가 `0.99` 미만이면 `null`) |
| `auditVisualCraft(rootBoard, options = {})` | 검사 대상 루트 보드, `minKeylineDriftPx = 3`, `maxKeylineDriftPx = 9`, `allCapsHeaderThreshold = 3`, `minNormalTextContrast = 4.5`, `minLargeTextContrast = 3.0`, `minFontSizePx = 11`, `minTouchTargetPx = 44`, `maxCardNestingDepth = 2` (`minTouchTargetPx`·`maxCardNestingDepth`는 `0`이면 검사 생략), `minTintedBgChroma = 18` (`0~255`), `minTintedBgSaturation = 0.25` (`0~1`, 단위: `px` · 대비율 · 채도) | 동심원 모서리 역전, 키라인 흔들림, 비그리드 간격, AI 문구·이모지 아이콘, 저대비 텍스트, 극소 폰트, 소형 터치 타깃, `3`겹 이상 카드 중첩, 유색 배경 위 채도 낮은 회색 텍스트를 찾아 `{ ok, nestedRadiusPinch, nearMissKeylines, irregularStackGaps, aiCopySmells, lowTextContrast, tinyText, smallTouchTargets, excessiveCardNesting, grayTextOnTintedBg }`를 반환한다 |

아래 예시는 `execute_code` 안에서 기존 섹션을 초기화하고 컴포넌트를 등록한 뒤, 레이아웃 반영 직후 잘림·시각 완성도·경로 중복을 함께 검사하는 순서다.

```javascript
// 1. 기존 섹션 보드와 같은 카테고리의 컴포넌트를 먼저 비운다.
storage.penpotGuard.resetSectionAndComponents(penpot, sysPage, {
  sectionPrefixes: ['01 /', '02 /'],
  componentPaths: ['Chrome', 'Sheet', 'Card', 'Panel', 'Modal'],
});

// 2. 제어문자를 제거한 이름으로 도형을 만들고 중복 폴더 없이 컴포넌트를 등록한다.
board.name = storage.penpotGuard.safeShapeName(rawTitle, 'Card');
storage.penpotGuard.registerLibraryComponent(
  penpot,
  cardBoard,
  'Card / Place Card (320px Base)',
  '3개 레이아웃 공용 장소 카드',
);

// 3. 비동기 레이아웃 계산이 끝난 뒤 글자 잘림·겹침, 시각 완성도, 폴더 경로를 검사한다.
await penpot.waitForLayoutUpdate();
const layoutReport = storage.penpotGuard.inspectBoardLayout(sectionBoard);
const craftReport = storage.penpotGuard.auditVisualCraft(sectionBoard);
const pathIssues = storage.penpotGuard.auditComponentPaths(
  penpot.library.local.components,
);
return { layoutReport, craftReport, pathIssues };
```

`layoutReport.ok`나 `craftReport.ok`가 `false`이거나 `pathIssues`가 비어 있지 않으면 `export_shape`를 호출하기 전에 잘린 배지 폭(`resize`), 겹친 캡션 좌표, 모서리 반경, 키라인 정렬, 명도 대비, 터치 타깃, 이모지 아이콘, `3`겹 이상 카드 중첩, 유색 배경 위 회색 텍스트를 먼저 고친다.
