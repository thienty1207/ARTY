/// The experimental S003 metrics: per-frame series and summaries per clip and per phase, with
/// their coverage. Same definitions as `backend/app/modules/motion/metrics.py`.
library;

import 'dart:math' as math;
import 'dart:typed_data';

import 'geometry.dart';
import 'motion_result.dart';
import 'numbers.dart';
import 'pose_landmarks.dart';
import 'pose_sequence.dart';

const angleMethod = 'angle_2d_display_pixels';
const leanMethod = 'trunk_lean_image_plane';

/// Version 1 of the trunk lean had the ordinary median as its summary, which is wrong where the
/// values lie on both sides of straight down (P14-20).
const metricMethodVersions = {angleMethod: 1, leanMethod: 2};
const noMedianDirection = 'no_unique_median_direction';
const minCoverage = 0.5;
const markToleranceMs = 50;
const trunkLean = 'trunk_lean_image_plane';
const trunkLandmarks = [
  'left_shoulder',
  'right_shoulder',
  'left_hip',
  'right_hip',
];

/// metric id -> (a, vertex, c), in the Python engine's order.
final angleMetrics = <String, (String, String, String)>{
  for (final side in const ['left', 'right'])
    for (final (joint, a, vertex, c) in const [
      ('knee', 'hip', 'knee', 'ankle'),
      ('hip', 'shoulder', 'hip', 'knee'),
      ('elbow', 'shoulder', 'elbow', 'wrist'),
    ])
      '${side}_${joint}_angle': ('${side}_$a', '${side}_$vertex', '${side}_$c'),
};

List<String> landmarksOf(String metricId) {
  if (metricId == trunkLean) return trunkLandmarks;
  final (a, vertex, c) = angleMetrics[metricId]!;
  return [a, vertex, c];
}

/// metric id -> degrees per frame (NaN where not measurable), in the Python engine's order.
Map<String, Float64List> metricArrays(Points points) {
  final frames = points.frames;
  final arrays = <String, Float64List>{};
  for (final entry in angleMetrics.entries) {
    final (aName, bName, cName) = entry.value;
    final a = landmarkIndex[aName]!;
    final b = landmarkIndex[bName]!;
    final c = landmarkIndex[cName]!;
    final values = Float64List(frames);
    for (var i = 0; i < frames; i++) {
      values[i] = angleAt(
        points.x(i, a),
        points.y(i, a),
        points.x(i, b),
        points.y(i, b),
        points.x(i, c),
        points.y(i, c),
      );
    }
    arrays[entry.key] = values;
  }
  final [ls, rs, lh, rh] = [for (final n in trunkLandmarks) landmarkIndex[n]!];
  final lean = Float64List(frames);
  for (var i = 0; i < frames; i++) {
    lean[i] = leanFromVertical(
      (points.x(i, lh) + points.x(i, rh)) / 2,
      (points.y(i, lh) + points.y(i, rh)) / 2,
      (points.x(i, ls) + points.x(i, rs)) / 2,
      (points.y(i, ls) + points.y(i, rs)) / 2,
    );
  }
  arrays[trunkLean] = lean;
  return arrays;
}

String methodOf(String metricId) =>
    metricId == trunkLean ? leanMethod : angleMethod;

List<MetricSeries> metricSeries(Map<String, Float64List> arrays) => [
  for (final entry in arrays.entries)
    MetricSeries(
      metricId: entry.key,
      method: methodOf(entry.key),
      methodVersion: metricMethodVersions[methodOf(entry.key)]!,
      values: List.unmodifiable([for (final v in entry.value) metricNumber(v)]),
    ),
];

double? _lowestVisibility(
  PoseSequence sequence,
  String metricId,
  Iterable<int> frames,
) {
  final joints = [for (final n in landmarksOf(metricId)) landmarkIndex[n]!];
  double? lowest;
  for (final i in frames) {
    final rows = sequence.frames[i].landmarks;
    if (rows == null) continue;
    for (final j in joints) {
      final value = rows[j][3];
      if (value != null) {
        lowest = lowest == null ? value : math.min(lowest, value);
      }
    }
  }
  return lowest;
}

