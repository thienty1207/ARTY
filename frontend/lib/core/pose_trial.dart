/// The trial of the pose engine in the app (SPEC-003, ADR-033). Off unless the build asks with
/// `--dart-define=ARTY_POSE_TRIAL=true`; the native side is asked for apart from it, with
/// `-Party.poseTrial=true`.
library;

import 'package:flutter/foundation.dart';

/// False in a release, known to the compiler: what stands behind it is left out of the build.
/// Ask it before asking whether the trial is on.
const bool kTrialCanExist = !kReleaseMode;

const bool _asked = bool.fromEnvironment('ARTY_POSE_TRIAL');

/// Never in a release, and only where the native engine exists.
bool poseTrialAllowed({
  required bool asked,
  required bool isRelease,
  required bool isWeb,
  required TargetPlatform platform,
}) => asked && !isRelease && !isWeb && platform == TargetPlatform.android;

bool get isPoseTrial => poseTrialAllowed(
  asked: _asked,
  isRelease: kReleaseMode,
  isWeb: kIsWeb,
  platform: defaultTargetPlatform,
);
