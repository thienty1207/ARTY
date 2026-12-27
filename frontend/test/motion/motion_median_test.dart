// P14-20: the summary of the trunk lean is a direction on a circle, method version 2. The shared
// cases (tests/contract/motion_median_cases.v1.json) are worked out by hand; the Python engine runs
// them too (backend/tests/unit/test_motion_median.py).
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/numbers.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

const _lean = 'trunk_lean_image_plane';

Map<String, Object?> _load() => jsonDecode(
  File('../tests/contract/motion_median_cases.v1.json').readAsStringSync(),
) as Map<String, Object?>;

/// The rows of the trunk in the document that the engine writes.
List<Map<String, Object?>> _trunk(ClipMotion motion, String key) => [
  for (final row in casesOf(motion.toJson(), key))
    if (row['metric_id'] == _lean) row,
];

/// A clip with one frame per lean, 30 a second, made from a frame of [template] by moving its
/// shoulders round its hips; nobody is in the picture where the lean is null.
PoseSequence _leaning(Map<String, Object?> template, List<double?> leans) {
  final width = template['display_width']! as int;
  final height = template['display_height']! as int;
  final frame = casesOf(template, 'frames').first;
  final rows = (frame['landmarks']! as List<Object?>).cast<List<Object?>>();
  double middle(int axis) =>
      ((rows[23][axis]! as num) + (rows[24][axis]! as num)) / 2;
  List<List<Object?>> body(double lean) {
    final angle = lean * math.pi / 180;
    final x = middle(0) + 150 * math.sin(angle) / width;
    final y = middle(1) - 150 * math.cos(angle) / height;
    return [
      for (final (i, row) in rows.indexed)
        switch (i) {
          11 => [x - 4 / width, y, ...row.skip(2)],
          12 => [x + 4 / width, y, ...row.skip(2)],
          _ => row,
        },
    ];
  }

  int at(int i) => (i * 1000 / 30).round();
  final seen = leans.nonNulls.length;
  return PoseSequence.fromJson({
    ...template,
    'duration_ms': at(leans.length - 1),
    'coverage': {
      ...template['coverage']! as Map<String, Object?>,
      'frames_decoded': leans.length,
      'frames_analyzed': leans.length,
      'frames_with_one_pose': seen,
      'frames_no_pose': leans.length - seen,
      'pose_ratio': double.parse((seen / leans.length).toStringAsFixed(4)),
    },
    'frames': [
      for (final (i, lean) in leans.indexed)
        {
          ...frame,
          'index': i,
          'source_pts_ms': at(i),
          'pts_ms': at(i),
          if (lean == null) ...{
            'status': 'no_pose',
            'poses_detected': 0,
            'landmarks': null,
            'unusable': null,
          } else
            'landmarks': body(lean),
        },
    ],
  });
}

/// The oracle: the definition and nothing else. The sum of the distances round the circle, in half
/// thousandths of a degree, is a straight line between neighbours among the values and their
/// opposites. Its lowest places are found by trying each of those and the middle of each gap.
double? _bySearch(List<int> thousandths) {
  const whole = 720000;
  final values = [for (final v in thousandths) 2 * v % whole];
  int total(int at) => values.fold(
    0,
    (sum, v) => sum + math.min((at - v) % whole, (v - at) % whole),
  );
  final corners = {
    for (final v in values) ...[v, (v + whole ~/ 2) % whole],
  }.toList()..sort();
  final totals = [for (final at in corners) total(at)];
  final lowest = totals.reduce(math.min);
  bool flat(int i) {
    final next = i + 1 < corners.length ? corners[i + 1] : corners[0] + whole;
    return total((corners[i] + next) ~/ 2) == lowest;
  }

  // Each lowest place begins at a corner after a gap that is not low.
  final starts = [
    for (var i = 0; i < corners.length; i++)
      if (totals[i] == lowest && !flat((i - 1) % corners.length)) i,
  ];
  if (starts.length != 1) return null;
  var end = starts.single;
  while (flat(end % corners.length)) {
    end++;
  }
  final last = corners[end % corners.length] + (end ~/ corners.length) * whole;
  final middle = (corners[starts.single] + last) / 2 % whole;
  return (middle > whole / 2 ? middle - whole : middle) / 2000;
}

int _thousandths(double degrees) => (metricNumber(degrees)! * 1000).round();

double _apart(double a, double b) {
  final d = (a - b).abs() % 360;
  return math.min(d, 360 - d);
}

/// Few or many directions in thousandths, close to each other or anywhere, often equal, and often
/// with the same ones on the other side or a third of the circle away, give or take one.
List<int> _someLeans(math.Random random) {
  T pick<T>(List<T> from) => from[random.nextInt(from.length)];
  final step = pick([1, 500, 1000, 15000, 30000, 60000, 90000]);
  final width = pick([3, 10, 360000 ~/ step]);
  final centre = pick([0, 180000, random.nextInt(360000)]);
  final values = [
    for (var n = 1 + random.nextInt(12); n > 0; n--)
      centre + step * (random.nextInt(2 * width + 1) - width),
  ];
  final around = pick(const [
    <int>[],
    <int>[],
    [180000],
    [120000, 240000],
  ]);
  return [
    for (final v in [
      ...values,
      for (final by in around)
        for (final v in values)
          v + by + (random.nextInt(11) == 0 ? pick<int>(const [-1, 1]) : 0),
    ])
      (v + 180000) % 360000 - 180000,
  ];
}