MetricObservation _observation(
  PoseSequence sequence,
  String metricId,
  Float64List values,
  List<int> scope,
  PhaseId? phaseId,
  int? start,
  int? end,
  String? refused,
) {
  final usable = [
    for (final i in scope)
      if (values[i].isFinite) i,
  ];
  final total = scope.length;
  final ratio = total == 0 ? null : roundHalfEven(usable.length / total, 4);
  double? value;
  String? reason;
  if (refused != null) {
    reason = refused;
  } else if (total == 0) {
    reason = 'no_frames';
  } else if (usable.isEmpty) {
    reason = 'landmarks_unusable';
  } else if (ratio != null && ratio < minCoverage) {
    reason = 'insufficient_coverage';
  } else {
    final measuredValues = [for (final i in usable) values[i]];
    if (methodOf(metricId) == leanMethod) {
      value = medianDirection(measuredValues);
      if (value == null) reason = noMedianDirection;
    } else {
      value = metricNumber(median(measuredValues));
    }
  }
  return MetricObservation(
    metricId: metricId,
    clipId: sequence.clipId,
    phaseId: phaseId,
    statistic: 'median',
    value: value,
    method: methodOf(metricId),
    methodVersion: metricMethodVersions[methodOf(metricId)]!,
    startPtsMs: start,
    endPtsMs: end,
    coverage: Coverage(usable.length, total, ratio),
    minVisibility: refused != null
        ? null
        : _lowestVisibility(sequence, metricId, usable),
    validity: value != null ? measured : unknown,
    uncertaintyReason: reason,
  );
}

/// The frames whose time lies in [start, end].
List<int> framesBetween(PoseSequence sequence, int start, int end) => [
  for (var i = 0; i < sequence.frames.length; i++)
    if (sequence.frames[i].ptsMs case final t? when start <= t && t <= end) i,
];

/// One summary per metric for the clip and for each observed phase; one value at a mark.
/// [refused] (the clip cannot be read as one person) leaves every value unknown.
List<MetricObservation> observationsOf(
  PoseSequence sequence,
  Map<String, Float64List> arrays,
  List<PhaseInterval> phases,
  int? contactPtsMs, [
  String? refused,
]) {
  final everything = [for (var i = 0; i < sequence.frames.length; i++) i];
  final scopes = <(PhaseId?, List<int>, int?, int?)>[
    (null, everything, 0, sequence.durationMs),
    for (final phase in phases)
      if (phase.observed)
        (
          phase.phaseId,
          framesBetween(sequence, phase.startPtsMs!, phase.endPtsMs!),
          phase.startPtsMs,
          phase.endPtsMs,
        ),
  ];
  return [
    for (final (phaseId, scope, start, end) in scopes)
      for (final entry in arrays.entries)
        _observation(
          sequence,
          entry.key,
          entry.value,
          scope,
          phaseId,
          start,
          end,
          refused,
        ),
    if (contactPtsMs != null)
      ..._atMark(sequence, arrays, contactPtsMs, refused),
  ];
}

List<MetricObservation> _atMark(
  PoseSequence sequence,
  Map<String, Float64List> arrays,
  int mark,
  String? refused,
) {
  int? nearest;
  int? distance;
  for (var i = 0; i < sequence.frames.length; i++) {
    final t = sequence.frames[i].ptsMs;
    if (t == null) continue;
    final d = (t - mark).abs();
    if (distance == null || d < distance) {
      distance = d;
      nearest = i;
    }
  }
  if (distance != null && distance > markToleranceMs) nearest = null;
  return [
    for (final entry in arrays.entries)
      () {
        final value = nearest == null || refused != null
            ? null
            : metricNumber(entry.value[nearest]);
        final reason =
            refused ??
            (nearest == null
                ? 'no_frame_near_mark'
                : value == null
                ? 'landmarks_unusable'
                : null);
        final at = nearest == null ? null : sequence.frames[nearest].ptsMs;
        return MetricObservation(
          metricId: entry.key,
          clipId: sequence.clipId,
          phaseId: null,
          statistic: 'at_mark',
          value: value,
          method: methodOf(entry.key),
          methodVersion: metricMethodVersions[methodOf(entry.key)]!,
          startPtsMs: at,
          endPtsMs: at,
          coverage: Coverage(
            value != null ? 1 : 0,
            nearest != null ? 1 : 0,
            nearest == null ? null : (value != null ? 1.0 : 0.0),
          ),
          minVisibility: _lowestVisibility(sequence, entry.key, [
            if (nearest != null && refused == null) nearest,
          ]),
          validity: value != null ? measured : unknown,
          uncertaintyReason: reason,
        );
      }(),
  ];
}
