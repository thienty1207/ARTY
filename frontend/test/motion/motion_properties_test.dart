// Properties of the motion engine over the shared synthetic and recorded pose cases, the same
// ones backend/tests/unit/test_motion_properties.py checks for Python (S003-T01, S003-T02).
// They say what must hold between two runs, never what one run must give. Fixed seeds: a failure
// names its case and seed. Dart writes the motion document and does not read it, so the order of
// observations in that document is a property of the Python reader only.
import 'dart:convert';
import 'dart:math';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/geometry.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/phases.dart' show PhaseConfig;
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

/// MediaPipe Pose 33: the left and right landmarks that change names in a mirrored picture.
const _pairs = [
  [1, 4], [2, 5], [3, 6], [7, 8], [9, 10], [11, 12], [13, 14], [15, 16], //
  [17, 18], [19, 20], [21, 22], [23, 24], [25, 26], [27, 28], [29, 30],
  [31, 32],
];

/// metric -> (a, vertex, c)
const _angles = {
  'left_knee_angle': [23, 25, 27],
  'right_knee_angle': [24, 26, 28],
  'left_hip_angle': [11, 23, 25],
  'right_hip_angle': [12, 24, 26],
  'left_elbow_angle': [11, 13, 15],
  'right_elbow_angle': [12, 14, 16],
};
const _trunk = [11, 12, 23, 24];
const _lean = 'trunk_lean_image_plane';

typedef Doc = Map<String, Object?>;

Doc _copy(Object? document) => jsonDecode(jsonEncode(document)) as Doc;

List<Doc> _frames(Doc document) =>
    (document['frames']! as List<Object?>).cast<Doc>();

List<List<Object?>>? _rows(Doc frame) =>
    (frame['landmarks'] as List<Object?>?)?.cast<List<Object?>>();

Map<String, List<int>> _unusable(Doc frame) => {
  for (final entry
      in ((frame['unusable'] as Map<String, Object?>?) ?? const {}).entries)
    entry.key: (entry.value! as List<Object?>).cast<int>().toList(),
};

Set<int> _flagged(Doc frame) => {
  for (final list in _unusable(frame).values) ...list,
};

bool _usable(Doc frame, int joint) =>
    _rows(frame) != null &&
    !_flagged(frame).contains(joint) &&
    !_rows(frame)![joint].contains(null);

/// Five decimals of a normalised point, as the contract keeps them.
double _kept(double value) => (value * 100000).roundToDouble() / 100000;

/// The same pixels shifted and uniformly scaled, in a frame of another size and shape.
Doc _moved(Random random, Doc source) {
  final document = _copy(source);
  final width = document['display_width']! as int;
  final height = document['display_height']! as int;
  final xs = <double>[0];
  final ys = <double>[0];
  for (final frame in _frames(document)) {
    for (var j = 0; j < 33; j++) {
      if (!_usable(frame, j)) continue;
      xs.add((_rows(frame)![j][0]! as num) * width.toDouble());
      ys.add((_rows(frame)![j][1]! as num) * height.toDouble());
    }
  }
  final scale = 1 + random.nextDouble();
  // Room for the edge margin on both sides of every usable point.
  final newWidth = (2 * xs.reduce(max) * scale).ceil() + 400;
  final newHeight = (2 * ys.reduce(max) * scale).ceil() + 400;
  final dx = 100 + random.nextDouble() * (newWidth / 2);
  final dy = 100 + random.nextDouble() * (newHeight / 2);
  for (final frame in _frames(document)) {
    final rows = _rows(frame);
    if (rows == null) continue;
    final outside = _unusable(frame)['out_of_frame'] ?? const [];
    for (var j = 0; j < rows.length; j++) {
      if (outside.contains(j) || rows[j][0] == null || rows[j][1] == null) {
        continue; // stays where it was: outside the picture, or not a number
      }
      if (!_usable(frame, j)) continue;
      rows[j][0] = _kept(
        ((rows[j][0]! as num) * width * scale + dx) / newWidth,
      );
      rows[j][1] = _kept(
        ((rows[j][1]! as num) * height * scale + dy) / newHeight,
      );
    }
  }
  document['display_width'] = newWidth;
  document['display_height'] = newHeight;
  return document;
}

