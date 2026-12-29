---
name: pdf-analysis
description: >-
  PDF 리포트·논문·공시 문서·슬라이드 덱의 페이지별 텍스트·목차와 2단계 시각 판독(페이지 격자·고해상도 영역 크롭)을 대조해 분석한다.
  표·차트·각주 수치 검증, 스캔 페이지 확인, 페이지 인용([p.N]) 기반 요약, 다른 작업이 재사용할 analysis.json 생성에 사용한다.
---

# PDF 분석

사용자의 질문으로 분석 범위를 정한다.
전체 요약이면 문서 첫 페이지부터 마지막 페이지까지 다루고, 특정 수치·표·주장에 관한 질문이면 해당 페이지와 전후 맥락(각주·범례·부록)을 함께 본다.
호출자가 지정한 출력 형식과 보관 정책을 따르며, 도메인 해석·DB 적재·노트 저장 같은 후속 처리는 호출자에 맡긴다.

## 1. 페이지 근거 수집 (`evidence_pages.json`)

같은 PDF 파일(`pdfId`와 `inputFingerprint`)이면 기존 `evidence_pages.json`을 재사용한다.
`$SKILL`을 이 스킬의 절대 경로, `$RUN`을 작업 디렉터리, `$PDF`를 원본 PDF 경로로 둔다.
도구 준비와 작업 디렉터리 구성은 [수집 가이드](references/collection.md)를 참고한다.

```sh
python3 "$SKILL/scripts/pdf_evidence.py" "$PDF" --out-dir "$RUN" --pdf-id "$PDF_ID"
```

- `coverage.scannedPages`와 각 페이지의 `status`를 확인한다.
  임베디드 텍스트가 부족해 `empty-or-scanned`로 표시된 페이지는 텍스트가 없다고 건너뛰지 않고 반드시 시각 판독 대상으로 표시한다.
- `outline[]`(목차)과 `metadata`(제목, 저자, 작성일)로 문서 구조를 먼저 파악한다.
- 텍스트 추출은 다단 레이아웃, 병합 셀 표, 차트 축 라벨, 각주 위첨자를 뒤섞을 수 있으므로 원시 텍스트를 최종 진실로 단정하지 않는다.

## 2. 2단계 시각 판독

차트·표·다단 레이아웃·수식·스캔 페이지는 텍스트 추출만으로 수치를 읽지 않고 두 단계로 직접 이미지를 열어 확인한다.

### 1단계: 페이지 격자 시트로 전체 레이아웃 훑기

문서가 길거나 차트·표 위치가 목차에 드러나지 않으면 `contact_sheet.py`로 페이지 격자 이미지(`sheets.json` + `sheet-001.png`...)를 만들어 표·차트·스캔 페이지의 위치를 먼저 좁힌다.

```sh
python3 "$SKILL/scripts/contact_sheet.py" "$PDF" \
  --pages 1-12 --cols 2 --rows 3 --out "$RUN/visual/sheets"
```

### 2단계: 고해상도 페이지·영역 크롭으로 수치 검증

아래 항목은 반드시 `inspect_pages.py`로 고해상도 PNG(`--dpi 220` 이상)를 추출하고, 밀집 표·차트 축·각주·작은 범례는 정규화 `--crop x,y,width,height`(좌상단 기준 `0..1`)로 확대해 직접 눈으로 읽는다.

1. 막대·선·산점도 차트의 축 단위, 로그 스케일 여부, 범례, 데이터 라벨.
2. 병합 셀·다단 헤더·괄호 음수 표기(`(12.3)`)가 있는 재무·벤치마크 표.
3. 페이지 하단 각주(단위: 백만 달러·조 원, 기간 기준, 예외 조건).
4. 스캔본 페이지(`coverage.scannedPages`)와 수식·아키텍처 도식.

```sh
python3 "$SKILL/scripts/inspect_pages.py" "$PDF" \
  --pages 4,9 \
  --crop 0.08,0.22,0.84,0.45 \
  --dpi 260 \
  --question "Figure 3의 Q4 EMEA와 APAC 영업이익률 수치는 얼마인가?" \
  --out "$RUN/visual/inspection-fig3"
```

- 이미지를 직접 열어 확인한 사실만 `page-image` 근거로 기록한다.
- 부호(`+`/`-`/괄호 음수), 소수점, 단위(`%`, `bps`, `$M`, `KRW bn`), 기준 시점(YoY/QoQ/FY)을 원문 그대로 보존한다.
- 해상도 부족, 축 눈금 생략, 잘림으로 읽을 수 없는 수치는 추정하지 않고 `unresolved[]`와 `gaps[]`에 명시한다.

## 3. 페이지별 사실 기록과 종합

종합하기 전에 `p.1`부터 마지막 페이지(또는 질문 범위)까지의 사실 로그를 먼저 정리한다.

- 표지·목차·면책 조항처럼 핵심 밀도가 낮은 구간은 `[p.1] Cover and disclaimer`처럼 한 줄로 접는다.
- 핵심 주장은 본문 텍스트(`text`)와 직접 확인한 차트·표 이미지(`page-image`) 근거를 구분해 적는다.
- 본문 서술과 표·차트·각주 수치가 어긋나면 어느 한쪽을 임의로 고치지 않고 양쪽 수치와 페이지(`[p.N]`)를 모두 적는다.
- 전체 요약에 호출자 지정 템플릿이 없으면 [출력 프로파일](references/profiles.md)에서 문서 성격(`research-report`, `academic-paper`, `filing-financial`, `slide-deck`)에 맞는 구성을 따른다.

## 4. 검증과 재사용 산출물

최종 Markdown 요약을 돌려주기 전에 `verify_markdown.py`로 `[p.N]`/`[p.N-M]` 페이지 번호가 `1..pageCount` 안에 있는지, 역전된 범위나 끊긴 번호 목록이 없는지 검사한다.

```sh
python3 "$SKILL/scripts/verify_markdown.py" "$SUMMARY_MD" --evidence "$RUN/evidence_pages.json"
```

다른 작업이나 호출자가 결과를 재사용할 때는 [예시 계약](references/analysis.json)의 필드명(`pdfId`, `purpose`, `documentFingerprint`, `coverage`, `sections[]`, `visualChecks[]`, `findings[]`)에 맞춰 `analysis.json`을 저장한다.
후속 검토, 도메인 분류, DB 적재와 저장은 호출자에 맡긴다.
