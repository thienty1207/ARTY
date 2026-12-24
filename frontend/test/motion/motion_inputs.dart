// Longer synthetic clips for the timing tests and benchmarks, built from a shared case: the
// recorded movement once, then the body holds its last pose, so that one action stays one.
import 'dart:convert';

/// [seconds] at [fps] from the frames of [pose] (a PoseSequence document).
Map<String, Object?> kickClip(
  Object? pose, {
  required int seconds,
  required int fps,
}) {
  final source = jsonDecode(jsonEncode(pose)) as Map<String, Object?>;
  final frames = (source['frames']! as List<Object?>)
      .cast<Map<String, Object?>>();
  final poses = [
    for (final f in frames)
      if (f['status'] == 'pose') f,
  ];
  final total = seconds * fps;
  final made = <Map<String, Object?>>[];
  for (var i = 0; i < total; i++) {
    final time = (i * 1000 / fps).round();
    // The frame of the recorded movement shown at this time, else its last one.
    var shown = poses.lastWhere(
      (f) => (f['pts_ms']! as int) <= time,
      orElse: () => poses.first,
    );
    shown = {...shown, 'index': i, 'pts_ms': time, 'source_pts_ms': time};
    made.add(shown);
  }
  final last = made.isEmpty ? 0 : made.last['pts_ms']! as int;
  return {
    ...source,
    'frames': made,
    'duration_ms': last,
    'coverage': {
      'frames_decoded': total,
      'frames_analyzed': total,
      'frames_with_one_pose': total,
      'frames_no_pose': 0,
      'frames_multiple_people': 0,
      'frames_without_usable_timestamp': 0,
      'sampling': 'all_frames',
      'pose_ratio': total == 0 ? null : 1.0,
    },
  };
}