/// The picture flipped left to right: the model then names each side by the other name.
Doc _mirrored(Doc source) {
  final document = _copy(source);
  int other(int joint) {
    for (final pair in _pairs) {
      if (pair[0] == joint) return pair[1];
      if (pair[1] == joint) return pair[0];
    }
    return joint;
  }

  for (final frame in _frames(document)) {
    final rows = _rows(frame);
    if (rows == null) continue;
    frame['landmarks'] = [
      for (var j = 0; j < rows.length; j++)
        [
          if (rows[other(j)][0] case final num x)
            _kept(1 - x.toDouble())
          else
            null,
          ...rows[other(j)].skip(1),
        ],
    ];
    if (frame['unusable'] != null) {
      frame['unusable'] = {
        for (final entry in _unusable(frame).entries)
          entry.key: entry.value.map(other).toList()..sort(),
      };
    }
  }
  return document;
}

/// The same clip with more landmarks hidden and some frames without a pose.
Doc _less(Random random, Doc source) {
  final document = _copy(source);
  final share = [0.05, 0.3, 0.8, 1.0][random.nextInt(4)];
  for (final frame in _frames(document)) {
    final rows = _rows(frame);
    if (rows == null) continue;
    if (frame['status'] == 'pose' && random.nextDouble() < share / 4) {
      frame
        ..['status'] = 'no_pose'
        ..['poses_detected'] = 0
        ..['landmarks'] = null
        ..['unusable'] = null;
      continue;
    }
    final unusable = _unusable(frame);
    final flagged = _flagged(frame);
    for (var j = 0; j < rows.length; j++) {
      if (flagged.contains(j) || rows[j].contains(null)) continue;
      if (random.nextDouble() >= share) continue;
      rows[j][3] = 0.1;
      (unusable['low_visibility'] ??= []).add(j);
    }
    frame['unusable'] = unusable.isEmpty ? null : unusable;
  }
  final frames = _frames(document);
  int count(String status) => frames.where((f) => f['status'] == status).length;
  final one = count('pose');
  (document['coverage']! as Doc)
    ..['frames_with_one_pose'] = one
    ..['frames_no_pose'] = count('no_pose')
    ..['pose_ratio'] = frames.isEmpty
        ? null
        : (one / frames.length * 10000).roundToDouble() / 10000;
  return document;
}

/// The two sides 40 px apart, as for a person who faces the camera.
Doc _facing(Doc source) {
  final document = _copy(source);
  final width = document['display_width']! as int;
  for (final frame in _frames(document)) {
    for (var j = 11; j < 33; j++) {
      if (!_usable(frame, j)) continue;
      final row = _rows(frame)![j];
      final x = (row[0]! as num) + (j.isEven ? -20 : 20) / width;
      if (x > 0 && x < 1) row[0] = _kept(x.toDouble());
    }
  }
  return document;
}

String _swapped(String name) => name.startsWith('left')
    ? name.replaceFirst('left', 'right')
    : name.replaceFirst('right', 'left');

Side? _otherSide(Side? side) => switch (side) {
  null => null,
  Side.left => Side.right,
  Side.right => Side.left,
};

Map<String, List<double?>> _series(ClipMotion motion) => {
  for (final s in motion.series) s.metricId: s.values,
};

void _expectClose(List<double?> actual, List<double?> expected, String why) {
  expect(actual.length, expected.length, reason: why);
  for (var i = 0; i < actual.length; i++) {
    final a = actual[i];
    final e = expected[i];
    if (a == null || e == null) {
      expect(a, e, reason: '$why at frame $i');
    } else {
      expect(a, closeTo(e, angleTolerance), reason: '$why at frame $i');
    }
  }
}

List<Object?> _phases(ClipMotion motion) => [
  for (final p in motion.phases) p.toJson(),
];

String _text(ClipMotion motion) => jsonEncode(motion.toJson());

