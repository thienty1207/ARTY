/// MetricObservation and PhaseInterval, the engine's output, serialised exactly like the
/// Python reference. Missing evidence is null with a reason, never 0. Angles are 2D angles in
/// the image plane of one camera: not anatomical joint angles, not speeds, and no score.
library;

enum Side {
  left,
  right;

  Side get other => this == left ? right : left;
}

enum PhaseId {
  approach('approach'),
  preparation('preparation'),
  swing('swing'),
  followThrough('follow_through');

  const PhaseId(this.wireName);

  final String wireName;
}

const measured = 'measured';
const unknown = 'unknown';

/// [ContactMark.motionCheck]
const markSupported = 'supported';
const markNotSupported = 'not_supported';

/// The only [KickingSide.source] since version 2 of the document (ADR-034).
const motionInference = 'motion_inference';

class Coverage {
  const Coverage(this.numerator, this.denominator, this.ratio);

  /// Frames of the scope with a usable value.
  final int numerator;

  /// All decoded frames of the scope, including frames without a pose.
  final int denominator;
  final double? ratio;

  Map<String, Object?> toJson() => {
    'numerator': numerator,
    'denominator': denominator,
    'ratio': ratio,
  };
}

class MetricSeries {
  const MetricSeries({
    required this.metricId,
    required this.method,
    required this.methodVersion,
    required this.values,
  });

  final String metricId;
  final String method;
  final int methodVersion;

  /// One per frame of the PoseSequence; null where the landmarks are not usable.
  final List<double?> values;

  Map<String, Object?> toJson() => {
    'metric_id': metricId,
    'unit': 'deg',
    'method': method,
    'method_version': methodVersion,
    'values': values,
  };
}

/// One value of one metric in one scope. `at_mark` is the angle of the frame that the user chose and
/// does not say that a ball was struck there: readers use the gated result (reliability.dart), which
/// refuses it when [ContactMark.motionCheck] is not [markSupported].
class MetricObservation {
  const MetricObservation({
    required this.metricId,
    required this.clipId,
    required this.phaseId,
    required this.statistic,
    required this.value,
    required this.method,
    required this.methodVersion,
    required this.startPtsMs,
    required this.endPtsMs,
    required this.coverage,
    required this.minVisibility,
    required this.validity,
    required this.uncertaintyReason,
  });

  final String metricId;
  final String clipId;

  /// Null means the whole clip.
  final PhaseId? phaseId;

  /// 'median' or 'at_mark'.
  final String statistic;
  final double? value;
  final String method;
  final int methodVersion;
  final int? startPtsMs;
  final int? endPtsMs;
  final Coverage coverage;

  /// Lowest model visibility of the landmarks used; not a calibrated confidence.
  final double? minVisibility;
  final String validity;
  final String? uncertaintyReason;

  /// The same observation judged unreliable: unknown with [reason], its evidence kept.
  MetricObservation refused(String reason) => MetricObservation(
    metricId: metricId,
    clipId: clipId,
    phaseId: phaseId,
    statistic: statistic,
    value: null,
    method: method,
    methodVersion: methodVersion,
    startPtsMs: startPtsMs,
    endPtsMs: endPtsMs,
    coverage: coverage,
    minVisibility: minVisibility,
    validity: unknown,
    uncertaintyReason: reason,
  );

  Map<String, Object?> toJson() => {
    'metric_id': metricId,
    'clip_id': clipId,
    'phase_id': phaseId?.wireName,
    'statistic': statistic,
    'value': value,
    'unit': 'deg',
    'method': method,
    'method_version': methodVersion,
    'source': 'pose_landmarks_2d',
    'start_pts_ms': startPtsMs,
    'end_pts_ms': endPtsMs,
    'coverage': coverage.toJson(),
    'min_visibility': minVisibility,
    'validity': validity,
    'uncertainty_reason': uncertaintyReason,
  };
}

class PhaseInterval {
  const PhaseInterval({
    required this.phaseId,
    required this.clipId,
    required this.status,
    required this.startPtsMs,
    required this.endPtsMs,
    required this.startEvent,
    required this.endEvent,
    required this.method,
    required this.methodVersion,
    required this.validity,
    required this.coverage,
    required this.reason,
  });

