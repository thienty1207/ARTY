import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:flutter_test/flutter_test.dart';

/// (position among all decoded frames, time from the first usable one).
List<(int, int)> _frames(List<int?> sourceUs) => [
  for (final moment in ClipTimeline.fromSourceTimes(sourceUs).moments)
    (moment.frameIndex, moment.timeMs),
];

void main() {
  test('variable frame rate: each frame keeps its own time', () {
    expect(_frames([0, 33000, 50000, 150000, 151000]), [
      (0, 0),
      (1, 33),
      (2, 50),
      (3, 150),
      (4, 151),
    ]);
  });

  test('slow motion at 240 frames a second keeps every frame apart', () {
    final timeline = ClipTimeline.fromSourceTimes([0, 4167, 8333, 12500]);
    expect(timeline.moments.map((m) => m.timeMs), [0, 4, 8, 13]);
    expect(timeline.closestGapMs, 4);
  });

  test('a first time stamp that is not 0 is the start of the clip', () {
    expect(_frames([5000000, 5040000]), [(0, 0), (1, 40)]);
  });

  test('a frame without a stamp is left out, the others keep their place', () {
    expect(_frames([null, 1000000, null, 1033000]), [(1, 0), (3, 33)]);
  });

  test('a repeated or backward stamp is left out', () {
    expect(_frames([1000000, 1033000, 1033000, 1020000, 990000, 1066000]), [
      (0, 0),
      (1, 33),
      (5, 66),
    ]);
  });

  // The engine counts in whole milliseconds, half a millisecond upwards, and takes the
  // difference of those: two stamps in one millisecond are a repeated time.
  test(
    'microseconds become the engine\'s milliseconds before anything else',
    () {
      expect(_frames([1000499, 1000500, 1001499, 1002500]), [
        (0, 0),
        (1, 1),
        (3, 3),
      ]);
    },
  );

  test('a clip without one usable stamp is empty, not a crash', () {
    final timeline = ClipTimeline.fromSourceTimes([null, null]);
    expect(timeline.isEmpty, isTrue);
    expect(timeline.length, 0);
    expect(timeline.closestGapMs, isNull);
    expect(ClipTimeline.fromSourceTimes(const []).isEmpty, isTrue);
  });
}
