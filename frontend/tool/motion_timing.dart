// Stage timings of the Dart motion engine on synthetic kicks: used by tool/motion_benchmark.dart
// (host JIT and AOT) and integration_test/motion_engine_benchmark_test.dart (device AOT).
import 'dart:convert';
import 'dart:math' as math;

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/geometry.dart';
import 'package:arty/features/motion/domain/metrics.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/phases.dart';
import 'package:arty/features/motion/domain/pose_landmarks.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/reliability.dart';

const _minVisibility = 0.5;

double _smooth(double t, double start, double end) {
  final u = math.min(1.0, math.max(0.0, (t - start) / (end - start)));
  return (1 - math.cos(math.pi * u)) / 2;
}

/// The right-footed synthetic kick of backend/tests/support/pose_synthetic.py (then held).
List<List<double>> _kickLandmarks(double seconds) {
  final t = math.min(seconds, 1.9);
  final hipX = 200 + 300 * math.min(t, 1.0) + 100 * _smooth(t, 1.0, 1.6);
  final stride = t < 1.0 ? 8 * math.sin(2 * math.pi * 1.5 * t) : 0.0;
  final thigh = stride - 30 * _smooth(t, 1.0, 1.4) + 120 * _smooth(t, 1.4, 1.9);
  final knee = 175 - 105 * _smooth(t, 1.05, 1.4) + 100 * _smooth(t, 1.4, 1.7);
  final rows = List.generate(landmarkCount, (_) => [0.5, 0.5, 0.0, 0.1, 0.99]);
  void put(String name, double x, double y) =>
      rows[landmarkIndex[name]!] = [x / 1280, y / 720, 0.0, 0.99, 0.99];
  for (final (side, thighDeg, kneeDeg, offset) in [
    ('right', thigh, knee, 4.0),
    ('left', 0.0, 176.0, -4.0),
  ]) {
    final x = hipX + offset;
    const y = 400.0;
    final a = thighDeg * math.pi / 180;
    final kx = x + 110 * math.sin(a);
    final ky = y + 110 * math.cos(a);
    final s = (thighDeg - (180 - kneeDeg)) * math.pi / 180;
    put('${side}_hip', x, y);
    put('${side}_knee', kx, ky);
    put('${side}_ankle', kx + 100 * math.sin(s), ky + 100 * math.cos(s));
    put('${side}_shoulder', x, y - 150);
    put('${side}_elbow', x + 20, y - 150 + 70);
    put('${side}_wrist', x + 60, y - 150 + 100);
  }
  return rows;
}

/// A PoseSequence document of [seconds] at [fps].
Map<String, Object?> syntheticClip(
  int seconds,
  int fps, {
  String role = 'single',
}) {
  final total = seconds * fps;
  // Landmarks the kick does not place keep a visibility of 0.1, below the limit.
  final hidden = [
    for (final (i, row) in _kickLandmarks(0).indexed)
      if (row[3] < _minVisibility) i,
  ];
  final frames = [
    for (var i = 0; i < total; i++)
      {
        'index': i,
        'source_pts_ms': (i * 1000 / fps).round(),
        'pts_ms': (i * 1000 / fps).round(),
        'status': 'pose',
        'poses_detected': 1,
        'landmarks': _kickLandmarks(i / fps),
        'unusable': {'low_visibility': hidden},
      },
  ];
  return {
    'schema_version': 1,
    'clip_id': 'clip-$role',
    'role': role,
    'source': 'fake',
    'model': {
      for (final k in [
        'model_id',
        'variant',
        'version',
        'sha256',
        'runtime',
        'runtime_version',
      ])
        k: 'synthetic',
    },
    'decoder': {
      'name': 'synthetic',
      'version': '0',
      'codec': null,
      'rotation_degrees': 0,
      'coded_width': 1280,
      'coded_height': 720,
    },
    'thresholds': {
      'version': 1,
      'min_visibility': _minVisibility,
      'min_presence': 0.5,
      'edge_margin': 0.02,
      'source': 'synthetic',
    },
    'coordinate_space': 'display_normalized',
    'landmark_set': 'mediapipe_pose_33',
    'num_poses': 2,
    'display_width': 1280,
    'display_height': 720,
    'start_source_pts_ms': 0,
    'duration_ms': ((total - 1) * 1000 / fps).round(),
    'frames': frames,
    'coverage': {
      'frames_decoded': total,
      'frames_analyzed': total,
      'frames_with_one_pose': total,
      'frames_no_pose': 0,
      'frames_multiple_people': 0,
      'frames_without_usable_timestamp': 0,
      'sampling': 'all_frames',
      'pose_ratio': 1.0,
    },
  };
}

