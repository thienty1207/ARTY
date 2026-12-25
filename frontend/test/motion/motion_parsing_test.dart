// The Dart engine refuses what the Python contract refuses: unknown fields, wrong types and a
// PoseSequence that contradicts its own frames (P13-01).
import 'dart:convert';
import 'dart:io';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

Map<String, Object?> _examplePose(int clip) {
  final document = jsonDecode(
    File('../tests/contract/pose_motion.v1.example.json').readAsStringSync(),
  ) as Map<String, Object?>;
  final entry = (document['clips']! as List<Object?>)[clip]!;
  return (entry as Map<String, Object?>)['pose']! as Map<String, Object?>;
}

/// A copy of the first clip's pose with [change] applied.
Map<String, Object?> _changed(void Function(Map<String, Object?>) change) {
  final copy = jsonDecode(jsonEncode(_examplePose(0))) as Map<String, Object?>;
  change(copy);
  return copy;
}

Map<String, Object?> _frame(Map<String, Object?> pose, int i) =>
    (pose['frames']! as List<Object?>)[i]! as Map<String, Object?>;

void main() {
  test('the contract example and the shared cases parse', () {
    for (var clip = 0; clip < 2; clip++) {
      expect(PoseSequence.fromJson(_examplePose(clip)).frames, isNotEmpty);
    }
    for (final shared in casesOf(loadMotionCases(), 'cases')) {
      PoseSequence.fromJson(shared['pose']);
    }
  });

  final refused = <String, void Function(Map<String, Object?>)>{
    'an unknown field': (p) => p['path'] = '/sdcard/x.mp4',
    'an unknown frame field': (p) => _frame(p, 0)['extra'] = 1,
    'a wrong type': (p) => p['display_width'] = '1280',
    'a float where an int belongs': (p) => p['duration_ms'] = 80.5,
    'another schema version': (p) => p['schema_version'] = 2,
    'a missing field': (p) => p.remove('coverage'),
    'an unknown status': (p) => _frame(p, 0)['status'] = 'guessed',
    'an unknown unusable reason': (p) => _frame(p, 0)['unusable'] = {
      'blurry': [1],
    },
    'a missing index': (p) => _frame(p, 1)['index'] = 7,
    'times that do not increase': (p) => _frame(p, 1)['pts_ms'] = 0,
    'a first time that is not 0': (p) => _frame(p, 0)['pts_ms'] = 5,
    'coverage that hides frames': (p) =>
        (p['coverage']! as Map<String, Object?>)['frames_decoded'] = 99,
    'another duration': (p) => p['duration_ms'] = 9999,
    'too few landmarks': (p) =>
        (_frame(p, 0)['landmarks'] as List<Object?>?)?.removeLast(),
  };

  for (final entry in refused.entries) {
    test('refused: ${entry.key}', () {
      expect(
        () => PoseSequence.fromJson(_changed(entry.value)),
        throwsA(isA<PoseFormatException>()),
      );
    });
  }

  test(
    'an unchanged copy is accepted, so the refusals above are about the change',
    () {
      PoseSequence.fromJson(_changed((_) {}));
    },
  );

  // Contracts README: an integer is never read from true or 1.0.
  for (final value in <Object>[1.0, true]) {
    test('refused: schema_version written as $value', () {
      expect(
        () =>
            PoseSequence.fromJson(_changed((p) => p['schema_version'] = value)),
        throwsA(isA<PoseFormatException>()),
      );
    });
  }

  test('an error names the frame and landmark, not their values', () {
    final pose = _changed((p) {
      final rows = _frame(p, 1)['landmarks']! as List<Object?>;
      rows[26] = [0.123456, 0.654321, 0.0, 0.0, 0.0];
    });
    expect(
      () => PoseSequence.fromJson(pose),
      throwsA(
        isA<PoseFormatException>()
            .having(
              (e) => e.message,
              'message',
              contains('unusable_mismatch: frame 1, landmark 26'),
            )
            .having((e) => e.message, 'message', isNot(contains('0.123456'))),
      ),
    );
  });

  test('in the isolate, a foot given with the reference is ignored', () async {
    final job = await startMotionAnalysis([
      ClipRequest(
        PoseSequence.fromJson(_examplePose(0)),
        dominantFoot: Side.left,
      ),
      ClipRequest(
        PoseSequence.fromJson(_examplePose(1)),
        dominantFoot: Side.right,
      ),
    ]);
    final [personal, reference] = await job.result;
    expect(personal.kickingSide.dominantFoot, Side.left);
    expect(reference.kickingSide.dominantFoot, isNull);
  });

  // P14-01: poseMotionDocument can be given any pose with any motion.
  group('a document pairs a pose with its own motion', () {
    final first = PoseSequence.fromJson(_examplePose(0));
    final second = PoseSequence.fromJson(_examplePose(1));

    ClipMotion changed(
      ClipMotion m, {
      List<MetricSeries>? series,
      List<MetricObservation>? observations,
      List<PhaseInterval>? phases,
    }) => ClipMotion(
      clipId: m.clipId,
      kickingSide: m.kickingSide,
      contact: m.contact,
      series: series ?? m.series,
      observations: observations ?? m.observations,
      phases: phases ?? m.phases,
    );

    void expectRefused(String code, List<(PoseSequence, ClipMotion)> clips) =>
        expect(
          () => poseMotionDocument(clips),
          throwsA(isA<MotionInputException>().having((e) => e.code, 'c', code)),
        );

    test('its own motion is written, for one clip or a session', () {
      final own = (first, analyzeClip(first));
      expect(poseMotionDocument([own])['clips'], hasLength(1));
      expect(
        poseMotionDocument([own, (second, analyzeClip(second))])['clips'],
        hasLength(2),
      );
    });

    test('the motion of the other clip is refused', () {
      expectRefused('motion_clip_mismatch', [(first, analyzeClip(second))]);
    });

    test('an observation of the other clip is refused', () {
      final own = analyzeClip(first);
      final other = analyzeClip(second).observations.first;
      expectRefused('motion_clip_mismatch', [
        (
          first,
          changed(own, observations: [...own.observations.skip(1), other]),
        ),
      ]);
    });

    test('the phases of the other clip are refused', () {
      final other = analyzeClip(second).phases;
      expectRefused('motion_clip_mismatch', [
        (first, changed(analyzeClip(first), phases: other)),
      ]);
    });

    test('a series with a value too few is refused', () {
      final own = analyzeClip(first);
      final last = own.series.last;
      final short = MetricSeries(
        metricId: last.metricId,
        method: last.method,
        methodVersion: last.methodVersion,
        values: last.values.sublist(1),
      );
      expectRefused('motion_clip_mismatch', [
        (
          first,
          changed(
            own,
            series: [...own.series.take(own.series.length - 1), short],
          ),
        ),
      ]);
    });

    test('what the Python reader refuses is not written', () {
      final own = (first, analyzeClip(first));
      final other = (second, analyzeClip(second));
      expectRefused('role_mismatch', []);
      expectRefused('role_mismatch', [other, own]);
      expectRefused('role_mismatch', [own, other, other]);
    });
  });
}
