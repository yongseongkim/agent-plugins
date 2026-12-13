# Android 앱 아이콘·브랜드 로고·스플래시 가이드

Android Adaptive Icon, Material You 단색 테마 아이콘, 레거시 mipmap PNG, 앱 내부 로고, 네이티브 스플래시를 생성하고 검증하는 기준이다.

## VectorDrawable 원본과 음각 규칙을 지킨다

- `res/drawable/ic_launcher_foreground.xml`을 `VectorDrawable`(`108dp × 108dp`, `<aapt:attr>` 그라데이션, minSdk 24+) 원본으로 두고, `res/mipmap-anydpi-v26/ic_launcher.xml`과 `ic_launcher_round.xml`이 이 파일을 참조하게 한다.
- Adaptive Icon(`108dp × 108dp`)의 중앙 안전 영역(`21..87`, `66dp × 66dp`) 안에 핵심 요소를 맞춰 스퀘클(squircle)·원형·둥근 사각형 런처 마스크에서 잘리지 않게 한다.
- **음각 요소는 흰색 덧칠을 금지하고 `android:fillType="evenOdd"` 또는 도형 차집합(boolean difference)으로 투명하게 뚫는다.**
  Android 13+ Material You 단색 테마 아이콘(`res/drawable/ic_launcher_monochrome.xml`)은 전경 벡터 전체를 단색으로 칠하므로, 흰색으로 덧칠한 경로가 있으면 단색 테마에서는 덧칠한 경로까지 본체와 같은 색으로 칠해져 음각이 사라지고 다크 스플래시에서는 흰 도형이 그대로 드러난다.

## mipmap·앱 로고·네이티브 스플래시를 연결한다

- 레거시 `mipmap-mdpi`~`xxxhdpi` PNG(`ic_launcher.png`, `ic_launcher_round.png`, `ic_launcher_foreground.png`)는 손으로 따로 그리지 않고, 같은 벡터 도형(`<path>`)을 4배 슈퍼샘플링하는 스크립트로 일괄 생성한다.

| 밀도 폴더 | `ic_launcher.png` / `ic_launcher_round.png` | `ic_launcher_foreground.png` |
| --- | --- | --- |
| `mipmap-mdpi` | `48×48` | `108×108` |
| `mipmap-hdpi` | `72×72` | `162×162` |
| `mipmap-xhdpi` | `96×96` | `216×216` |
| `mipmap-xxhdpi` | `144×144` | `324×324` |
| `mipmap-xxxhdpi` | `192×192` | `432×432` |

- 앱 내부 상단 앱바·로딩·빈 화면에서 재사용할 UI 로고는 `res/drawable/ic_brand_logo.xml`로 분리한다.
  `<group android:translateX="..." android:translateY="...">`와 심볼 경계에 맞춘 `viewportWidth`·`viewportHeight`로 Adaptive Icon 외곽 여백을 제거한다.
- Android 12+ 네이티브 스플래시는 `res/values-v31/themes.xml`(라이트 `#FFFFFF`)과 `res/values-night-v31/themes.xml`(다크 `#0F1115`)에 `windowSplashScreenBackground`와 `windowSplashScreenAnimatedIcon`을 연결한다.
- 필요하면 루트와 모듈 `README.md` 상단에 `<img src="...mipmap-xxxhdpi/ic_launcher.png" width="72" />`로 아이콘을 반영한다.

## 빌드와 헤드리스 Compose 실물 캡처로 검증한다

- 먼저 스크립트로 VectorDrawable 뷰포트(`108×108`), `adaptive-icon`의 전경 참조, 단색 아이콘의 흰색 덧칠 여부, mipmap PNG 해상도를 점검한다.

```sh
python3 "$SKILL/scripts/verify_icons.py" android app/src/main/res
```

- `./gradlew assembleDebug`를 실행해 AAPT2 벡터 파싱 오류와 리소스 병합 오류가 0건인지 확인한다.
- Android Studio가 없는 환경에서는 Robolectric(`@GraphicsMode(NATIVE)`)과 `androidx.compose.ui:ui-test-junit4`로 JVM 단위 테스트(`:app:testDebugUnitTest`)에서 실제 Compose 화면을 PNG로 렌더링해 확인한다.
  - 최신 JDK(JDK 25/26 등)에서 ASM `Unsupported class file major version` 오류가 나면 테스트 의존성에 Robolectric `4.16.1+`와 `org.ow2.asm:asm*:9.9.1+`를 명시한다.
  - 최신 Compose BOM에서 `createAndroidComposeRule` 경고가 나면 `androidx.compose.ui.test.junit4.v2.createAndroidComposeRule`을 사용한다.
- 캡처한 화면과 아이콘 PNG를 이미지로 직접 열어 앱바 여백, 스플래시 배경 대비, 아이콘 정렬과 잘림 여부를 확인한 뒤 PR을 정리한다.
- PR 본문에 스크린샷을 올릴 때는 `width="240"` 기준 2~3열 Markdown 표로 나란히 배치한다.
