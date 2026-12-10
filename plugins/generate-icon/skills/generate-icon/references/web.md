# 웹·PWA 자산 생성과 적용

## 표준 산출물 6종과 배치 경로를 맞춘다

- 웹 프로젝트의 표준 산출물은 6종이다.
  - 투명 타이트 크롭 벡터 파비콘(`favicon.svg` 또는 `icon.svg`)
  - 투명 RGBA 멀티 해상도 ICO(`favicon.ico`, 16·32·48px 포함)
  - 홈 화면 iOS 아이콘(`apple-touch-icon.png` 또는 `apple-icon.png`, 180×180, 불투명 풀블리드 배경 + 중앙 55~65% 안전 영역)
  - PWA 앱 아이콘(`icon-192.png` 192×192, `icon-512.png` 512×512, 불투명 풀블리드 배경 + 중앙 55~65% 안전 영역)
  - 웹 매니페스트(`site.webmanifest` 또는 `manifest.ts`)

| 자산 역할 | 일반 웹 / SPA / 백엔드 정적 루트 | Next.js App Router | 표면 규칙 |
| --- | --- | --- | --- |
| 벡터 파비콘 | `favicon.svg` | `src/app/icon.svg` | 투명 배경, 타이트 `viewBox` |
| 멀티 해상도 ICO | `favicon.ico` (16·32·48px) | `src/app/favicon.ico` | 투명 RGBA PNG-in-ICO |
| Apple 홈 화면 | `apple-touch-icon.png` (180px) | `src/app/apple-icon.png` | 단색 풀블리드 배경 + ~20% 여백 |
| PWA 아이콘 | `icon-192.png`, `icon-512.png` | `public/icon-192.png`, `public/icon-512.png` | 단색 풀블리드 배경 + ~20% 여백 |
| 매니페스트 | `site.webmanifest` | `src/app/manifest.ts` | 192·512px 아이콘 경로 선언 |

## 외부 이미지 도구 없이 래스터 자산과 ICO를 생성한다

- `rsvg-convert`, ImageMagick, Pillow가 없는 환경에서도 Chrome headless(`--headless=new --default-background-color=00000000`)와 Python `struct` PNG-in-ICO 패키징으로 모든 웹 자산을 재현할 수 있다.
- 최종 확정한 투명 타이트 크롭 심볼 SVG를 입력으로 주고 `$SKILL/scripts/export_web_icons.py`를 실행한다.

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

- 앱 아이콘에 별도 SVG를 쓰고 싶으면 `--app-icon /path/to/app-icon.svg`를 함께 넘긴다.
- 공개 앱과 어드민 앱이 분리된 모노레포에서는 심볼 경로를 유지한 채 어드민용 그라데이션 팔레트 SVG만 따로 두고 같은 명령을 어드민 프로젝트 경로에 실행한다.

## UI 브랜드 마크와 백엔드 정적 서빙을 빠뜨리지 않는다

- 웹 UI 헤더·사이드바의 `BrandMark` 컴포넌트는 배경·테두리·외곽 여백이 없는 인라인 `<svg>`를 사용한다.
  같은 페이지에 마크가 두 번 이상 렌더링돼도 그라데이션이 깨지지 않게 React `useId()`나 컴포넌트별 고유 접두사로 `<defs>`의 `id`를 생성한다.
- **FastAPI·Express 등 Same-Origin 백엔드가 `/assets`만 정적 마운트하는 경우 루트 아이콘 6종이 404를 반환한다.**
  - 루트 경로 allowlist(`favicon.svg`, `favicon.ico`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest`)에 대한 정적 서빙 라우트를 추가한다.
  - 응답 `Content-Type`을 `image/svg+xml`, `image/x-icon`, `image/png`, `application/manifest+json`으로 정확히 지정한다.
  - 등록된 6종은 `200`과 기대 MIME 타입을 반환하고, 미등록 경로는 `404`를 반환하는 회귀 테스트를 함께 추가한다.

## 문서와 최종 검증을 마친다

- `README.md` 상단 아이콘은 GitHub Markdown의 SVG 렌더러 차이를 피하기 위해 `icon-192.png` 같은 래스터 PNG 참조를 우선 검토한다.
- `AGENTS.md`에 웹(투명 타이트 크롭) vs 앱 아이콘(흰 풀블리드 배경 + 여백) 분리 규칙, 파일 위치, 어드민 앱 색상 구분 이유를 기록한다.
- 커밋 전에 아래 검증을 모두 통과한다.

```sh
# 일반 웹
python3 "$SKILL/scripts/verify_icons.py" web frontend/public --layout standard --app-bg "#FFFFFF"

# Next.js App Router
python3 "$SKILL/scripts/verify_icons.py" web . --layout nextjs --app-bg "#FFFFFF"
```

- 스크립트 검사 뒤 생성된 대표 PNG(`apple-touch-icon.png` 또는 `icon-192.png`, 어드민 아이콘)를 이미지로 직접 열어 잘림과 깨짐을 확인한다.
- 프로덕션 빌드(`next build`, `vite build` 등)와 백엔드 정적 라우트 테스트 통과를 확인한다.
