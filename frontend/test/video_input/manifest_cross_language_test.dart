// W8 (SPEC-003): the Dart reader and the Python reader of VideoManifest v1 must agree on the
// shared cases. Python's side: backend/tests/unit/test_manifest_contract.py.
import 'dart:convert';
import 'dart:io';

import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:flutter_test/flutter_test.dart';

/// Whether analysis may start from [document]: it reads as a consistent v1 manifest and is ready.
String verdict(Map<String, Object?> document) {
  try {
    final manifest = VideoManifest.fromJson(document);
    return manifest.status == ManifestStatus.ready ? 'accept' : 'refuse';
  } on ManifestFormatException {
    return 'refuse';
  }
}

void main() {
  final shared = jsonDecode(
    File('../tests/contract/video_manifest.v1.cases.json').readAsStringSync(),
  ) as Map<String, Object?>;
  final base = File('../tests/contract/${shared['base']}').readAsStringSync();

  for (final raw in shared['cases']! as List<Object?>) {
    final testCase = raw! as Map<String, Object?>;
    test('the shared case: ${testCase['name']}', () {
      final document = jsonDecode(base) as Map<String, Object?>;
      (testCase['set'] as Map<String, Object?>? ?? {}).forEach((path, value) {
        final (node, leaf) = _parent(document, path);
        node[leaf] = value;
      });
      for (final path in testCase['remove'] as List<Object?>? ?? const []) {
        final (node, leaf) = _parent(document, path! as String);
        node.remove(leaf);
      }
      expect(
        verdict(document),
        testCase['dart_verdict'] ?? testCase['verdict'],
      );
    });
  }
}

(Map<String, Object?>, String) _parent(
  Map<String, Object?> document,
  String path,
) {
  final keys = path.split('.');
  var node = document;
  for (final key in keys.sublist(0, keys.length - 1)) {
    node = node[key]! as Map<String, Object?>;
  }
  return (node, keys.last);
}
