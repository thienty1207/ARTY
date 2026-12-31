/// The two clips of one analysis in the trial, and what was measured of them: the input of the
/// comparison to come. No path or name is ever logged.
library;

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';

/// What was measured of one clip. Its versions are inside: the selection record, the model and
/// decoder of the sequence and the method version of every series.
class ClipMeasurement {
  const ClipMeasurement({
    required this.role,
    required this.sequence,
    required this.motion,
    required this.selection,
    required this.contactPtsMs,
    required this.dominantFoot,
    required this.isPartial,
    required this.reliabilityRules,
  });

  final VideoRole role;
  final PoseSequence sequence;
  final ClipMotion motion;

  /// Method, version, the user's choices and whom each frame took.
  final Map<String, Object?> selection;

  /// As the user gave them; null when not given. A reference clip has no foot of the user's.
  final int? contactPtsMs;
  final Side? dominantFoot;

  /// He was lost before the end, and the user kept what had been measured.
  final bool isPartial;

  /// The rules by which values without enough evidence are unknown in [motion].
  final String reliabilityRules;

  /// The `arty.pose_motion` document of this clip alone.
  Map<String, Object?> get document => poseMotionDocument([(sequence, motion)]);
}

/// Each clip on its own; one may be there without the other.
class AnalysisTrialResult {
  const AnalysisTrialResult({this.personal, this.reference});

  final ClipMeasurement? personal;
  final ClipMeasurement? reference;
}

enum TrialPhase {
  /// Not measured since the last change.
  ready,

  /// The person is being followed through the frames.
  measuring,

  /// The engine works on the followed frames.
  analysing,

  /// Waits for the user: choose again, or keep the measured part.
  lost,
  nobody,
  failed,
  cancelled,
  done,
}

class TrialClip {
  const TrialClip({
    required this.clipId,
    required this.media,
    this.choices = const [],
    this.shown = const [],
    this.contactPtsMs,
    this.phase = TrialPhase.ready,
    this.progress,
    this.outcome,
    this.keepsPart = false,
    this.measurement,
  });

  final String clipId;
  final LocalMediaRef media;
  final List<SubjectChoice> choices;

  /// The boxes the app showed for [choices]; see [MeasureRequest.shown].
  final List<BoxChoice> shown;
  final int? contactPtsMs;
  final TrialPhase phase;

  /// Frames done of the frames the file lists, once a first one is done.
  final (int, int)? progress;

  /// How the last following ended; kept until the clip or a choice changes.
  final ClipOutcome? outcome;

  /// The user keeps what was measured before the person was lost.
  final bool keepsPart;
  final ClipMeasurement? measurement;
}

class AnalysisTrialState {
  const AnalysisTrialState({
    this.personal,
    this.reference,
    this.dominantFoot,
    this.isRunning = false,
    this.stoppedInBackground = false,
  });

  final TrialClip? personal;
  final TrialClip? reference;

  /// The user's own, for the personal clip only.
  final Side? dominantFoot;
  final bool isRunning;

  /// The measuring was cancelled because the app left the screen; choices are kept.
  final bool stoppedInBackground;

  TrialClip? clip(VideoRole role) =>
      role == VideoRole.personal ? personal : reference;

  AnalysisTrialResult get result => AnalysisTrialResult(
    personal: personal?.measurement,
    reference: reference?.measurement,
  );

  AnalysisTrialState withClip(VideoRole role, TrialClip? clip) =>
      AnalysisTrialState(
        personal: role == VideoRole.personal ? clip : personal,
        reference: role == VideoRole.reference ? clip : reference,
        dominantFoot: dominantFoot,
        isRunning: isRunning,
        stoppedInBackground: stoppedInBackground,
      );

  AnalysisTrialState withRun({
    required bool isRunning,
    bool stoppedInBackground = false,
  }) => AnalysisTrialState(
    personal: personal,
    reference: reference,
    dominantFoot: dominantFoot,
    isRunning: isRunning,
    stoppedInBackground: stoppedInBackground,
  );

  AnalysisTrialState withDominantFoot(Side? side) => AnalysisTrialState(
    personal: personal,
    reference: reference,
    dominantFoot: side,
    isRunning: isRunning,
    stoppedInBackground: stoppedInBackground,
  );
}
