# ARTY frontend

Flutter/Dart app for iOS and Android. SPEC-001 added the **app shell** and the **development UI Preview**; SPEC-002 added **Video Input** (two local clips, rights and processing consent, technical and quality checks, a versioned local manifest). Other product features arrive with later SPECs. Architecture: [../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md). Design tokens: [../docs/DESIGN.md](../docs/DESIGN.md). Preview and review rules: [../docs/UI-REVIEW.md](../docs/UI-REVIEW.md). Progress: [../docs/STATUS.md](../docs/STATUS.md).

Verified with Flutter stable 3.50.3 / Dart 3.14.3 on Windows 11 and on `ubuntu-latest` in CI. Stack: Riverpod, go_router, `intl` (English and Vietnamese ARB files). Dio and Drift are not added yet because nothing uses them. No Firebase, no secrets, no WebView.

## Layout

| Path | Content |
|---|---|
| `lib/main.dart`, `lib/app.dart` | Entry point and `MaterialApp.router` (light/dark themes, localization, preview toolbar wrapper) |
| `lib/core/` | Theme tokens, router, `kPreviewEnabled` switch |
| `lib/shared/widgets/` | `StateView`: shared loading, empty, error and success states |
| `lib/features/shell/` | The app shell home screen |
| `lib/features/video_input/` | SPEC-002 Video Input: `domain/` (pure Dart: limits, validation, session, manifest), `application/` (Riverpod controller, ports, providers), `data/` (image_picker, video_player and cleanup adapters), `presentation/` (screen, cards, sheets) |
| `lib/platform/`, `pigeons/` | Android native media probe: Pigeon definition and generated Dart; the Kotlin side is in `android/app/src/main/kotlin/app/arty/arty/` (`MediaProbeHandler.kt`) |
| `integration_test/`, `test_driver/` | Tests that run on a real Android device or emulator (`android_probe_test.dart`, `video_input_flow_test.dart`) and the driver that saves their screenshots |
| `lib/features/preview/` | **Debug only**: toolbar, screen gallery, synthetic states, Hot Reload probe, LAN QR card |
| `lib/l10n/` | `app_en.arb`, `app_vi.arb`; generated code in `lib/l10n/generated/` (run `flutter gen-l10n` after editing the ARB files) |
| `lib/features/motion/` | SPEC-003 standalone motion engine ([ADR-029](../docs/DECISIONS.md#adr-029)): `domain/` (pure Dart: PoseSequence, geometry, metrics, phases, reliability), `application/` (sequential clips, cancellation, isolate runner). Only the screens of the trial use it ([ADR-033](../docs/DECISIONS.md#adr-033), off by default). Tests in `test/motion/` share `tests/contract/motion_cases.v1.json.gz` with Python; timings: `tool/motion_benchmark.dart`, `integration_test/motion_engine_benchmark_test.dart` |
| `android/pose_engine/` | SPEC-003 native pose session: decoder, colour conversion, MediaPipe. In the app only for the trial ([ADR-033](../docs/DECISIONS.md#adr-033)), debug and profile builds, Android 9 or later: `flutter build apk --debug --android-project-arg=arty.poseTrial=true --dart-define=ARTY_POSE_TRIAL=true`. It compiles libyuv ([ADR-028](../docs/DECISIONS.md#adr-028)): run `uv run --no-project python scripts/prepare_libyuv.py` once first. Check the APK before handing it over: `uv run --no-project python scripts/check_android_apk.py <apk> --engine present` |
| `android/pose_spike/` | Instrumentation tests and benchmarks of that engine (ADR-010). Gradle includes it only with `-Party.poseSpike=true`; app builds never contain it. The test APK drops MediaPipe's metrics upload backend unless `-Party.spikeBackend=true`. Benchmarks: `scripts/spike_bench.py`. How to run: [Prompt 12](../tests/evidence/SPEC-003/prompt12-report.md), [Prompt 13](../tests/evidence/SPEC-003/prompt13-report.md) |
| `third_party/device_preview/` | Vendored `device_preview` 3.0.0 with a one-line fix for Flutter 3.50; see its `PATCH.md` for the reason and when to remove it |
| `tool/lan_qr.dart` | Prints a QR code in the terminal (used by `scripts/preview.ps1`) |

## Commands

Run from this folder (`frontend/`) with `flutter` on `PATH`.

| Goal | Command |
|---|---|
| Install dependencies | `flutter pub get` |
| Analyze | `flutter analyze` |
| Test | `flutter test` |
| Format check (generated l10n excluded) | `dart format --output=none --set-exit-if-changed lib/main.dart lib/app.dart lib/core lib/features lib/shared lib/platform test tool integration_test test_driver` |
| Build web, debug (with the preview) | `flutter build web --debug --output build/web-debug` |
| Build web, release | `flutter build web --release --output build/web-release` |
| Check that the release has no preview code | `python ../scripts/check_release_build.py --release build/web-release --debug build/web-debug` |
| Android debug APK | `flutter build apk --debug` |
| Regenerate the native bridge after editing `pigeons/media_probe.dart` | `dart run pigeon --input pigeons/media_probe.dart` |

## UI Preview in Brave

From the repository root, `scripts\preview.ps1` starts the preview on `http://localhost:8080` and opens Brave. The equivalent direct command is:

```powershell
flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8080
```

(`scripts\preview.ps1` binds `localhost` only, unless you pass `-Lan`.) Open the printed URL in Brave. The toolbar button at the top right opens the controls: device presets (iPhone SE, iPhone 16, Pixel 10, Galaxy S25, iPad Air 11", Galaxy Tab S11), portrait/landscape, Light/Dark, English/Vietnamese and text size 80–200%. A wide browser window starts as an iPhone 16; choose "This screen" to use the real window size. The gallery (button on the home screen, or the toolbar) lists the screens and the loading, empty, error and success states, which use synthetic data and a fake repository.

Device Preview simulates screen size, safe areas, orientation, brightness, language and text scale. It does not simulate the camera, performance, video decoders or native behavior, so a web preview on a phone does not replace testing the native app on a device.

### Hot Reload, Hot Restart and refresh

In the terminal that runs `flutter run`:

- `r` is **Hot Reload**: your source change is applied and the app **keeps its state**.
- `R` is **Hot Restart**: the app restarts and **loses its state**.
- Refreshing the browser also loses the state.
- `q` quits.

To see the difference yourself, open the gallery → "State probe", press the button a few times, change the text `'build A'` in `lib/features/preview/state_probe_screen.dart`, then press `r` (the counters stay) and `R` (they go back to 0). Run on Brave this way, the counters stayed at 3 after Hot Reload and returned to 0 after Hot Restart and after a refresh; the record is in [../tests/evidence/SPEC-001/README.md](../tests/evidence/SPEC-001/README.md). `web-server` has limited debugging support.

### On an iPhone (same Wi-Fi)

Run `scripts\preview.ps1 -Lan` from the repository root. It prints `http://<LAN-IP>:8080` and a QR code, and the gallery shows the same address and QR. Scan the QR with the iPhone camera or type the address into Safari. The script never opens a router port or changes the firewall; if Windows asks whether Flutter/Dart may use the network, allow **Private** networks only. Do not commit the address or a QR that contains it, and do not share screenshots of the LAN card. `scripts\preview.ps1 -Lan -DryRun` prints the plan without starting anything.

What to expect on a phone (measured by the owner on Safari, iOS 26.6.1): the **first** load of the debug preview is slow, over 45 seconds, because the debug build loads about 1,460 separate scripts and a 17 MB SDK file over Wi-Fi. Leave the page alone until it appears; later loads reuse the cache and took about 4 seconds. A release build (`flutter run -d web-server --release`, for example on port 8081) opens quickly but has no toolbar, gallery or device frames by design. Earlier debug builds printed one Flutter assertion about focus (`hasSize`, from `didChangeViewFocus`) at start-up; the app kept working. The cause was the focusable toolbar button being built before its first layout when the web engine reports view focus. The button is now mounted one frame later and the console is clean in Chromium; see [the investigation](../tests/evidence/SPEC-001/ui/hasize-investigation.md).

## Release builds

The preview exists only in debug builds. Everything in `lib/features/preview/` is behind `kPreviewEnabled` (`= kDebugMode`, see `lib/core/preview/preview_config.dart`), so `flutter build web --release` removes Device Preview, the toolbar, the gallery, the `/__preview/...` routes and the demo data. `scripts/check_release_build.py` proves it by scanning the release bundle for debug-only text (and that the same text is present in a debug build), and CI runs it on every push. Never add a preview-only widget, route or demo data outside `lib/features/preview/` or without that guard.

## Known limits

Only the web build is verified; APK and iOS builds are not part of CI yet (iOS needs macOS and signing). The Inter font is not bundled yet, so the default font is used. The toolbar button (debug only) covers a small part of the top-right corner of the screen.

## Navigation

Five tab roots share one bottom bar (`lib/features/shell/app_shell.dart`, go_router `StatefulShellRoute.indexedStack`): `/`, `/analyze`, `/training`, `/progress`, `/profile`. Feature screens are root routes above the shell, so they hide the bar and have Back. Training, Progress and Profile show empty or guest states in release and synthetic samples in debug only. See [ADR-026](../docs/DECISIONS.md#adr-026).

`dart run tool/verify_runtime_validation.dart` checks that the configuration limits are still enforced with assertions off (as in a release build); CI runs it after the tests.

## Video Input (SPEC-002)

Route `/analysis/new` (Home → **Analyze** → **Compare with Idol**). Everything runs on the device: no backend, no network, no upload.

- **Limits** (`lib/features/video_input/domain/video_input_limits.dart`, approved by the Owner): per clip, at most 60 000 ms and 100 000 000 bytes (both inclusive; over the limit is rejected), recommended 10–30 s (advice only), exactly two clips, skill `shooting_basic`.
- **Sources**: existing videos chosen with the system picker (`image_picker`). No camera, microphone, URL or cloud import.
- **Android** reads clips with a native Kotlin probe (MediaExtractor, MediaMetadataRetriever, MediaCodecList). **Web and iOS** fall back to `video_player`, which only knows duration, picture size and file size (codec, container, frame rate, rotation, brightness and thumbnail stay unknown). There is no iOS native probe yet.
- **Manifest** v1: `tests/contract/video_manifest.v1.example.json`. It never contains a path, a file name, a thumbnail or media.
- **Android emulator tests** need the synthetic fixtures. Generate them (see the header of `tests/fixtures/video/generate_fixtures.py`), then run the helper in a second terminal before the test and run the test with `flutter drive`:

```powershell
# repository root, second terminal
scripts\s002_android_fixtures.ps1 -Device emulator-5554 -WaitForApp 900
# frontend/
flutter drive --driver=test_driver/integration_test.dart --target=integration_test/video_input_flow_test.dart -d emulator-5554
flutter test integration_test/android_probe_test.dart -d emulator-5554
flutter test integration_test/android_cancel_test.dart -d emulator-5554
```

`flutter drive` writes its screenshots to the ignored `build/integration_screenshots`; set `ARTY_SCREENSHOT_DIR` to keep them as evidence.

- **Release APK on the emulator** (system photo picker, Android Back, no `INTERNET` permission), after `flutter build apk --release --target-platform android-x64`, from the repository root: `uv run --no-project python tests/e2e/s002_android_release.py`. Emulators only; it removes only the files it created (see the script header). Exit code 0 is a pass, 1 fail, 2 blocked, 3 limited.
- **Browser suite** (Back, Forward, reload, direct URL, tabs, sizes), after `flutter build web` of `build/web-debug` and `build/web-release`, from the repository root: `uv run --no-project python tests/e2e/prompt09_run.py [--parts history]`. It serves both builds on `127.0.0.1`, runs them with `playwright-cli`, and exits 1 when any case fails, is missing or the page logs an error.
- **The two runners above**, without a browser or an emulator (also run in CI): `node --test tests/harness/*.test.mjs` and `python -m unittest discover -s tests/harness`.

`android/gradle.properties` sets `kotlin.incremental=false`: when the project and the pub cache are on different drives on Windows, Kotlin's incremental compiler fails for the image_picker and video_player plugins. The cost is slower Kotlin builds.
