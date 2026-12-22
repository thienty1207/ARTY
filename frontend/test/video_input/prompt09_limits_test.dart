import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:flutter_test/flutter_test.dart';

/// PROMPT 09 / B3. A configuration that makes no sense is refused by ordinary code, not by
/// `assert`, so it is refused in a release build too. `flutter test` runs with assertions on;
/// `tool/verify_runtime_validation.dart` proves the same with them off.

void main() {
  test('the approved defaults, from the constructor and the constant', () {
    for (final limits in [VideoInputLimits(), VideoInputLimits.defaults]) {
      expect(limits.maxDurationMs, 60000);
      expect(limits.maxSizeBytes, 100000000);
      expect(limits.recommendedMinDurationMs, 10000);
      expect(limits.recommendedMaxDurationMs, 30000);
      expect(limits.lowLightMeanLuma, 0.12);
    }
  });

  final broken = <String, VideoInputLimits Function()>{
    'maxDurationMs 0': () => VideoInputLimits(maxDurationMs: 0),
    'maxDurationMs -1': () => VideoInputLimits(maxDurationMs: -1),
    'maxSizeBytes 0': () => VideoInputLimits(maxSizeBytes: 0),
    'maxSizeBytes -1': () => VideoInputLimits(maxSizeBytes: -1),
    'recommendedMinDurationMs -1': () =>
        VideoInputLimits(recommendedMinDurationMs: -1),
    'recommended maximum below minimum': () => VideoInputLimits(
      recommendedMinDurationMs: 10000,
      recommendedMaxDurationMs: 9999,
    ),
    'lowLightMeanLuma -0.1': () => VideoInputLimits(lowLightMeanLuma: -0.1),
    'lowLightMeanLuma 1.01': () => VideoInputLimits(lowLightMeanLuma: 1.01),
    'lowLightMeanLuma NaN': () =>
        VideoInputLimits(lowLightMeanLuma: double.nan),
    'lowLightMeanLuma infinite': () =>
        VideoInputLimits(lowLightMeanLuma: double.infinity),
  };
  for (final MapEntry(key: name, value: make) in broken.entries) {
    test('$name is refused with a real error, not an assertion', () {
      expect(make, throwsArgumentError);
    });
  }

  test('the boundaries themselves are accepted', () {
    final smallest = VideoInputLimits(
      maxDurationMs: 1,
      maxSizeBytes: 1,
      recommendedMinDurationMs: 0,
      recommendedMaxDurationMs: 0,
      lowLightMeanLuma: 0,
    );
    expect(smallest.maxDurationMs, 1);
    expect(VideoInputLimits(lowLightMeanLuma: 1).lowLightMeanLuma, 1);
  });

  test(
    'a hard maximum below the advice stays allowed (stricter pilot limits)',
    () {
      final strict = VideoInputLimits(maxDurationMs: 8000);
      expect(strict.maxDurationMs, 8000);
      expect(strict.recommendedMinDurationMs, 10000);
    },
  );
}
