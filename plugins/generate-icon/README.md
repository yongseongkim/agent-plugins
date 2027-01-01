# 서비스 로고·앱 아이콘 제작

서비스 로고 심볼과 웹·모바일 앱 아이콘을 비교 시트로 탐색하고, 앱 아이콘과 웹·UI 로고용 자산을 분리해 생성·검증하는 플러그인입니다.

```text
도메인·색상 확인 --> render_sheet.py (임시 폴더 4안 비교 시트)
  --> 육안 검수·시안 확정 --> 배경·여백 분리 (앱 단색 배경 / 웹·UI 투명 심볼)
    --> export_web_icons.py · Android VectorDrawable (자산 생성)
      --> verify_icons.py · 빌드·육안 확인 (검증)
```

화살표(`-->`)는 탐색부터 검증까지의 실행 순서입니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [generate-icon 스킬](skills/generate-icon/SKILL.md) | 도메인·색상 확인, 도형 단순화 규칙, `<mask>`·흰 덮개·접선 연속성(G1) 함정 방지, 임시 폴더 비교 시트 검토, 최종 검증과 PR 정리 지침 |
| [웹·PWA 가이드](skills/generate-icon/references/web.md) | 일반 웹·Next.js App Router 자산 6종 배치, Chrome headless와 Python `struct` ICO 생성, FastAPI 등 같은 출처(same-origin) 백엔드의 허용 목록(allowlist) 정적 서빙과 테스트 |
| [Android 가이드](skills/generate-icon/references/android.md) | `ic_launcher_foreground.xml` 원본 벡터 구성, Material You 단색 음각, 레거시 `mipmap-*` 4× 슈퍼샘플링, `ic_brand_logo.xml`, Android 12+ 스플래시, Robolectric Compose 실물 캡처 |
| [render_sheet.py](skills/generate-icon/scripts/render_sheet.py) | 후보 SVG 여러 개를 스쿼클(squircle)·원형(라이트/다크 배경)·16px 브라우저 탭·28px UI 헤더 한 장의 2× PNG 비교 시트로 렌더링 |
| [export_web_icons.py](skills/generate-icon/scripts/export_web_icons.py) | 외부 이미지 도구 없이 Chrome headless와 Python 표준 라이브러리만으로 `favicon.svg`(`icon.svg`), `apple-touch-icon.png`(180px), `icon-192.png`, `icon-512.png`, 멀티 해상도 투명 `favicon.ico`(16·32·48px) 일괄 생성 |
| [verify_icons.py](skills/generate-icon/scripts/verify_icons.py) | SVG 구조(`<mask>`·`<filter>`·배경 `<rect>`·중복 `id`·흰 덮개·가는 선), PNG 해상도·모서리 픽셀·안전 영역·중앙 정렬, `favicon.ico` RGBA 프레임, Android VectorDrawable·mipmap 해상도 자동 검사 |

## 빠른 실행 예시

포함된 스크립트는 Python 3.9 이상 표준 라이브러리만 사용하며, PNG 렌더링에는 로컬 Chrome 또는 Chromium 계열 브라우저를 사용합니다.
아래 명령은 후보 4종 비교 시트 생성, 웹·PWA 아이콘 자산 일괄 생성, 자동 검사를 순서대로 실행합니다.

```sh
# 1. 임시 폴더의 후보 SVG 4종으로 비교 시트 PNG를 만듭니다.
python3 plugins/generate-icon/skills/generate-icon/scripts/render_sheet.py \
  --title "Round 1 — 메타포 탐색" \
  --brand "MyService" \
  --out /tmp/generate-icon-scratch/round1.png \
  A:안1:/tmp/generate-icon-scratch/a.svg \
  B:안2:/tmp/generate-icon-scratch/b.svg \
  C:안3:/tmp/generate-icon-scratch/c.svg \
  D:안4:/tmp/generate-icon-scratch/d.svg

# 2. 확정한 심볼 SVG로 웹·PWA 자산을 생성합니다 (standard 또는 nextjs).
python3 plugins/generate-icon/skills/generate-icon/scripts/export_web_icons.py \
  --symbol /tmp/generate-icon-scratch/final-symbol.svg \
  --layout standard \
  --out-dir public

# 3. 생성한 SVG·PNG·ICO를 자동 검사합니다.
python3 plugins/generate-icon/skills/generate-icon/scripts/verify_icons.py \
  web public --layout standard --app-bg "#FFFFFF"
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
