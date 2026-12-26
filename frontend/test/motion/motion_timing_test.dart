// The clip that tool/motion_timing.dart measures must be one the engine reads (P14-24): nothing
// else runs that tool, so a stricter reader would break it unseen.
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../tool/motion_timing.dart';

void main() {
  for (final (seconds, fps) in [(3, 30), (12, 60)]) {
    test('a synthetic clip of $seconds s at $fps fps is read', () {
      final clip = PoseSequence.fromJson(syntheticClip(seconds, fps));
      expect(clip.frames, hasLength(seconds * fps));
    });
  }
}
