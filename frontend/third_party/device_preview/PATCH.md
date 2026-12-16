# Vendored `device_preview` 3.0.0 (patched)

| | |
|---|---|
| Upstream | https://github.com/aloisdeniel/flutter_device_preview, tag/release 3.0.0 (pub.dev `device_preview` 3.0.0, MIT, see `LICENSE`) |
| Why vendored | 3.0.0 does not compile on Flutter 3.50: `PlatformDispatcher` gained `resetInternalState()`, which `PreviewPlatformDispatcher` does not implement (upstream issue #306, fix proposed in PR #301, both unmerged on 2026-12-16). |
| Change | One method added to `lib/src/binding/preview_platform_dispatcher.dart`, identical to the one-line change in upstream PR #301: `@override void resetInternalState() => host.resetInternalState();`. Nothing else differs from the 3.0.0 `lib/` directory; `pubspec.yaml` was reduced to the dependencies the package declares. `extension/` (the DevTools panel), tests, docs and examples were not copied. |
| Used only in debug | The app calls it behind `kDebugMode`; release builds drop it (see `scripts/check_release_build.py`). |
| Remove when | A release of `device_preview` that builds on the Flutter version we use is on pub.dev. Replace the `path:` dependency in `pubspec.yaml` with that version and delete this directory. |