double _ms(void Function() work) {
  final watch = Stopwatch()..start();
  work();
  watch.stop();
  return watch.elapsedMicroseconds / 1000;
}

double _middle(List<double> values) {
  final sorted = [...values]..sort();
  return (sorted[sorted.length ~/ 2] * 1000).round() / 1000;
}

/// Median milliseconds per stage over [repeats]; [rss] gives the resident bytes, if it can.
Future<Map<String, Object?>> timeMotionEngine({
  int repeats = 5,
  int Function()? rss,
}) async {
  final clips = <Map<String, Object?>>[];
  for (final (seconds, fps) in const [
    (3, 30),
    (12, 30),
    (30, 30),
    (60, 30),
    (12, 60),
  ]) {
    final text = jsonEncode(syntheticClip(seconds, fps));
    final stages = <String, List<double>>{};
    void time(String stage, void Function() work) =>
        stages.putIfAbsent(stage, () => []).add(_ms(work));
    final before = rss?.call();
    var observed = <String>[];
    for (var r = 0; r < repeats; r++) {
      late Object? document;
      late PoseSequence pose;
      time('parse', () => document = jsonDecode(text));
      time('validate', () => pose = PoseSequence.fromJson(document));
      late Points points;
      time('conversion', () => points = pixelPoints(pose));
      late Map<String, dynamic> arrays;
      time('metrics', () {
        final made = metricArrays(points);
        metricSeries(made);
        arrays = made;
      });
      const config = PhaseConfig(guessWithoutMark: true);
      late List<PhaseInterval> phases;
      time('phases', () {
        final moves = kinematics(pose, points, config);
        final side = kickingSide(moves, points, Side.right, config);
        phases = segment(pose, side, moves, null, config);
      });
      time(
        'observations',
        () => observationsOf(pose, arrays.cast(), phases, null),
      );
      late ClipMotion motion;
      time(
        'analyze_total',
        () => motion = analyzeClip(
          pose,
          dominantFoot: Side.right,
          config: config,
        ),
      );
      time('reliability', () => assess(pose, motion, config: config));
      time('serialize', () => jsonEncode(poseMotionDocument([(pose, motion)])));
      observed = [
        for (final p in motion.phases)
          if (p.observed) p.phaseId.wireName,
      ];
    }
    clips.add({
      'seconds': seconds,
      'fps': fps,
      'frames': seconds * fps,
      'input_kib': text.length ~/ 1024,
      'phases_observed': observed,
      'ms': {for (final e in stages.entries) e.key: _middle(e.value)},
      if (rss != null)
        'rss_grown_mib': ((rss() - before!) / 1048576 * 10).round() / 10,
    });
  }
  // Two clips of one session, then the cost of running the work in another isolate.
  final personal = PoseSequence.fromJson(
    syntheticClip(12, 30, role: 'personal'),
  );
  final reference = PoseSequence.fromJson(
    syntheticClip(3, 30, role: 'reference'),
  );
  final session = [
    for (var r = 0; r < repeats; r++)
      _ms(
        () => analyzeSession(
          personal: personal,
          reference: reference,
          dominantFoot: Side.right,
        ),
      ),
  ];
  final isolate = <double>[];
  for (var r = 0; r < repeats; r++) {
    final watch = Stopwatch()..start();
    final job = await startMotionAnalysis([
      ClipRequest(personal, dominantFoot: Side.right),
      ClipRequest(reference),
    ]);
    await job.result;
    isolate.add(watch.elapsedMicroseconds / 1000);
    await job.exited;
  }
  return {
    'repeats': repeats,
    'clips': clips,
    'session_12s_plus_3s_ms': _middle(session),
    'session_in_isolate_ms': _middle(isolate),
  };
}
