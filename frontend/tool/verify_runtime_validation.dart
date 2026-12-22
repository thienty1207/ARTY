// Proves that VideoInputLimits refuses a broken configuration when assertions are OFF, as they
// are in a release build (PROMPT 09 / B3). Pure Dart: run from frontend/ with
//
//   dart run tool/verify_runtime_validation.dart                  # assertions off
//   dart run --enable-asserts tool/verify_runtime_validation.dart # assertions on
//
// Exit code 0 only if every broken configuration is refused and every valid one is accepted.
// ignore_for_file: avoid_print

import 'dart:io';

import 'package:arty/features/video_input/domain/video_input_limits.dart';

void main() {
  var assertionsOn = false;
  assert(assertionsOn = true, 'only runs when assertions are on');
  print('assertions: ${assertionsOn ? 'ON' : 'OFF (release behaviour)'}');

  var failures = 0;
  void check(bool ok, String what) {
    print('${ok ? 'PASS' : 'FAIL'}  $what');
    if (!ok) failures++;
  }

  bool refused(VideoInputLimits Function() make) {
    try {
      make();
      return false;
    } on ArgumentError {
      return true;
    } on Object {
      return false; // an AssertionError is not a release safeguard
    }
  }

  final broken = <String, VideoInputLimits Function()>{
    'maxDurationMs 0': () => VideoInputLimits(maxDurationMs: 0),
    'maxDurationMs -60000': () => VideoInputLimits(maxDurationMs: -60000),
    'maxSizeBytes 0': () => VideoInputLimits(maxSizeBytes: 0),
    'recommendedMinDurationMs -1': () =>
        VideoInputLimits(recommendedMinDurationMs: -1),
    'recommended maximum below minimum': () => VideoInputLimits(
      recommendedMinDurationMs: 10000,
      recommendedMaxDurationMs: 5000,
    ),
    'lowLightMeanLuma -0.5': () => VideoInputLimits(lowLightMeanLuma: -0.5),
    'lowLightMeanLuma 2': () => VideoInputLimits(lowLightMeanLuma: 2),
    'lowLightMeanLuma NaN': () =>
        VideoInputLimits(lowLightMeanLuma: double.nan),
    'lowLightMeanLuma infinity': () =>
        VideoInputLimits(lowLightMeanLuma: double.infinity),
  };
  for (final MapEntry(key: name, value: make) in broken.entries) {
    check(refused(make), 'refused: $name');
  }

  final valid = <String, VideoInputLimits Function()>{
    'defaults': () => VideoInputLimits(),
    'boundaries': () => VideoInputLimits(
      maxDurationMs: 1,
      maxSizeBytes: 1,
      recommendedMinDurationMs: 0,
      recommendedMaxDurationMs: 0,
      lowLightMeanLuma: 0,
    ),
    'maximum below advice': () => VideoInputLimits(maxDurationMs: 8000),
    'luma 1': () => VideoInputLimits(lowLightMeanLuma: 1),
  };
  for (final MapEntry(key: name, value: make) in valid.entries) {
    check(!refused(make), 'accepted: $name');
  }

  print(
    failures == 0 ? 'result: ALL CHECKS PASSED' : 'result: $failures FAILED',
  );
  exitCode = failures == 0 ? 0 : 1;
}
