// P17-01: an ankle faster than in walking but slower than in a kick seen from the side. The limits
// are shared cases (motion_parity_test.dart); here is the licensed kick filmed from the front, with
// a mark that the shared file does not have. backend/tests/unit/test_motion_unclear.py asks the same
// numbers of the Python engine. Nobody has labelled the clip: this is parity, not accuracy.
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/phases.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

void main() {
  final cases = casesOf(loadMotionCases(), 'cases');
  PoseSequence poseOf(String name) => PoseSequence.fromJson(
    cases.singleWhere((c) => c['name'] == name)['pose'],
  );
  final kick = poseOf('single_kick_lite_python');

  for (final foot in [Side.right, null]) {
    test('the licensed kick, foot ${foot?.name}', () {
      // Without a mark the movement is only asked when guessing is switched on (ADR-034).
      for (final (config, reason) in const [
        (PhaseConfig(), 'contact_not_marked'),
        (PhaseConfig(guessWithoutMark: true), 'unclear_kick_motion'),
      ]) {
        final plain = analyzeClip(kick, dominantFoot: foot, config: config);
        expect({for (final p in plain.phases) p.reason}, {reason});
      }

      final marked = analyzeClip(kick, dominantFoot: foot, contactPtsMs: 367);
      expect(marked.kickingSide.side, Side.right);
      expect(
        [for (final p in marked.phases) (p.startPtsMs, p.endPtsMs)],
        [(null, null), (133, 300), (300, 367), (367, 467)],
      );
    });
  }

  test('the walking limit can be set', () {
    final motion = analyzeClip(
      poseOf('exactly_6_with_a_mark'),
      dominantFoot: Side.right,
      contactPtsMs: 875,
      config: const PhaseConfig(maxWalkingSpeed: 6.5),
    );
    expect({for (final p in motion.phases) p.reason}, {'no_kick_motion'});
  });
}
