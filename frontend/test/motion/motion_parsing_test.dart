// The Dart engine refuses what the Python contract refuses: unknown fields, wrong types and a
// PoseSequence that contradicts its own frames (P13-01).
import 'dart:convert';
import 'dart:io';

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
}
