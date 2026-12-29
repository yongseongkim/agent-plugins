# PDF 분석

PDF 리포트, 논문, 공시 문서, 슬라이드 덱의 페이지별 텍스트·목차를 추출하고 2단계 시각 판독(페이지 격자·고해상도 영역 크롭)과 대조해 `[p.N]` 인용을 검증하는 플러그인입니다.

```text
+--------------------------------------------------------------------+
| pdf-analysis workflow                                              |
|                                                                    |
|  PDF file --> pdf_evidence.py   --> evidence_pages.json            |
|           --> contact_sheet.py  --> visual/sheets/sheets.json      |
|           --> inspect_pages.py  --> high-DPI page & crop PNGs      |
|           --> verify_markdown.py + analysis.json (caller reuse)    |
+--------------------------------------------------------------------+
```

화살표(`-->`)는 PDF 입력에서 페이지 근거 추출, 2단계 시각 판독, 인용 검증과 `analysis.json` 생성까지의 실행 순서입니다.

## 분석 방식

`pdf_evidence.py`로 페이지별 텍스트, 목차(`outline`), 링크, 스캔 페이지 목록을 `evidence_pages.json`에 모읍니다.
표·차트·다단 레이아웃·스캔 페이지는 텍스트 추출 결과만 보지 않고 `contact_sheet.py`로 전체 페이지를 격자 이미지로 훑은 뒤, 수치를 확인할 구간만 `inspect_pages.py`의 `--dpi`와 `--crop x,y,width,height`로 확대해 직접 판독합니다.
회전 페이지(`90°`/`270°`)와 `.cropBox` 여백을 반영해 렌더링하며, 암호로 잠긴 PDF는 빈 페이지로 오분류하지 않고 오류로 중단합니다.
최종 Markdown 요약은 `verify_markdown.py`로 `[p.N]`·`[p.N-M]` 인용이 전체 페이지 범위(`1..pageCount`) 안에 있는지, 번호 목록이 끊기지 않았는지 검사합니다.
도메인 분류, DB 적재, 노트 저장 같은 후속 처리는 호출자에 맡깁니다.

## 포함된 구성

| 항목 | 역할 |
| --- | --- |
| [pdf-analysis 스킬](skills/pdf-analysis/SKILL.md) | 페이지 근거 추출, 2단계 시각 판독, 수치·단위·각주 보존, `[p.N]` 검증과 `analysis.json` 생성 지침 |
| [수집 가이드](skills/pdf-analysis/references/collection.md) | macOS 내장 `PDFKit` 및 Linux 백엔드 우선순위, 작업 디렉터리 구조, 스캔본·암호 잠금 PDF 처리 기준 |
| [출력 프로파일](skills/pdf-analysis/references/profiles.md) | 리서치 리포트, 논문, 공시·재무 보고서, 슬라이드 덱별 요약 구성 |
| [analysis.json 예시](skills/pdf-analysis/references/analysis.json) | 호출자 재사용을 위한 camelCase 구조화 분석 결과 예시 |
| [pdfkit_tool.swift](skills/pdf-analysis/scripts/pdfkit_tool.swift) | macOS 내장 `PDFKit`·`CoreGraphics`로 추가 설치 없이 텍스트·목차 추출, 격자 시트, 회전·`.cropBox` 반영 고해상도 크롭을 실행 |
| [pdf_evidence.py](skills/pdf-analysis/scripts/pdf_evidence.py) | PDF 페이지 텍스트·목차·링크·스캔 페이지 감지 결과를 `evidence_pages.json`으로 정규화 |
| [contact_sheet.py](skills/pdf-analysis/scripts/contact_sheet.py) | 지정 페이지 범위를 `p.N` 헤더가 붙은 격자 PNG와 `sheets.json`으로 렌더링 |
| [inspect_pages.py](skills/pdf-analysis/scripts/inspect_pages.py) | 특정 페이지 또는 정규화 `--crop x,y,width,height` 영역을 고해상도 PNG와 `pages.json`으로 추출 |
| [verify_markdown.py](skills/pdf-analysis/scripts/verify_markdown.py) | `[p.N]`·`[p.N-M]` 페이지 인용 범위와 번호 목록 연속성을 자동 감사 |

## 빠른 실행 예시

macOS에서는 추가 패키지 설치 없이 Python 3.9 이상과 내장 `swift`(`PDFKit`)만으로 바로 실행할 수 있습니다.
아래 명령은 `report.pdf`에서 페이지 근거 추출, 격자 시트 생성, 차트 영역 확대, 요약 인용 검증까지 순서대로 실행합니다.

```sh
# 1. 페이지별 텍스트·목차·스캔 페이지 목록을 추출합니다.
python3 plugins/pdf-analysis/skills/pdf-analysis/scripts/pdf_evidence.py \
  report.pdf --out-dir /tmp/pdf-run --pdf-id q4-report

# 2. 페이지 격자 시트로 차트·표 위치를 훑습니다.
python3 plugins/pdf-analysis/skills/pdf-analysis/scripts/contact_sheet.py \
  report.pdf --pages 1-12 --cols 2 --rows 3 --out /tmp/pdf-run/visual/sheets

# 3. 차트 영역만 고해상도로 잘라 직접 판독합니다.
python3 plugins/pdf-analysis/skills/pdf-analysis/scripts/inspect_pages.py \
  report.pdf --pages 9 --crop 0.08,0.22,0.84,0.45 --dpi 260 \
  --question "Figure 3의 Q4 영업이익률 수치는 얼마인가?" \
  --out /tmp/pdf-run/visual/inspection-fig3

# 4. 최종 요약의 [p.N] 인용과 번호 목록을 검증합니다.
python3 plugins/pdf-analysis/skills/pdf-analysis/scripts/verify_markdown.py \
  /tmp/pdf-run/summary.md --evidence /tmp/pdf-run/evidence_pages.json
```

[플러그인 설치](../README.md#플러그인으로-설치할-때)
