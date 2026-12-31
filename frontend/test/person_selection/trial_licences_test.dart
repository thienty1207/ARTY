import 'package:arty/features/person_selection/presentation/trial_flow_screen.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// What the licence page would say: each package by name, with its text.
Future<Map<String, List<String>>> _licences() async {
  final found = <String, List<String>>{};
  await for (final entry in LicenseRegistry.licenses) {
    for (final package in entry.packages) {
      (found[package] ??= []).add(
        entry.paragraphs.map((paragraph) => paragraph.text).join('\\n'),
      );
    }
  }
  return found;
}

Future<void> _videoInput(WidgetTester tester, {required bool trial}) =>
    tester.pumpWidget(
      ProviderScope(
        key: UniqueKey(),
        overrides: [poseTrialProvider.overrideWithValue(trial)],
        child: const TrialKeeper(child: SizedBox()),
      ),
    );

void main() {
  testWidgets('the licences of the engine come with the trial, once', (
    tester,
  ) async {
    LicenseRegistry.reset(); // not the ones of the Dart packages

    await _videoInput(tester, trial: false);
    expect(await _licences(), isEmpty);

    await _videoInput(tester, trial: true);
    await _videoInput(tester, trial: true);
    final found = await _licences();
    expect(found.keys, [
      'libyuv',
      'MediaPipe Tasks',
      'MediaPipe Pose Landmarker models',
      'AndroidX Media3 (media3-container)',
    ]);
    for (final texts in found.values) {
      expect(texts, hasLength(1), reason: 'added once');
    }
    expect(
      found['libyuv']!.single,
      allOf(
        contains('The LibYuv Project Authors'),
        contains('Additional IP Rights Grant'),
      ),
    );
    for (final name in found.keys.skip(1)) {
      expect(
        found[name]!.single,
        allOf(
          contains('Version 2.0, January 2004'),
          contains('END OF TERMS AND CONDITIONS'),
        ),
        reason: name,
      );
    }
  });
}
