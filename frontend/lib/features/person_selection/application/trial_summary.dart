/// What the result screen of the trial says of the measured clips, in plain values: no type of the
/// motion engine and nothing of Flutter. It only reads what the engine found; a value that is not
/// there stays missing, with the reason.
library;

import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/video_input/domain/video_role.dart';

enum BodySide { left, right }

enum TrialPhaseName { approach, preparation, swing, followThrough }

/// Why a value, the leg or a phase is not there.
enum MissingReason {
  notMarked,
  noFrameAtMoment,
  bodyNotSeen,
  legUnknown,
  legsAlike,
  legsNotSeen,
  noKickSeen,
  markDoesNotFit,
  severalKicks,
  movementNotSeen,
  severalPeople,
  nobodySeen,
  noFrameTimes,
  tooLittleSeen,
  notSteady,
  other,
}

/// An angle in the picture at the marked moment: whole degrees, or why there are none.
class AngleReading {
  const AngleReading.degrees(int this.degrees) : missing = null;
  const AngleReading.missing(MissingReason this.missing) : degrees = null;

  final int? degrees;
  final MissingReason? missing;
}

/// A phase with its start and end, or why it was not found.
class PhaseReading {
  const PhaseReading(this.phase, {this.start, this.end, this.missing});

  final TrialPhaseName phase;
  final Duration? start;
  final Duration? end;
  final MissingReason? missing;
}

typedef MethodUsed = ({String name, int version});

typedef ModelUsed = ({
  String id,
  String variant,
  String version,
  String runtime,
  String runtimeVersion,
});

class ClipSummary {
  const ClipSummary({
    required this.role,
    required this.isPartial,
    required this.measured,
    required this.total,
    required this.framesWithPerson,
    required this.frames,
    required this.markedAt,
    required this.kickingLeg,
    required this.legMissing,
    this.otherFootThanNamed = false,
    required this.phases,
    required this.knee,
    required this.hip,
    required this.trunk,
    this.methods = const [],
    this.model,
  });

  final VideoRole role;

  /// He was lost before the end, and the user kept what had been measured.
  final bool isPartial;

  /// How much of the video was measured, of its whole length.
  final Duration? measured;
  final Duration? total;

  /// Frames in which the person was found, of all frames of the video.
  final int? framesWithPerson;
  final int? frames;

  /// The moment of ball contact, as the user marked it.
  final Duration? markedAt;

  /// Named only when the movement around the marked moment looks like a kick (ADR-034).
  final BodySide? kickingLeg;

  /// Why no leg is named, and why nothing is read at the mark.
  final MissingReason? legMissing;

  /// The user named a foot for this clip, and the other leg kicked.
  final bool otherFootThanNamed;

  final List<PhaseReading> phases;

  /// Knee and hip of the kicking leg.
  final AngleReading knee;
  final AngleReading hip;

  /// From upright; positive leans to the right of the picture.
  final AngleReading trunk;

  final List<MethodUsed> methods;
  final ModelUsed? model;

  /// The user marked a moment, but no one kick could be made out there.
  bool get markMayBeWrong =>
      markedAt != null &&
      switch (legMissing) {
        MissingReason.noKickSeen ||
        MissingReason.markDoesNotFit ||
        MissingReason.legsAlike ||
        MissingReason.severalKicks => true,
        _ => false,
      };
}

/// Each clip on its own; nothing is compared.
class TrialSummary {
  const TrialSummary({this.personal, this.reference});

  final ClipSummary? personal;
  final ClipSummary? reference;
}

TrialSummary summariseTrial(AnalysisTrialResult result) => TrialSummary(
  personal: switch (result.personal) {
    final clip? => summariseClip(clip),
    null => null,
  },
  reference: switch (result.reference) {
    final clip? => summariseClip(clip),
    null => null,
  },
);

ClipSummary summariseClip(ClipMeasurement measurement) {
  final motion = measurement.motion;
  final sequence = measurement.sequence;
  final total = sequence.durationMs > 0
      ? Duration(milliseconds: sequence.durationMs)
      : null;
  final coverage = sequence.coverage;
  final hasFrames = coverage.framesDecoded > 0;
  final contact = motion.contact;
  // A leg and the values at the mark are told only for a mark that the movement supports.
  final side = contact.motionCheck == markSupported
      ? motion.kickingSide.side
      : null;
  final legMissing = side != null
      ? null
      : _reasonOf(
          contact.motionReason ??
              motion.kickingSide.reason ??
              (measurement.contactPtsMs == null
                  ? 'contact_not_marked'
                  : 'kicking_side_unknown'),
        );

  AngleReading angle(String? metricId) {
    if (measurement.contactPtsMs == null) {
      return const AngleReading.missing(MissingReason.notMarked);
    }
    if (legMissing != null) return AngleReading.missing(legMissing);
    for (final o in motion.observations) {
      if (o.statistic != 'at_mark' || o.metricId != metricId) continue;
      final value = o.value;
      return o.validity == measured && value != null
          ? AngleReading.degrees(value.round())
          : AngleReading.missing(_reasonOf(o.uncertaintyReason));
    }
    return const AngleReading.missing(MissingReason.other);
  }

  return ClipSummary(
    role: measurement.role,
    isPartial: measurement.isPartial,
    measured: measurement.isPartial ? _lostAt(measurement.selection) : total,
    total: total,
    framesWithPerson: hasFrames ? coverage.framesWithOnePose : null,
    frames: hasFrames ? coverage.framesDecoded : null,
    markedAt: switch (measurement.contactPtsMs) {
      final ms? => Duration(milliseconds: ms),
      null => null,
    },
    kickingLeg: switch (side) {
      Side.left => BodySide.left,
      Side.right => BodySide.right,
      null => null,
    },
    legMissing: legMissing,
    otherFootThanNamed:
        side != null &&
        measurement.dominantFoot != null &&
        measurement.dominantFoot != side,
    phases: [for (final id in PhaseId.values) _phase(motion, id, legMissing)],
    knee: angle(side == null ? null : '${side.name}_knee_angle'),
    hip: angle(side == null ? null : '${side.name}_hip_angle'),
    trunk: angle('trunk_lean_image_plane'),
    methods: _methods(measurement),
    model: _model(sequence.toJson()['model']),
  );
}