void main() {
  final cases = casesOf(loadMotionCases(), 'cases');
  final poses = {for (final c in cases) c['name']! as String: _copy(c['pose'])};
  final feet = {
    for (final c in cases)
      c['name']! as String: switch (c['dominant_foot']) {
        'left' => Side.left,
        'right' => Side.right,
        _ => null,
      },
  };
  // Without a mark the engine gives no phases; the guess keeps something to compare.
  const guess = PhaseConfig(guessWithoutMark: true);
  ClipMotion analyze(Doc document, {Side? foot, int? mark}) => analyzeClip(
    PoseSequence.fromJson(document),
    dominantFoot: foot,
    contactPtsMs: mark,
    config: guess,
  );
  Doc pick(Random random) =>
      poses.values.elementAt(random.nextInt(poses.length));

  test('the shared cases give these properties something to hold on to', () {
    final observed = poses.values
        .where(
          (p) =>
              analyze(p).phases
                  .any((phase) => phase.toJson()['status'] == 'observed'),
        )
        .length;
    expect(observed, greaterThan(10));
    expect(
      poses.values.where(
        (p) => analyze(_facing(p)).kickingSide.imageSide != null,
      ),
      isNotEmpty,
    );
  });

  test('shift and uniform scale change no angle and no phase', () {
    var seed = 0;
    for (final entry in poses.entries) {
      final why = '${entry.key}, seed $seed';
      final one = analyze(entry.value, foot: feet[entry.key]);
      final other = analyze(
        _moved(Random(seed++), entry.value),
        foot: feet[entry.key],
      );
      for (final s in _series(one).entries) {
        _expectClose(_series(other)[s.key]!, s.value, '$why ${s.key}');
      }
      // Built to stand exactly on a speed limit: once moved, the last digit of a double (and the
      // five decimals of the points) decides on which side of it they fall.
      if (entry.key.startsWith('exactly_')) continue;
      expect(_phases(other), _phases(one), reason: why);
      expect(other.kickingSide.toJson(), one.kickingSide.toJson(), reason: why);
    }
  });

  test('display pixels and normalised points go there and back', () {
    final template = poses.values.first;
    for (var seed = 0; seed < 30; seed++) {
      final random = Random(seed);
      final document = _copy(template);
      final width = 100 + random.nextInt(3900);
      final height = 100 + random.nextInt(3900);
      document['display_width'] = width;
      document['display_height'] = height;
      for (final frame in _frames(document)) {
        final rows = _rows(frame)!;
        final outside = <int>[];
        for (var j = 0; j < rows.length; j++) {
          rows[j][0] = _kept(random.nextDouble() * 1.4 - 0.2);
          rows[j][1] = _kept(random.nextDouble() * 1.4 - 0.2);
          rows[j][3] = 0.99;
          rows[j][4] = 0.99;
          final x = rows[j][0]! as double;
          final y = rows[j][1]! as double;
          if (x < -0.02 || x > 1.02 || y < -0.02 || y > 1.02) outside.add(j);
        }
        frame['unusable'] = outside.isEmpty ? null : {'out_of_frame': outside};
      }
      final points = pixelPoints(PoseSequence.fromJson(document));
      for (var f = 0; f < points.frames; f++) {
        final frame = _frames(document)[f];
        for (var j = 0; j < 33; j++) {
          if (_usable(frame, j)) {
            expect(
              points.x(f, j) / width,
              closeTo(_rows(frame)![j][0]! as num, 1e-12),
            );
            expect(
              points.y(f, j) / height,
              closeTo(_rows(frame)![j][1]! as num, 1e-12),
            );
          } else {
            expect(points.x(f, j), isNaN, reason: 'seed $seed, $f/$j');
            expect(points.y(f, j), isNaN, reason: 'seed $seed, $f/$j');
          }
        }
      }
    }
  });

  test('mirroring swaps left and right and nothing else', () {
    for (final entry in [
      ...poses.entries,
      for (final p in poses.entries) MapEntry(p.key, _facing(p.value)),
    ]) {
      final foot = feet[entry.key];
      final one = analyze(entry.value, foot: foot);
      final other = analyze(_mirrored(entry.value), foot: _otherSide(foot));
      for (final s in _series(one).entries) {
        final expected = s.key == _lean
            // + leans to the right of the picture
            ? [for (final v in s.value) v == null ? null : -v]
            : s.value;
        _expectClose(
          _series(other)[s.key == _lean ? _lean : _swapped(s.key)]!,
          expected,
          '${entry.key} ${s.key}',
        );
      }
      expect(_phases(other), _phases(one), reason: entry.key);
      final side = one.kickingSide;
      final flipped = other.kickingSide;
      expect(flipped.side, _otherSide(side.side), reason: entry.key);
      expect(flipped.imageSide, _otherSide(side.imageSide), reason: entry.key);
      expect((flipped.source, flipped.reason), (side.source, side.reason));
    }
  });

  test('points without a direction give null, never a number', () {
    for (var seed = 0; seed < 30; seed++) {
      final random = Random(seed);
      final document = _copy(poses['right_kick_30fps']);
      final none = <Set<String>>[];
      for (final frame in _frames(document)) {
        final rows = _rows(frame);
        if (rows != null) {
          void put(int to, int from) {
            if (!_usable(frame, to) || !_usable(frame, from)) return;
            rows[to][0] = rows[from][0];
            rows[to][1] = rows[from][1];
          }

          for (final points in _angles.values) {
            if (random.nextDouble() < 0.25) {
              put(points[random.nextBool() ? 0 : 2], points[1]);
            }
          }
          if (random.nextDouble() < 0.25) {
            put(11, 23);
            put(12, 24);
          }
        }
        (num, num) at(int j) => (rows![j][0]! as num, rows[j][1]! as num);
        final gone = <String>{
          for (final a in _angles.entries)
            if (!a.value.every((j) => _usable(frame, j)) ||
                at(a.value[0]) == at(a.value[1]) ||
                at(a.value[2]) == at(a.value[1]))
              a.key,
        };
        if (!_trunk.every((j) => _usable(frame, j)) ||
            (at(11).$1 + at(12).$1 == at(23).$1 + at(24).$1 &&
                at(11).$2 + at(12).$2 == at(23).$2 + at(24).$2)) {
          gone.add(_lean);
        }
        none.add(gone);
      }
      final motion = analyze(document, foot: Side.right, mark: 0);
      for (final s in _series(motion).entries) {
        expect(
          [for (final v in s.value) v == null],
          [for (final gone in none) gone.contains(s.key)],
          reason: 'seed $seed ${s.key}',
        );
      }
      for (final o in motion.observations) {
        final json = o.toJson();
        expect(json['value'] == null, json['validity'] == 'unknown');
        if (json['statistic'] == 'at_mark') {
          expect(
            json['value'] == null,
            none.first.contains(json['metric_id']),
            reason: 'seed $seed ${json['metric_id']}',
          );
        }
      }
    }
  });

  test('removing evidence never raises coverage', () {
    var seed = 0;
    for (final entry in poses.entries) {
      final random = Random(seed++);
      var fuller = entry.value;
      final mark = PoseSequence.fromJson(fuller).durationMs ~/ 2;
      for (var round = 0; round < 3; round++) {
        final thinner = _less(random, fuller);
        final why = '${entry.key}, seed ${seed - 1}, round $round';
        final before = analyze(fuller, foot: feet[entry.key], mark: mark);
        final after = analyze(thinner, foot: feet[entry.key], mark: mark);
        for (final s in _series(before).entries) {
          final values = _series(after)[s.key]!;
          for (var i = 0; i < values.length; i++) {
            if (values[i] != null) {
              expect(values[i], s.value[i], reason: '$why ${s.key} frame $i');
            }
          }
        }
        final later = {
          for (final o in after.observations.map((o) => o.toJson()))
            (o['metric_id'], o['phase_id'], o['statistic']): o,
        };
        for (final o in before.observations.map((o) => o.toJson())) {
          // Less evidence may move a phase: its frames are then other frames.
          if (o['phase_id'] != null) continue;
          final key = (o['metric_id'], o['phase_id'], o['statistic']);
          final was = o['coverage']! as Doc;
          final now = later[key]!['coverage']! as Doc;
          expect(
            now['numerator']! as int,
            lessThanOrEqualTo(was['numerator']! as int),
            reason: '$why $key',
          );
          if (o['statistic'] == 'median') {
            expect(now['denominator'], was['denominator'], reason: '$why $key');
            if (was['ratio'] != null) {
              expect(
                now['ratio']! as num,
                lessThanOrEqualTo(was['ratio']! as num),
                reason: '$why $key',
              );
            }
          }
        }
        fuller = thinner;
      }
    }
  });

  test('clip B never changes the result of clip A', () {
    Doc as(Doc document, String role) => _copy(document)
      ..['role'] = role
      ..['clip_id'] = 'clip-$role';
    final random = Random(1);
    for (var round = 0; round < 6; round++) {
      final first = as(pick(random), 'personal');
      final second = as(pick(random), 'reference');
      final aloneFirst = _text(analyze(first, foot: Side.left));
      final aloneSecond = _text(analyze(second));
      for (var other = 0; other < 4; other++) {
        final with_ = analyzeSession(
          personal: PoseSequence.fromJson(first),
          reference: PoseSequence.fromJson(as(pick(random), 'reference')),
          dominantFoot: Side.left,
          config: guess,
        );
        expect(_text(with_[0]), aloneFirst, reason: 'round $round/$other');
        final after = analyzeSession(
          personal: PoseSequence.fromJson(as(pick(random), 'personal')),
          reference: PoseSequence.fromJson(second),
          dominantFoot: Side.left,
          config: guess,
        );
        expect(_text(after[1]), aloneSecond, reason: 'round $round/$other');
      }
    }
  });

  test('after cancel or error the next clip gets its own result', () {
    final random = Random(2);
    for (var round = 0; round < 40; round++) {
      final broken = PoseSequence.fromJson(pick(random));
      final next = pick(random);
      final clean = _text(analyze(next));
      final cancellation = MotionCancellation();
      final at = 1 + random.nextInt(5);
      var steps = 0;
      expect(
        () => analyzeClip(
          broken,
          dominantFoot: Side.left,
          cancellation: cancellation,
          onStep: (_) {
            if (++steps == at) cancellation.cancel();
          },
        ),
        throwsA(isA<MotionCancelled>()),
      );
      expect(_text(analyze(next)), clean, reason: 'round $round, cancel');
      expect(
        () => analyzeClip(broken, contactPtsMs: broken.durationMs + 1),
        throwsA(isA<MotionInputException>()),
      );
      expect(_text(analyze(next)), clean, reason: 'round $round, error');
    }
  });

  test('frames in any other order are refused', () {
    for (var seed = 0; seed < 20; seed++) {
      final random = Random(seed);
      final document = _copy(poses['right_kick_30fps']);
      final frames = document['frames']! as List<Object?>;
      final first = random.nextInt(frames.length);
      final second =
          (first + 1 + random.nextInt(frames.length - 1)) % frames.length;
      final held = frames[first];
      frames[first] = frames[second];
      frames[second] = held;
      expect(
        () => PoseSequence.fromJson(document),
        throwsA(isA<PoseFormatException>()),
        reason: 'seed $seed: $first and $second',
      );
    }
  });

  test('the order of names and of unusable lists changes nothing', () {
    Object? reordered(Random random, Object? value) => switch (value) {
      final Map<String, Object?> map => <String, Object?>{
        for (final key in map.keys.toList()..shuffle(random))
          key: key == 'unusable' && map[key] != null
              ? <String, Object?>{
                  for (final e in (map[key]! as Map<String, Object?>).entries)
                    e.key: (e.value! as List<Object?>).toList()
                      ..shuffle(random),
                }
              : reordered(random, map[key]),
      },
      final List<Object?> list => <Object?>[
        for (final item in list) reordered(random, item),
      ],
      _ => value,
    };
    var seed = 0;
    for (final entry in poses.entries) {
      final shuffled = reordered(Random(seed++), entry.value)! as Doc;
      expect(
        _text(analyze(shuffled)),
        _text(analyze(entry.value)),
        reason: entry.key,
      );
    }
  });
}