  final PhaseId phaseId;
  final String clipId;

  /// 'observed' or 'unknown'.
  final String status;
  final int? startPtsMs;
  final int? endPtsMs;
  final String? startEvent;
  final String? endEvent;
  final String method;
  final int methodVersion;
  final String validity;
  final Coverage? coverage;
  final String? reason;

  bool get observed => status == 'observed';

  Map<String, Object?> toJson() => {
    'phase_id': phaseId.wireName,
    'clip_id': clipId,
    'status': status,
    'start_pts_ms': startPtsMs,
    'end_pts_ms': endPtsMs,
    'start_event': startEvent,
    'end_event': endEvent,
    'method': method,
    'method_version': methodVersion,
    'validity': validity,
    'coverage': coverage?.toJson(),
    'reason': reason,
  };
}

/// The frame that the user chose as the contact, kept as given.
class ContactMark {
  const ContactMark(this.ptsMs, {this.motionCheck, this.motionReason});

  /// The user's mark; ARTY does not detect the ball.
  final int? ptsMs;

  /// [markSupported] or [markNotSupported]: whether the movement around the mark looks like a kick,
  /// not whether a ball was seen to be struck. Null without a mark, or when nobody checked.
  final String? motionCheck;

  /// Why the movement does not support the mark; null otherwise.
  final String? motionReason;

  Map<String, Object?> toJson() => {
    'status': ptsMs == null ? unknown : 'user_marked',
    'pts_ms': ptsMs,
    'motion_check': motionCheck,
    'motion_reason': motionReason,
  };
}

class KickingSide {
  const KickingSide({
    required this.dominantFoot,
    required this.side,
    required this.source,
    required this.imageSide,
    required this.reason,
  });

  /// The owner's answer for this clip, recorded as given; a reference clip never inherits the
  /// user's foot. It does not decide [side].
  final Side? dominantFoot;

  /// The leg whose motion is segmented (anatomical, as the model names it): the one that the
  /// movement shows to have kicked. Null, with a [reason], when it does not show one.
  final Side? side;
  final String? source;

  /// Side of the picture on which the kicking leg's hip appears; null when the hips overlap.
  final Side? imageSide;
  final String? reason;

  Map<String, Object?> toJson() => {
    'dominant_foot': dominantFoot?.name,
    'side': side?.name,
    'source': source,
    'image_side': imageSide?.name,
    'mirrored': 'not_detectable',
    'reason': reason,
  };
}

class ClipMotion {
  ClipMotion({
    required this.clipId,
    required this.kickingSide,
    required this.contact,
    required this.series,
    required this.observations,
    required this.phases,
  }) {
    // Observed phases run forward and never overlap (W10): a result cannot say otherwise.
    var previousEnd = 0;
    for (final phase in phases) {
      final start = phase.startPtsMs;
      final end = phase.endPtsMs;
      if (!phase.observed) {
        if (start != null || end != null) {
          throw StateError('an unknown phase has no boundary');
        }
        continue;
      }
      if (start == null || end == null || start < previousEnd || start >= end) {
        throw StateError(
          'observed phases must be ordered and must not overlap',
        );
      }
      previousEnd = end;
    }
  }

  final String clipId;
  final KickingSide kickingSide;
  final ContactMark contact;
  final List<MetricSeries> series;
  final List<MetricObservation> observations;
  final List<PhaseInterval> phases;

  ClipMotion withObservations(List<MetricObservation> replaced) => ClipMotion(
    clipId: clipId,
    kickingSide: kickingSide,
    contact: contact,
    series: series,
    observations: replaced,
    phases: phases,
  );

  Map<String, Object?> toJson() => {
    'clip_id': clipId,
    'kicking_side': kickingSide.toJson(),
    'contact': contact.toJson(),
    'series': [for (final s in series) s.toJson()],
    'observations': [for (final o in observations) o.toJson()],
    'phases': [for (final p in phases) p.toJson()],
  };
}
