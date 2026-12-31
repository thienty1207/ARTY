// S003-T01: the Dart engine must give the Python reference's answer on the shared cases: angles
// within 0.1 degrees, and everything else (measured or unknown, reasons, coverage, phase order and
// boundaries, field sets) identical.
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/phases.dart' show PhaseConfig;
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/reliability.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

Side? _side(Object? name) =>
    name == null ? null : Side.values.byName(name as String);

// Without a mark the engine gives no phases. The cases run with the guess, so that the rules behind
// it are still compared; a case with "guess_without_mark": false runs as the app does.
const _guess = PhaseConfig(guessWithoutMark: true);

// The methods the file was recorded with, which must be the ones of this engine.
const _recordedWith = {
  'angle_2d_display_pixels': 1,
  'trunk_lean_image_plane': 2,
  'kick_leg_speed': 2,
};

void main() {
  final document = loadMotionCases();
  var widest = 0.0;
  var compared = 0;
  void largest(double difference) {
    compared++;
    if (difference > widest) widest = difference;
  }

  tearDownAll(() {
    // ignore: avoid_print
    print('motion parity: $compared angle numbers, widest difference $widest');
  });

  test('the shared file is the expected format', () {
    expect(document['schema'], 'arty.motion_cases/1');
    expect(casesOf(document, 'cases').length, greaterThanOrEqualTo(114));
  });

  for (final shared in casesOf(document, 'cases')) {
    final name = shared['name']! as String;
    test('case $name', () {
      final pose = PoseSequence.fromJson(shared['pose']);
      // The defaults themselves, so that a change of a default is seen here.
      final config = shared['guess_without_mark'] == false
          ? const PhaseConfig()
          : _guess;
      final motion = analyzeClip(
        pose,
        dominantFoot: _side(shared['dominant_foot']),
        contactPtsMs: shared['contact_pts_ms'] as int?,
        config: config,
      );
      if (shared['kind'] == 'geometry') {
        final knee = motion.series.firstWhere(
          (s) => s.metricId == 'right_knee_angle',
        );
        final truth = shared['right_knee_angle_degrees'] as num?;
        if (truth == null) {
          expect(knee.values, everyElement(isNull));
        } else {
          for (final value in knee.values) {
            expect(value, isNotNull);
            expect(value!, closeTo(truth.toDouble(), angleTolerance));
          }
        }
        return;
      }
      expect(shared['recorded_with'], _recordedWith);
      expect(
        differences(
          motion.toJson(),
          shared['expected'],
          name,
          largest: largest,
        ),
        isEmpty,
      );
      final reliability = shared['expected_reliability'] as List<Object?>?;
      if (reliability != null) {
        final verdicts = [
          for (final v in assess(pose, motion, config: config)) v.toJson(),
        ];
        expect(
          differences(
            verdicts,
            reliability,
            '$name.reliability',
            largest: largest,
          ),
          isEmpty,
        );
      }
    });
  }

  for (final shared in casesOf(document, 'sessions')) {
    final name = shared['name']! as String;
    test('session $name: two clips, one after the other', () {
      final results = analyzeSession(
        personal: PoseSequence.fromJson(shared['personal']),
        reference: PoseSequence.fromJson(shared['reference']),
        dominantFoot: _side(shared['dominant_foot']),
        contacts: (shared['contacts']! as Map<String, Object?>).map(
          (id, ms) => MapEntry(id, ms! as int),
        ),
        config: _guess,
      );
      expect(
        differences(
          [for (final r in results) r.toJson()],
          shared['expected'],
          name,
          largest: largest,
        ),
        isEmpty,
      );
    });
  }

  for (final shared in casesOf(document, 'refusals')) {
    test('refused like the reference: ${shared['name']}', () {
      expect(
        () => analyzeClip(
          PoseSequence.fromJson(shared['pose']),
          dominantFoot: Side.right,
          contactPtsMs: shared['contact_pts_ms']! as int,
        ),
        throwsA(
          isA<MotionInputException>().having(
            (e) => e.code,
            'code',
            shared['code'],
          ),
        ),
      );
    });
  }
}
