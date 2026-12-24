/// Measurements of one clip, or of the personal and reference clips one after the other, from
/// their PoseSequences; never two clips at once and no state between clips. Cancellation is
/// latched and checked at the same steps as the Python reference, and once more right before a
/// result is returned: a cancelled analysis publishes nothing.
///
/// Not connected to any screen (SPEC-003 spike, ADR-029).
library;

import '../domain/geometry.dart';
import '../domain/metrics.dart';
import '../domain/motion_result.dart';
import '../domain/phases.dart';
import '../domain/pose_sequence.dart';

class MotionCancelled implements Exception {
  @override
  String toString() => 'MotionCancelled';
}

/// A request the engine refuses, with the same code as the Python reference.
class MotionInputException implements Exception {
  MotionInputException(this.code);

  final String code;

  @override
  String toString() => 'MotionInputException: $code';
}

/// Once cancelled, stays cancelled.
class MotionCancellation {
  bool _cancelled = false;

  bool get isCancelled => _cancelled;

  void cancel() => _cancelled = true;

  void check() {
    if (_cancelled) throw MotionCancelled();
  }
}

/// [onStep] runs right before each cancellation check ("start", "metrics", "kicking_side",
/// "phases", "observations"), so that a test can cancel there.
ClipMotion analyzeClip(
  PoseSequence sequence, {
  Side? dominantFoot,
  int? contactPtsMs,
  PhaseConfig config = const PhaseConfig(),
  MotionCancellation? cancellation,
  void Function(String step)? onStep,
}) {
  void step(String name) {
    onStep?.call(name);
    cancellation?.check();
  }

  step('start');
  if (contactPtsMs != null &&
      (contactPtsMs < 0 || contactPtsMs > sequence.durationMs)) {
    throw MotionInputException('contact_mark_outside_clip');
  }
  final refused = inputProblem(sequence, config);
  final points = pixelPoints(sequence);
  var arrays = metricArrays(points);
  step('metrics');
  final moves = kinematics(sequence, points, config);
  final side = kickingSide(moves, points, dominantFoot, config, refused);
  step('kicking_side');
  final phases = segment(sequence, side, moves, contactPtsMs, config, refused);
  step('phases');
  final summaries = observationsOf(
    sequence,
    arrays,
    phases,
    contactPtsMs,
    refused,
  );
  final series = metricSeries(arrays);
  step('observations');
  return ClipMotion(
    clipId: sequence.clipId,
    kickingSide: side,
    contact: ContactMark(contactPtsMs),
    // No value from a clip that cannot be read as one person.
    series: refused == null
        ? series
        : [
            for (final s in series)
              MetricSeries(
                metricId: s.metricId,
                method: s.method,
                methodVersion: s.methodVersion,
                values: List<double?>.filled(s.values.length, null),
              ),
          ],
    observations: summaries,
    phases: phases,
  );
}

/// The personal clip, then the reference. The user's dominant foot applies to their own clip
/// only; contact marks are by clip id.
List<ClipMotion> analyzeSession({
  required PoseSequence personal,
  required PoseSequence reference,
  Side? dominantFoot,
  Map<String, int> contacts = const {},
  PhaseConfig config = const PhaseConfig(),
  MotionCancellation? cancellation,
  void Function(String step)? onStep,
}) {
  if (personal.role != 'personal' || reference.role != 'reference') {
    throw MotionInputException('role_mismatch');
  }
  if (contacts.keys.any(
    (id) => id != personal.clipId && id != reference.clipId,
  )) {
    throw MotionInputException('contact_unknown_clip');
  }
  final results = <ClipMotion>[];
  for (final (clip, foot) in [(personal, dominantFoot), (reference, null)]) {
    cancellation?.check();
    results.add(
      analyzeClip(
        clip,
        dominantFoot: foot,
        contactPtsMs: contacts[clip.clipId],
        config: config,
        cancellation: cancellation,
        onStep: onStep,
      ),
    );
  }
  onStep?.call('publish');
  cancellation?.check(); // the completion point: after this the result exists
  return List.unmodifiable(results);
}

/// The `arty.pose_motion` v1 document of analysed clips.
Map<String, Object?> poseMotionDocument(
  List<(PoseSequence, ClipMotion)> clips, {
  String? sessionId,
}) => {
  'contract': 'arty.pose_motion',
  'schema_version': 1,
  'session_id': sessionId,
  'skill': 'shooting_basic',
  'clips': [
    for (final (pose, motion) in clips)
      {'pose': pose.toJson(), 'motion': motion.toJson()},
  ],
};