/// Where the following stopped being sure: the first of the frames at the end that are in the same
/// state as the last one, as the measuring told the user when it offered to keep this part.
Duration? _lostAt(Map<String, Object?> selection) {
  final frames = selection['frames'];
  if (frames is! List || frames.isEmpty) return null;
  final last = (frames.last as Map)['state'];
  var first = frames.length - 1;
  while (first > 0 && (frames[first - 1] as Map)['state'] == last) {
    first--;
  }
  final ms = (frames[first] as Map)['pts_ms'];
  return ms is int ? Duration(milliseconds: ms) : null;
}

/// [noKick] says why there is no kick at the mark: then no time is told as a phase of one, although
/// the engine may have timed the movement before it.
PhaseReading _phase(ClipMotion motion, PhaseId id, MissingReason? noKick) {
  final name = switch (id) {
    PhaseId.approach => TrialPhaseName.approach,
    PhaseId.preparation => TrialPhaseName.preparation,
    PhaseId.swing => TrialPhaseName.swing,
    PhaseId.followThrough => TrialPhaseName.followThrough,
  };
  if (noKick != null) return PhaseReading(name, missing: noKick);
  for (final phase in motion.phases) {
    if (phase.phaseId != id) continue;
    final start = phase.startPtsMs;
    final end = phase.endPtsMs;
    return phase.observed && start != null && end != null
        ? PhaseReading(
            name,
            start: Duration(milliseconds: start),
            end: Duration(milliseconds: end),
          )
        : PhaseReading(name, missing: _reasonOf(phase.reason));
  }
  return PhaseReading(name, missing: MissingReason.other);
}

/// The reason codes of the engine in the words the screen has.
MissingReason _reasonOf(String? code) => switch (code) {
  'contact_not_marked' => MissingReason.notMarked,
  'no_frame_near_mark' => MissingReason.noFrameAtMoment,
  'landmarks_unusable' => MissingReason.bodyNotSeen,
  'kicking_side_unknown' => MissingReason.legUnknown,
  'kicking_side_ambiguous' => MissingReason.legsAlike,
  'no_kick_motion' || 'unclear_kick_motion' => MissingReason.noKickSeen,
  'contact_mark_conflicts_with_motion' => MissingReason.markDoesNotFit,
  'multiple_actions' => MissingReason.severalKicks,
  'leg_not_seen_near_mark' => MissingReason.legsNotSeen,
  'no_approach_motion_observed' ||
  'no_knee_flexion_observed' ||
  'no_backswing_observed' ||
  'no_motion_after_peak' => MissingReason.movementNotSeen,
  'multiple_people' => MissingReason.severalPeople,
  'no_person' => MissingReason.nobodySeen,
  'no_usable_timestamp' || 'invalid_timestamps' => MissingReason.noFrameTimes,
  'insufficient_coverage' ||
  'insufficient_temporal_coverage' ||
  'too_few_frames' => MissingReason.tooLittleSeen,
  'unstable_landmarks' ||
  'unstable_phase' ||
  'unstable_value' => MissingReason.notSteady,
  _ => MissingReason.other,
};

List<MethodUsed> _methods(ClipMeasurement measurement) {
  final used = <String, int>{
    for (final o in measurement.motion.observations) o.method: o.methodVersion,
    for (final p in measurement.motion.phases) p.method: p.methodVersion,
  };
  final method = measurement.selection['method'];
  final version = measurement.selection['method_version'];
  if (method is String && version is int) used[method] = version;
  if (measurement.reliabilityRules.split('/') case [final name, final number]) {
    used[name] = int.parse(number);
  }
  return [for (final e in used.entries) (name: e.key, version: e.value)];
}

ModelUsed? _model(Object? data) {
  if (data case {
    'model_id': final String id,
    'variant': final String variant,
    'version': final String version,
    'runtime': final String runtime,
    'runtime_version': final String runtimeVersion,
  }) {
    return (
      id: id,
      variant: variant,
      version: version,
      runtime: runtime,
      runtimeVersion: runtimeVersion,
    );
  }
  return null;
}
