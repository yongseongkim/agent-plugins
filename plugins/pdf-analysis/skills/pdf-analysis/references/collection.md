# PDF 자료 수집과 도구 안내

PDF 분석 스크립트의 실행 환경, 백엔드 선택 순서, 작업 디렉터리 구조와 예외 처리 기준을 정리한다.
`$RUN`은 단일 PDF 작업 디렉터리, `$SKILL`은 이 스킬 디렉터리, `$PDF`는 원본 PDF 경로다.
임시 분석이라면 `RUN=$(mktemp -d "${TMPDIR:-/tmp}/pdf-analysis.XXXXXXXX")`로 작업 디렉터리를 만들고, 재사용이 필요하면 호출자가 지정한 경로에 저장한다.

## 실행 환경과 백엔드 우선순위

### macOS (추가 설치 없음)

macOS에서는 기본 제공되는 `swift`와 Apple `PDFKit`·`CoreGraphics`로 [pdfkit_tool.swift](../scripts/pdfkit_tool.swift)가 텍스트·목차·링크 추출, 페이지 격자 렌더링, 고해상도 영역 크롭을 모두 실행한다.
렌더링과 페이지 크기 계산은 `.cropBox`와 `page.rotation`(`90°`/`180°`/`270°`)을 반영하므로 PyMuPDF(`fitz`)와 동일한 좌표계로 동작한다.
별도의 `poppler`나 Python PDF 패키지를 설치하지 않아도 바로 쓸 수 있다.

### Linux 및 Python 백엔드

`pdf_evidence.py`는 아래 순서로 사용 가능한 백엔드를 자동 탐색한다.

1. `fitz` (PyMuPDF): 텍스트·목차·링크 추출과 `inspect_pages.py` 고해상도 크롭을 모두 지원한다.
2. `pdfkit` (macOS 전용 `pdfkit_tool.swift`): 텍스트·목차·링크 추출, 격자 시트, 고해상도 크롭을 모두 지원한다.
3. `pypdf` / `PyPDF2`: 페이지별 텍스트와 메타데이터를 추출한다.
4. `pdftotext` (`poppler`): `-layout` 옵션으로 페이지별 텍스트를 추출한다.

Linux에서는 `contact_sheet.py`가 macOS `PDFKit`을 요구하므로, 페이지 이미지가 필요하면 PyMuPDF(`uv run --with pymupdf python ...`)로 `inspect_pages.py`를 실행하거나 `pdftoppm -png -r 220`으로 페이지를 렌더링해 이미지를 직접 연다.

## 작업 디렉터리 구조

```text
$RUN/
  evidence_pages.json        # 페이지별 텍스트·목차·링크·스캔 페이지 목록·inputFingerprint
  visual/
    sheets/
      sheets.json            # 페이지 격자 시트 매니페스트
      sheet-001.png
    inspection-<topic>/
      pages.json             # 질문·DPI·크롭 좌표·추출 이미지 매니페스트
      page-0009-crop.png
  summary.md                 # verify_markdown.py 검증을 통과한 요약 문서
  analysis.json              # 호출자 재사용용 구조화 분석 결과
```

## 스캔본 및 암호 잠금 PDF 처리

- `coverage.scannedPages`는 공백을 제외한 글자 수가 `--scanned-threshold`(기본 40자) 미만인 페이지 목록이다.
  해당 페이지는 `contact_sheet.py`로 구성을 먼저 확인한 뒤 `inspect_pages.py`로 220~300 DPI 렌더링해 직접 판독한다.
- 사용자 암호로 잠겨 있거나 DRM(Digital Rights Management)으로 열람이 차단된 PDF는 `pdf_evidence.py`, `contact_sheet.py`, `inspect_pages.py`가 모두 암호 잠금 오류로 즉시 중단한다(`doc.isLocked`·`doc.needs_pass`·`reader.is_encrypted` 검사).
  암호나 DRM은 우회하지 않고 접근 불가 사실을 `coverage.gaps`에 기록한 뒤 사용자에게 알린다.
