// The motion engine is standalone: its domain uses only the Dart core libraries and its own
// files, the application layer adds isolates, and nothing in the app imports either yet.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

Iterable<File> _dartFiles(String folder) =>
    Directory(folder)
        .listSync(recursive: true)
        .whereType<File>()
        .where((f) => f.path.endsWith('.dart'));

List<String> _imports(File file) => [
  for (final match in RegExp(
    r'''^(?:import|export)\s+['"]([^'"]+)['"]''',
    multiLine: true,
  ).allMatches(file.readAsStringSync()))
    match.group(1)!,
];

void main() {
  test('the domain imports only dart core libraries and itself', () {
    for (final file in _dartFiles('lib/features/motion/domain')) {
      for (final import in _imports(file)) {
        expect(
          const ['dart:math', 'dart:typed_data'].contains(import) ||
              !import.contains(':') && !import.contains('..'),
          isTrue,
          reason: '${file.path} imports $import',
        );
      }
    }
  });

  test('the application layer stays free of Flutter, Riverpod and I/O', () {
    for (final file in _dartFiles('lib/features/motion/application')) {
      for (final import in _imports(file)) {
        expect(
          import.startsWith('package:') || import == 'dart:io',
          isFalse,
          reason: '${file.path} imports $import',
        );
      }
    }
  });

  test('only the trial behind its flag uses the engine, and no screen does (ADR-033)', () {
    const trial = 'lib/features/person_selection/';
    final users = [
      for (final file in _dartFiles('lib'))
        if (file.path.replaceAll('\\', '/') case final path
            when !path.startsWith('lib/features/motion/'))
          if (_imports(
            file,
          ).any((i) => i.contains('features/motion') || i.contains('motion/')))
            path,
    ];
    expect(users, isNotEmpty);
    expect(
      users.where(
        (path) => ![
          'application/',
          'data/',
          'domain/',
        ].any((layer) => path.startsWith('$trial$layer')),
      ),
      isEmpty,
    );
  });
}
