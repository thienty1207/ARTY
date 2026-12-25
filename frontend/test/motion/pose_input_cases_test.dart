// W17: what a PoseSequence reader must refuse, and what stays measurable. The cases are
// tests/contract/pose_input_cases.v1.json, shared with Python; the rules they state are in
// tests/evidence/SPEC-003/contracts/README.md ("Kiểm tra tính nhất quán"). The expectations are
// written from those rules, never read back from an engine.
import 'dart:convert';
import 'dart:io';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

/// A deep copy of a JSON value, so that an edit never reaches a shared object.
Object? _copy(Object? value) => jsonDecode(jsonEncode(value));

/// The nodes one path segment leads to.
Iterable<Object?> _step(Object? node, String key, {required bool create}) {
  if (key == '*') {
    return (node! as List<Object?>).where(
      (frame) => (frame! as Map<String, Object?>)['status'] == 'pose',
    );
  }
  if (node is List<Object?>) return [node[int.parse(key)]];
  final map = node! as Map<String, Object?>;
  if (create && map[key] == null) map[key] = <String, Object?>{};
  return [map[key]];
}

void _apply(
  Map<String, Object?> document,
  String path,
  Object? Function() value, {
  bool remove = false,
}) {
  final keys = path.split('.');
  var nodes = <Object?>[document];
  for (final key in keys.sublist(0, keys.length - 1)) {
    nodes = [for (final node in nodes) ..._step(node, key, create: !remove)];
  }
  expect(nodes, isNotEmpty, reason: 'the edit reaches nothing: $path');
  for (final node in nodes) {
    if (remove) {
      (node! as Map<String, Object?>).remove(keys.last);
    } else if (node is List<Object?>) {
      node[int.parse(keys.last)] = value();
    } else {
      (node! as Map<String, Object?>)[keys.last] = value();
    }
  }
}

void main() {
  final fixture = jsonDecode(
    File('../tests/contract/pose_input_cases.v1.json').readAsStringSync(),
  ) as Map<String, Object?>;
  final bases = {
    for (final c in casesOf(loadMotionCases(), 'cases')) c['name']: c,
  };
  final cases = casesOf(fixture, 'cases');
  final refused = cases.where((c) => c.containsKey('refused'));
  final accepted = cases.where((c) => c.containsKey('accepted'));

  Map<String, Object?> documentOf(Map<String, Object?> item) {
    final document =
        _copy(bases[item['base']]!['pose'])! as Map<String, Object?>;
    for (final edit in casesOf(item, 'edits')) {
      final remove = edit.containsKey('remove');
      _apply(
        document,
        edit[remove ? 'remove' : 'set']! as String,
        () => _copy(edit['value']),
        remove: remove,
      );
    }
    return document;
  }

  test('the shared cases are sound', () {
    expect(refused, isNotEmpty);
    expect(accepted, isNotEmpty);
    for (final item in cases) {
      final base = bases[item['base']]!['pose'];
      PoseSequence.fromJson(_copy(base));
      if ((item['edits']! as List<Object?>).isNotEmpty) {
        expect(
          jsonEncode(documentOf(item)),
          isNot(jsonEncode(base)),
          reason: '${item['name']}',
        );
      }
    }
  });

  group('refused', () {
    for (final item in refused) {
      test('${item['name']}', () {
        final document = documentOf(item);
        final before = jsonEncode(document);
        // A null code: the contract names none, any refusal by the reader counts.
        final code = item['refused'] as String? ?? '';
        expect(
          () => PoseSequence.fromJson(document),
          throwsA(
            isA<PoseFormatException>().having(
              (e) => e.toString(),
              'text',
              contains(code),
            ),
          ),
        );
        expect(jsonEncode(document), before);
      });
    }
  });

  group('accepted, is read', () {
    for (final item in accepted) {
      test('${item['name']}', () {
        final document = documentOf(item);
        final before = jsonEncode(document);
        final sequence = PoseSequence.fromJson(document);
        expect(jsonEncode(sequence.toJson()), before);
        expect(jsonEncode(document), before);
      });
    }
  });

  group('accepted, measures only what has evidence', () {
    for (final item in accepted) {
      test('${item['name']}', () {
        final foot = bases[item['base']]!['dominant_foot'] as String?;
        final motion = analyzeClip(
          PoseSequence.fromJson(documentOf(item)),
          dominantFoot: foot == null ? null : Side.values.byName(foot),
        );
        final found = {
          for (final o in motion.observations)
            if (o.phaseId == null && o.statistic == 'median') o.metricId: o,
        };
        final expected = item['accepted']! as Map<String, Object?>;
        expect({
          for (final metric in expected.keys)
            metric: {
              'validity': found[metric]!.validity,
              'coverage': [
                found[metric]!.coverage.numerator,
                found[metric]!.coverage.denominator,
              ],
              'reason': found[metric]!.uncertaintyReason,
            },
        }, expected);
        for (final metric in expected.keys) {
          expect(
            found[metric]!.value == null,
            found[metric]!.validity == 'unknown',
            reason: metric,
          );
        }
      });
    }
  });

  // JSON cannot carry these; a caller holding the object still can.
  group('a number that is not finite is refused', () {
    const paths = [
      'frames.0.landmarks.26.0',
      'frames.0.landmarks.26.2',
      'frames.0.landmarks.26.3',
      'frames.0.landmarks.26.4',
      'thresholds.min_visibility',
      'thresholds.min_presence',
      'thresholds.edge_margin',
      'coverage.pose_ratio',
    ];
    for (final path in paths) {
      for (final value in [double.nan, double.infinity, -double.infinity]) {
        test('$path = $value', () {
          final document =
              _copy(bases['knee_90_degrees']!['pose'])! as Map<String, Object?>;
          _apply(document, path, () => value);
          expect(
            () => PoseSequence.fromJson(document),
            throwsA(isA<PoseFormatException>()),
          );
        });
      }
    }
  });
}
