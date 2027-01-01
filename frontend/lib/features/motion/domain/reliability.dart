/// `arty.reliability` v1: experimental rules for which summary values the evidence supports,
/// the same as `backend/app/modules/motion/reliability.py`. Not part of the analysis: [assess]
/// judges, [gate] returns a copy with the unreliable values unknown. A kept value is not thereby
/// right; the signals only show thin or unsteady evidence. Version 1 also refuses the values at a
/// contact mark that the movement does not support, or that nobody checked (W37, ADR-034).
/// Everything that shows, compares or judges numbers reads the gated result.
library;

import 'dart:math' as math;
import 'dart:typed_data';

import 'geometry.dart';
import 'metrics.dart';
import 'motion_result.dart';
import 'numbers.dart';
import 'phases.dart';
import 'pose_sequence.dart';

const reliabilityRulesVersion = 'arty.reliability/1';
const _probes = 4;

/// The same fixed table of signs as the Python rules: the probe is reproducible without a
/// random generator.
const _signs =
    '0111010000001100011001001000110000010011100101011'
    '001101111111100101001100010001101010111111110011';

class ReliabilityRules {
  const ReliabilityRules({
    this.version = reliabilityRulesVersion,
    this.minUsableFrames = 3,
    this.maxGapMs = 150,
    this.spikeDegrees = 30.0,
    this.maxSpikeRatio = 0.1,
    this.maxVariabilityDegrees = 15.0,
    this.maxUntimedRatio = 0.1,
    this.probeOffsetTorso = 0.02,
    this.maxProbeShiftDegrees = 5.0,
  });

  final String version;
  final int minUsableFrames;
  final int maxGapMs;
  final double spikeDegrees;
  final double maxSpikeRatio;
  final double maxVariabilityDegrees;
  final double maxUntimedRatio;
  final double probeOffsetTorso;
  final double maxProbeShiftDegrees;
}

typedef ObservationKey = (String, PhaseId?, String);

ObservationKey observationKey(MetricObservation o) =>
    (o.metricId, o.phaseId, o.statistic);

class Verdict {
  const Verdict({
    required this.metricId,
    required this.phaseId,
    required this.statistic,
    required this.reasons,
    required this.usableFrames,
    required this.totalFrames,
    required this.longestGapMs,
    required this.spikes,
    required this.variabilityDegrees,
    required this.probeShiftDegrees,
  });

  final String metricId;
  final PhaseId? phaseId;
  final String statistic;

  /// Empty: the value is kept. Otherwise the first reason is the one reported.
  final List<String> reasons;
  final int usableFrames;
  final int totalFrames;
  final int? longestGapMs;
  final int spikes;
  final double? variabilityDegrees;

  /// Largest change under the nudges; null when a nudge makes the value unknown.
  final double? probeShiftDegrees;

  bool get reliable => reasons.isEmpty;

  Map<String, Object?> toJson() => {
    'metric_id': metricId,
    'phase_id': phaseId?.wireName,
    'statistic': statistic,
    'reasons': reasons,
    'usable_frames': usableFrames,
    'total_frames': totalFrames,
    'longest_gap_ms': longestGapMs,
    'spikes': spikes,
    'variability_degrees': variabilityDegrees,
    'probe_shift_degrees': probeShiftDegrees,
  };
}

Points _nudged(Points points, double shift, int pattern) {
  final moved = points.copy();
  double sign(int i) => _signs[i % _signs.length] == '1' ? 1.0 : -1.0;
  for (var f = 0; f < points.frames; f++) {
    for (var j = 0; j < 33; j++) {
      final at = f + 31 * j + 61 * pattern;
      moved.set(
        f,
        j,
        points.x(f, j) + shift * sign(at),
        points.y(f, j) + shift * sign(at + 11),
      );
    }
  }
  return moved;
}

/// How far each measured value moves when the clip is measured again with nudged landmarks:
/// null when a nudge makes it unknown. [onStep] is called between nudges.
Map<ObservationKey, double?> probe(
  PoseSequence sequence,
  ClipMotion motion,
  ReliabilityRules rules,
  PhaseConfig config, {
  void Function()? onStep,
}) {
  final values = {
    for (final o in motion.observations)
      if (o.value != null) observationKey(o): o.value!,
  };
  final points = pixelPoints(sequence);
  final torso = kinematics(sequence, points, config).torso;
  if (torso == null || rules.probeOffsetTorso <= 0) {
    return {for (final key in values.keys) key: 0.0};
  }
  final refused = inputProblem(sequence, config);
  final foot = motion.kickingSide.dominantFoot;
  final mark = motion.contact.ptsMs;
  final shifts = <ObservationKey, double?>{
    for (final key in values.keys) key: 0.0,
  };
  for (var pattern = 0; pattern < _probes; pattern++) {
    onStep?.call();
    final moved = _nudged(points, rules.probeOffsetTorso * torso, pattern);
    final moves = kinematics(sequence, moved, config);
    final side = kickingSide(moves, moved, foot, config, refused, mark);
    final phases = segment(sequence, side, moves, mark, config, refused);
    final again = {
      for (final o in observationsOf(
        sequence,
        metricArrays(moved),
        phases,
        mark,
        refused,
      ))
        observationKey(o): o.value,
    };
    for (final entry in values.entries) {
      final fresh = again[entry.key];
      final worst = shifts[entry.key];
      shifts[entry.key] = fresh == null || worst == null
          ? null
          : math.max(worst, turn(entry.value, fresh).abs());
    }
  }
  return shifts;
}

