import 'package:flutter/foundation.dart';

/// The only switch for every development-only tool (Device Preview, the preview toolbar, the
/// screen gallery, mock routes and synthetic demo data). It is a compile-time constant, so a
/// release build removes all code that sits behind it (proved by scripts/check_release_build.py).
const bool kPreviewEnabled = kDebugMode;

/// LAN address of the running preview, passed by scripts/preview.ps1 with --dart-define.
/// Empty when the app was not started through that helper. Never committed.
const String kPreviewLanUrl = String.fromEnvironment('ARTY_PREVIEW_LAN_URL');
