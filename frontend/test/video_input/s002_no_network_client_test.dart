import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// S002 keeps everything on the device: its code has no network client, so there is no upload and
/// no job it could create, and the app depends on no networking package. When a later SPEC adds
/// upload (S008), this test is the place that has to change, on purpose.
void main() {
  test('the S002 code has no way to send anything', () {
    final sources = [
      for (final folder in [
        'lib/features/video_input',
        'lib/platform',
        'android/app/src/main/kotlin',
      ])
        ...Directory(folder)
            .listSync(recursive: true)
            .whereType<File>()
            .where((f) => f.path.endsWith('.dart') || f.path.endsWith('.kt')),
    ];
    // The scan looked at the real code, not at an empty or moved folder.
    expect(sources.length, greaterThan(30));
    final forbidden = {
      'HTTP client': RegExp(
        r'\bHttpClient\b|package:http/|package:dio/|package:web_socket',
      ),
      'socket': RegExp(r'Socket\.(connect|bind|startConnect)|\bWebSocket\b'),
      'browser request': RegExp(r'XMLHttpRequest|sendBeacon|window\.fetch'),
      'Android networking': RegExp(
        r'java\.net\.|HttpURLConnection|okhttp|android\.net\.http',
      ),
    };
    final found = [
      for (final file in sources)
        for (final entry in forbidden.entries)
          if (entry.value.hasMatch(file.readAsStringSync()))
            '${file.path}: ${entry.key}',
    ];
    expect(found, isEmpty);
  });

  test('the app depends on no networking package', () {
    final direct = RegExp(
      r'^dependencies:\r?\n((?:[ \t#].*\r?\n|\r?\n)+)',
      multiLine: true,
    ).firstMatch(File('pubspec.yaml').readAsStringSync())!.group(1)!;
    expect(direct, contains('image_picker'), reason: 'the block was not read');
    expect(
      RegExp(
        r'^  (http|dio|web_socket_channel|grpc|cronet_http|cupertino_http|firebase\w*):',
        multiLine: true,
      ).allMatches(direct).map((m) => m.group(1)),
      isEmpty,
    );
  });
}
