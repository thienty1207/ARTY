// ADR-034, checked from outside: a version 2 document that contradicts itself is
// not written. Synthetic poses only.

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

void main() {
  test('phases of a leg that is unknown are not written', () {
    // The Python reader refuses this document: "phase_inconsistent: approach is
    // of no leg" (test_motion_kick_evidence.py).
    final cases = casesOf(loadMotionCases(), 'cases');
    final pose = PoseSequence.fromJson(
      cases.singleWhere((c) => c['name'] == 'foot_left_kick_right')['pose'],
    );
    final kick = analyzeClip(pose, contactPtsMs: 1600);
    expect(kick.phases.where((p) => p.observed), isNotEmpty);
    final unknownLeg = ClipMotion(
      clipId: kick.clipId,
      kickingSide: const KickingSide(
        dominantFoot: null,
        side: null,
        source: null,
        imageSide: null,
        reason: 'kicking_side_ambiguous',
      ),
      contact: kick.contact,
      series: kick.series,
      observations: kick.observations,
      phases: kick.phases,
    );
    expect(
      () => poseMotionDocument([(pose, unknownLeg)]),
      throwsA(isA<MotionInputException>()),
    );
  });
}
