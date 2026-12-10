# 서비스 브랜드 아이콘 제작

서비스의 정체성을 담는 미니멀 벡터 로고 심볼과 웹·모바일 앱 아이콘을 탐색하고, 표면별로 분리된 자산 생성과 자동 검증까지 일괄 진행하는 플러그인입니다.

```text
domain & tokens --> scratch 4-way contact sheets (render_sheet.py)
  --> visual check & converge --> surface split (app full-bleed vs UI tight transparent)
    --> export assets (export_web_icons.py / Android VectorDrawable)
      --> automated & visual verify (verify_icons.py + build)
```

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [generate-icon 스킬](skills/generate-icon/SKILL.md) | 도메인·팔레트 확인, 미니멀 기하학 규칙, `<mask>`·흰 덮개·$G^1$ 곡선 함정 방지, 스크래치 다중 비교 시트 탐색, 최종 검증과 PR 정리 지침 |
| [웹·PWA 가이드](skills/generate-icon/references/web.md) | 일반 웹·Next.js App Router 자산 6종 배치, Chrome headless + Python ICO 생성, FastAPI 등 Same-Origin 백엔드 allowlist 정적 서빙과 테스트 |
| [Android 가이드](skills/generate-icon/references/android.md) | `ic_launcher_foreground.xml` 단일 진실 원천, Material You 단색 음각, 레거시 `mipmap-*` 4× 슈퍼샘플링, `ic_brand_logo.xml`, Android 12+ 스플래시, Robolectric Compose 실물 캡처 |
| [render_sheet.py](skills/generate-icon/scripts/render_sheet.py) | 2~4개 후보 SVG를 스퀘클·원형(라이트/다크 배경)·16px 브라우저 탭·28px UI 헤더 한 장의 2× PNG 비교 시트로 렌더링 |
| [export_web_icons.py](skills/generate-icon/scripts/export_web_icons.py) | 외부 이미지 도구 없이 Chrome headless와 Python 표준 라이브러리만으로 `apple-touch-icon.png`(180px), `icon-192.png`, `icon-512.png`, 멀티 해상도 투명 `favicon.ico`(16·32·48px) 일괄 생성 |
| [verify_icons.py](skills/generate-icon/scripts/verify_icons.py) | SVG 금지 요소(`<mask>`·`<filter>`·흰 덮개), PNG 해상도·모서리 픽셀·안전 영역·중앙 정렬, `favicon.ico` RGBA 프레임, Android VectorDrawable·mipmap 해상도 자동 검사 |

## 빠른 실행 예시

번들 스크립트는 Python 3.9 이상 표준 라이브러리만 사용하며, PNG 렌더링에는 로컬 Chrome 또는 Chromium을 사용합니다.

```sh
# 1. 스크래치에서 후보 4종 비교 시트 PNG 생성
python3 plugins/generate-icon/skills/generate-icon/scripts/render_sheet.py \
  --title "Round 1 — 메타포 탐색" \
  --brand "MyService" \
  --out /tmp/generate-icon-scratch/round1.png \
  A:안1:/tmp/generate-icon-scratch/a.svg \
  B:안2:/tmp/generate-icon-scratch/b.svg \
  C:안3:/tmp/generate-icon-scratch/c.svg \
  D:안4:/tmp/generate-icon-scratch/d.svg

# 2. 최종 확정 심볼로 웹·PWA 자산 일괄 생성 (standard 또는 nextjs)
python3 plugins/generate-icon/skills/generate-icon/scripts/export_web_icons.py \
  --symbol /tmp/generate-icon-scratch/final-symbol.svg \
  --layout standard \
  --out-dir public

# 3. SVG·PNG·ICO 자동 검사
python3 plugins/generate-icon/skills/generate-icon/scripts/verify_icons.py \
  web public --layout standard --app-bg "#FFFFFF"
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
