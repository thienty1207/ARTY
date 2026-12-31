// The following of the chosen person in Dart asks and decides what Python asked and decided
// (ADR-033). This says that two programs agree, not that either is right about a person.
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:flutter_test/flutter_test.dart';

import 'subject_cases.dart';

List<Object?> _written(SubjectStep step) => [
  step.state.wireName,
  step.reason?.wireName,
  if (step.region case final region?)
    [region.left, region.top, region.width, region.height]
  else
    null,
];

/// Every value of the pose that Python gave, to the last bit.
void _expectPose(Pose? pose, Json? given, Json frame, String where) {
  if (given == null) {
    expect(pose, isNull, reason: where);
    return;
  }
  final call = objects(frame['calls'])[given['call']! as int];
  final expected = poseOf(
    (call['poses']! as List<Object?>)[given['pose']! as int],
  );
  for (final i in integers(given['missing'])) {
    expected.values.fillRange(5 * i, 5 * i + 5, double.nan);
  }
  expect(pose, isNotNull, reason: where);
  for (final (i, value) in expected.values.indexed) {
    final actual = pose!.values[i];
    expect(
      value.isNaN ? actual.isNaN : actual == value,
      isTrue,
      reason: '$where, value $i: $actual instead of $value',
    );
  }
}

void main() {
  var frames = 0, calls = 0, looks = 0, regions = 0;

  for (final scene in loadSubjectCases()) {
    test('decides as Python does: ${scene['name']}', () async {
      final eyes = RecordedEyes(scene);
      final subject = SelectedSubject(
        objects(scene['choices']).map(choiceOf),
        eyes: eyes,
        size: sizeOf(scene),
      );
      for (final frame in objects(scene['frames'])) {
        final ptsMs = frame['pts_ms'] as int?;
        if (ptsMs == null) continue;
        final where = 'at $ptsMs ms';
        eyes.show(frame);
        final pose = await subject.detect(ptsMs);
        expect(eyes.unasked, isEmpty, reason: where);
        expect(_written(subject.trace.last), frame['step'], reason: where);
        _expectPose(pose, frame['given'] as Json?, frame, where);
        frames++;
      }
      calls += eyes.calls;
      looks += eyes.looks;
      regions += eyes.regions;
    });
  }

  tearDownAll(() {
    // ignore: avoid_print
    print(
      'subject parity: $frames frames, $calls calls over the bridge, '
      '$regions regions in $looks looks',
    );
  });
}
