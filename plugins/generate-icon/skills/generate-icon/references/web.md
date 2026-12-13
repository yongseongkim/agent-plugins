# 웹·PWA 자산 생성과 적용

확정한 심볼 SVG로 일반 웹·SPA·Next.js App Router용 아이콘 자산과 백엔드 정적 서빙을 구성하고 검증하는 기준이다.

## 표준 산출물 6종과 배치 경로를 맞춘다

웹 프로젝트는 아래 6종을 한 세트로 맞춘다.
`export_web_icons.py`는 매니페스트를 제외한 아이콘 파일 5종을 생성하고, `site.webmanifest`나 `src/app/manifest.ts`는 프로젝트의 앱 이름과 테마 색상에 맞춰 따로 갱신한다.

| 자산 역할 | 일반 웹 / SPA / 백엔드 정적 루트 | Next.js App Router | 규격과 배경·여백 규칙 |
| --- | --- | --- | --- |
| 벡터 파비콘 | `favicon.svg` | `src/app/icon.svg` | 투명 배경, 외곽 여백 없이 심볼 경계에 맞춘 `viewBox` |
| 멀티 해상도 ICO | `favicon.ico` | `src/app/favicon.ico` | 16·32·48px 투명 RGBA PNG-in-ICO |
| Apple 홈 화면 | `apple-touch-icon.png` | `src/app/apple-icon.png` | 180×180, 모서리까지 채운 단색 배경 + 중앙 55~65% 안전 영역 |
| PWA 아이콘 | `icon-192.png`, `icon-512.png` | `public/icon-192.png`, `public/icon-512.png` | 192×192·512×512, 모서리까지 채운 단색 배경 + 중앙 55~65% 안전 영역 |
| 매니페스트 | `site.webmanifest` | `src/app/manifest.ts` | 192·512px 아이콘 경로와 앱 메타데이터 선언 |

## 외부 이미지 도구 없이 래스터 자산과 ICO를 생성한다

- `rsvg-convert`, ImageMagick, Pillow가 없는 환경에서도 로컬 Chrome·Chromium 계열 브라우저(`--headless=new --default-background-color=00000000`)와 Python 표준 라이브러리(`struct`)만으로 아이콘 5종을 생성할 수 있다.
- 확정한 투명 심볼 SVG(외곽 여백 없음)를 `--symbol`로 넘겨 `$SKILL/scripts/export_web_icons.py`를 실행한다.

```sh
# 일반 웹 / SPA / 정적 루트
python3 "$SKILL/scripts/export_web_icons.py" \
  --symbol /tmp/generate-icon-scratch/final-symbol.svg \
  --layout standard \
  --out-dir frontend/public \
  --app-bg "#FFFFFF" \
  --safe-ratio 0.62

# Next.js App Router
python3 "$SKILL/scripts/export_web_icons.py" \
  --symbol /tmp/generate-icon-scratch/final-symbol.svg \
  --layout nextjs \
  --project-root . \
  --app-bg "#FFFFFF" \
  --safe-ratio 0.62
```

- `--app-icon`을 생략하면 `--symbol` SVG를 `--app-bg` 단색 배경 중앙의 `--safe-ratio` 비율(기본값 `0.62`)에 맞춰 자동으로 감싼다.
  앱 아이콘에 별도 SVG를 쓰려면 `--app-icon /path/to/app-icon.svg`를 함께 넘긴다.
- 공개 앱과 어드민 앱이 분리된 모노레포에서는 심볼 도형(`<path>`)은 그대로 두고 색상만 바꾼 어드민용 SVG를 따로 만든 뒤, 같은 명령을 어드민 프로젝트 경로에 실행한다.

## UI 로고와 백엔드 정적 서빙을 빠뜨리지 않는다

- 웹 UI 헤더·사이드바의 로고 컴포넌트(예: `BrandMark`)는 배경·테두리·외곽 여백이 없는 인라인 `<svg>`를 사용한다.
  같은 페이지에 로고가 두 번 이상 렌더링돼도 그라데이션이 깨지지 않게 React `useId()`나 컴포넌트별 고유 접두사로 `<defs>`의 `id`를 생성한다.
- **프론트엔드와 같은 출처(same-origin)에서 정적 파일을 서빙하는 FastAPI·Express 백엔드가 `/assets`만 마운트하면 루트 아이콘 6종이 404를 반환한다.**
  - 루트 경로 허용 목록(allowlist: `favicon.svg`, `favicon.ico`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest`)에 대한 정적 서빙 라우트를 추가한다.
  - 응답 `Content-Type`을 `.svg`는 `image/svg+xml`, `.ico`는 `image/x-icon`, `.png`는 `image/png`, `.webmanifest`는 `application/manifest+json`으로 지정한다.
  - 허용 목록의 6종은 `200` 응답과 각 MIME 타입을 반환하고, 목록에 없는 경로는 `404`를 반환하는 회귀 테스트를 함께 추가한다.

## 문서와 최종 검증을 마친다

- `README.md` 상단 아이콘은 GitHub Markdown이 SVG를 다르게 렌더링하는 문제를 피하기 위해 `icon-192.png` 같은 PNG 파일을 우선 참조한다.
- `AGENTS.md`에 웹·UI 로고(외곽 여백 없는 투명 심볼)와 앱 아이콘(모서리까지 채운 단색 배경과 안전 영역)의 분리 규칙, 파일 위치, 어드민 앱 색상을 나눈 이유를 기록한다.
- 커밋 전에 `verify_icons.py`로 자산 구조와 픽셀을 검사한다.

```sh
# 일반 웹
python3 "$SKILL/scripts/verify_icons.py" web frontend/public --layout standard --app-bg "#FFFFFF"

# Next.js App Router
python3 "$SKILL/scripts/verify_icons.py" web . --layout nextjs --app-bg "#FFFFFF"
```

- 다크 탭 가독성을 위해 투명 심볼 내부에 `#FFFFFF` 채우기를 의도적으로 넣었다면 `--allow-white-fill`을 붙인다.
- 스크립트 검사를 마치면 생성한 대표 PNG(`apple-touch-icon.png` 또는 `icon-192.png`, 어드민 아이콘)를 이미지로 직접 열어 잘림과 깨짐을 확인한다.
- 프로덕션 빌드(`next build`, `vite build` 등)와 백엔드 정적 라우트 테스트가 통과하는지 확인한다.
