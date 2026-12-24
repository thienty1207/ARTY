// The shared cases of the Python and Dart motion engines
// (tests/contract/motion_cases.v1.json.gz, written by backend/tests/support/motion_cases.py).
import 'dart:convert';
import 'dart:io';

/// The angle tolerance of S003-T01, in degrees; fixed before comparing.
const angleTolerance = 0.1;

/// Fields that hold angles (compared within [angleTolerance]; null must stay null).
const _angleFields = {
  'value',
  'values',
  'variability_degrees',
  'probe_shift_degrees',
};

/// Floats computed the same way on both sides.
const _exactishFields = {'min_visibility', 'ratio'};

Map<String, Object?> loadMotionCases() {
  final bytes = File('../tests/contract/motion_cases.v1.json.gz')
      .readAsBytesSync();
  return jsonDecode(utf8.decode(gzip.decode(bytes))) as Map<String, Object?>;
}

List<Map<String, Object?>> casesOf(Map<String, Object?> document, String key) =>
    (document[key]! as List<Object?>).cast<Map<String, Object?>>();

/// Every difference between [actual] and [expected]; no field may be missing or extra.
/// [largest] receives the biggest angle difference seen.
List<String> differences(
  Object? actual,
  Object? expected,
  String where, {
  String field = '',
  void Function(double)? largest,
}) {
  if (expected is Map) {
    if (actual is! Map) return ['$where: not an object'];
    final keys = {...expected.keys, ...actual.keys};
    return [
      for (final key in keys)
        if (!expected.containsKey(key))
          '$where.$key: extra field'
        else if (!actual.containsKey(key))
          '$where.$key: missing field'
        else
          ...differences(
            actual[key],
            expected[key],
            '$where.$key',
            field: '$key',
            largest: largest,
          ),
    ];
  }
  if (expected is List) {
    if (actual is! List || actual.length != expected.length) {
      return [
        '$where: ${actual is List ? actual.length : actual} items, '
            'expected ${expected.length}',
      ];
    }
    return [
      for (var i = 0; i < expected.length; i++)
        ...differences(
          actual[i],
          expected[i],
          '$where[$i]',
          field: field,
          largest: largest,
        ),
    ];
  }
  if (expected is num && actual is num) {
    final difference = (actual - expected).abs().toDouble();
    if (_angleFields.contains(field)) {
      largest?.call(difference);
      return difference <= angleTolerance
          ? const []
          : ['$where: $actual, expected $expected'];
    }
    if (_exactishFields.contains(field)) {
      return difference <= 1e-9
          ? const []
          : ['$where: $actual, expected $expected'];
    }
  }
  return actual == expected
      ? const []
      : ['$where: $actual, expected $expected'];
}