void main() {
  final document = _load();
  final clips = casesOf(document, 'clips');
  final template = clips.first['pose']! as Map<String, Object?>;

  test('the shared file is the expected format', () {
    expect(document['schema'], 'arty.motion_median_cases/1');
    expect(casesOf(document, 'values').length, 23);
    expect(clips.length, 3);
  });

  for (final shared in casesOf(document, 'values')) {
    test('the trunk summary is the median direction: ${shared['name']}', () {
      final leans = [
        for (final v in shared['leans']! as List<Object?>)
          (v as num?)?.toDouble(),
      ];
      final motion = analyzeClip(_leaning(template, leans));
      final whole = _trunk(motion, 'observations').single;
      expect(
        (whole['value'], whole['uncertainty_reason']),
        ((shared['median'] as num?)?.toDouble(), shared['reason']),
      );
      expect(
        whole['validity'],
        whole['value'] == null ? 'unknown' : 'measured',
      );
      expect(whole['method_version'], 2);
      expect(_trunk(motion, 'series').single['method_version'], 2);
    });
  }

  for (final shared in clips) {
    test('every summary of the trunk in a whole clip: ${shared['name']}', () {
      final foot = shared['dominant_foot'] as String?;
      final motion = analyzeClip(
        PoseSequence.fromJson(shared['pose']),
        dominantFoot: foot == null ? null : Side.values.byName(foot),
        contactPtsMs: shared['contact_pts_ms'] as int?,
      );
      // Exactly the numbers that Python writes: no tolerance.
      expect(_trunk(motion, 'series').single['values'], shared['leans']);
      expect(_trunk(motion, 'observations'), shared['expected_trunk']);
    });
  }

  test('-180 and 180 are one direction, written as 180', () {
    expect(medianDirection([-180]), 180);
    expect(medianDirection([-180, 180, -180]), 180);
    expect(medianDirection([-180, 179]), 179.5);
    expect(medianDirection([-180, -179]), -179.5);
    expect(medianDirection([-180, 0]), isNull);
    expect(medianDirection([]), isNull);
  });

  test('the middle of two values is written like in Python', () {
    // The middles are 0.0625, -0.0625 and 0.1875: exact ties, which go to the even digit.
    expect(medianDirection([0.062, 0.063]), 0.062);
    expect(medianDirection([-0.062, -0.063]), -0.062);
    expect(medianDirection([0.187, 0.188]), 0.188);
  });

  test('random directions agree with an exhaustive search', () {
    final random = math.Random(1520);
    var unknown = 0;
    for (var n = 0; n < 3000; n++) {
      // Half of them with more decimals than are written, a little to either side of a tie.
      final values = [
        for (final v in _someLeans(random))
          v / 1000 + (n.isOdd ? (random.nextDouble() - 0.5) * 0.0022 : 0),
      ];
      final found = medianDirection(values);
      final expected = _bySearch([for (final v in values) _thousandths(v)]);
      if (found == null || expected == null) {
        expect(found, expected, reason: '$values');
        unknown++;
      } else {
        expect(found > -180 && found <= 180, isTrue, reason: '$found');
        // Written with three decimals, from values that are not rounded yet.
        expect(
          _apart(found, expected),
          lessThanOrEqualTo((n.isOdd ? 0.001 : 0.0005) + 1e-9),
          reason: '$values',
        );
      }
      expect(
        medianDirection(values..shuffle(random)),
        found,
        reason: 'the order does not matter',
      );
    }
    expect(unknown, inInclusiveRange(200, 2000));
  });

  test('turning every value turns the median', () {
    final random = math.Random(1521);
    for (var n = 0; n < 1000; n++) {
      final leans = _someLeans(random);
      final by = random.nextInt(720000) - 360000;
      final before = medianDirection([for (final v in leans) v / 1000]);
      final after = medianDirection([
        for (final v in leans) ((v + by + 180000) % 360000 - 180000) / 1000,
      ]);
      if (before == null || after == null) {
        expect(after, before, reason: '$leans turned by $by');
      } else {
        expect(
          _apart(after, before + by / 1000),
          lessThanOrEqualTo(0.001 + 1e-9),
          reason: '$leans turned by $by',
        );
      }
    }
  });

  test('on less than half a circle it is the ordinary median', () {
    final random = math.Random(1522);
    for (var n = 0; n < 2000; n++) {
      final low = -179.9 + 179.9 * random.nextDouble();
      final width = const [0.002, 1.0, 179.8][random.nextInt(3)];
      final values = [
        for (var k = 1 + random.nextInt(40); k > 0; k--)
          low + width * random.nextDouble(),
      ];
      expect(medianDirection(values), metricNumber(median(values)));
    }
  });

  test('a joint angle keeps its ordinary median and version 1', () {
    final motion = analyzeClip(PoseSequence.fromJson(clips.first['pose']));
    final json = motion.toJson();
    final joints = [
      for (final row in [
        ...casesOf(json, 'series'),
        ...casesOf(json, 'observations'),
      ])
        if (row['metric_id'] != _lean) row['method_version'],
    ];
    expect(joints, isNotEmpty);
    expect(joints, everyElement(1));
  });
}