List<int> _scope(PoseSequence sequence, MetricObservation o) {
  if (o.statistic == 'median' && o.phaseId == null) {
    return [for (var i = 0; i < sequence.frames.length; i++) i];
  }
  return framesBetween(sequence, o.startPtsMs!, o.endPtsMs!);
}

/// One-frame excursions and the median |second difference| / 2 around the usable frames.
(int, double?) _roughness(
  List<double?> values,
  List<int> usable,
  double spikeDegrees,
) {
  var spikes = 0;
  final second = <double>[];
  for (final i in usable) {
    if (i <= 0 || i >= values.length - 1) continue;
    final before = values[i - 1];
    final value = values[i];
    final after = values[i + 1];
    if (before == null || value == null || after == null) continue;
    final back = turn(before, value);
    final ahead = turn(after, value);
    second.add((back + ahead).abs() / 2);
    if (math.min(back.abs(), ahead.abs()) > spikeDegrees && back * ahead > 0) {
      spikes++;
    }
  }
  return (spikes, second.isEmpty ? null : roundHalfEven(median(second), 3));
}

/// A verdict for every measured observation; unknown ones stay as the engine left them.
List<Verdict> assess(
  PoseSequence sequence,
  ClipMotion motion, {
  ReliabilityRules rules = const ReliabilityRules(),
  PhaseConfig config = const PhaseConfig(),
  void Function()? onStep,
}) {
  final series = {for (final s in motion.series) s.metricId: s.values};
  final shifts = probe(sequence, motion, rules, config, onStep: onStep);
  final coverage = sequence.coverage;
  final untimed =
      coverage.framesWithoutUsableTimestamp >
      rules.maxUntimedRatio * coverage.framesDecoded;
  final verdicts = <Verdict>[];
  for (final observation in motion.observations) {
    if (observation.validity != measured) continue;
    final scope = _scope(sequence, observation);
    final values = series[observation.metricId]!;
    final usable = [
      for (final i in scope)
        if (values[i] != null) i,
    ];
    final (spikes, variability) = _roughness(
      values,
      usable,
      rules.spikeDegrees,
    );
    int? gap;
    if (observation.phaseId != null) {
      // A one-frame statistic has no gap to speak of.
      final edges = Int32List.fromList([
        observation.startPtsMs!,
        for (final i in usable) ?sequence.frames[i].ptsMs,
        observation.endPtsMs!,
      ]);
      var widest = 0;
      for (var k = 1; k < edges.length; k++) {
        widest = math.max(widest, edges[k] - edges[k - 1]);
      }
      gap = widest;
    }
    final summary = observation.statistic == 'median';
    final short = observation.phaseId != null || !summary;
    final shift = shifts[observationKey(observation)];
    final jittery =
        variability != null && variability > rules.maxVariabilityDegrees;
    final contact = motion.contact;
    final reasons = [
      if (observation.statistic == 'at_mark' &&
          contact.motionCheck != markSupported)
        contact.motionReason ?? 'contact_not_checked',
      // In a short window a second person can swap the body being measured.
      if (short &&
          scope.any(
            (i) => sequence.frames[i].status == FrameStatus.multiplePeople,
          ))
        'multiple_people',
      if (untimed) 'invalid_timestamps',
      if (summary && usable.length < rules.minUsableFrames) 'too_few_frames',
      if (gap != null && gap > rules.maxGapMs) 'insufficient_temporal_coverage',
      if (spikes > rules.maxSpikeRatio * usable.length || (summary && jittery))
        'unstable_landmarks',
      if (shift == null)
        'unstable_phase'
      else if (shift > rules.maxProbeShiftDegrees)
        'unstable_value',
    ];
    verdicts.add(
      Verdict(
        metricId: observation.metricId,
        phaseId: observation.phaseId,
        statistic: observation.statistic,
        reasons: reasons,
        usableFrames: usable.length,
        totalFrames: scope.length,
        longestGapMs: gap,
        spikes: spikes,
        variabilityDegrees: variability,
        probeShiftDegrees: shift == null ? null : roundHalfEven(shift, 3),
      ),
    );
  }
  return verdicts;
}

/// [motion] with each value judged unreliable made unknown; the series are unchanged.
ClipMotion gate(ClipMotion motion, List<Verdict> verdicts) {
  final refused = {
    for (final v in verdicts)
      if (v.reasons.isNotEmpty)
        (v.metricId, v.phaseId, v.statistic): v.reasons.first,
  };
  return motion.withObservations([
    for (final o in motion.observations)
      switch (refused[observationKey(o)]) {
        null => o,
        final reason => o.refused(reason),
      },
  ]);
}
