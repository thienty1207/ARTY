// The flag of the pose trial (ADR-033): off unless asked for, and never in a release, on the web
// or on another system than Android.
import 'package:arty/core/pose_trial.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

bool _allowed({
  bool asked = true,
  bool isRelease = false,
  bool isWeb = false,
  TargetPlatform platform = TargetPlatform.android,
}) => poseTrialAllowed(
  asked: asked,
  isRelease: isRelease,
  isWeb: isWeb,
  platform: platform,
);

void main() {
  test('only a non-release Android build that asked for it has the trial', () {
    expect(_allowed(), isTrue);
    expect(_allowed(asked: false), isFalse);
    expect(_allowed(isRelease: true), isFalse);
    expect(_allowed(isWeb: true), isFalse);
    expect(_allowed(platform: TargetPlatform.iOS), isFalse);
  });

  test('a build that did not ask has no trial', () {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    addTearDown(() => debugDefaultTargetPlatformOverride = null);
    expect(isPoseTrial, isFalse);
  });
}
