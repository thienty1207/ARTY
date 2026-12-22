import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';
import 'support/strict_taps.dart';

/// PROMPT 09 / C1. The system draws the status bar; the app only says which icon colour suits
/// what is behind it. Home is dark whatever the system theme, so its icons must be light even
/// when the phone is in light mode (found on the Android emulator after Prompt 08).
void main() {
  failOnMissedTaps();

  Brightness? statusIcons() =>
      SystemChrome.latestStyle?.statusBarIconBrightness;
  Brightness? navigationIcons() =>
      SystemChrome.latestStyle?.systemNavigationBarIconBrightness;

  for (final system in Brightness.values) {
    testWidgets('Home has light status bar icons on a ${system.name} phone', (
      tester,
    ) async {
      await pumpArty(tester, brightness: system);
      expect(statusIcons(), Brightness.light);
      // iOS reads the brightness of what is behind the bar instead.
      expect(SystemChrome.latestStyle?.statusBarBrightness, Brightness.dark);
      expect(navigationIcons(), Brightness.light);
    }, variant: TargetPlatformVariant.only(TargetPlatform.android));
  }

  testWidgets('a light screen gets dark icons, and Home gets light ones back', (
    tester,
  ) async {
    await pumpArty(tester, brightness: Brightness.light);
    await tester.tap(find.byKey(const ValueKey('home-analyze')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('analyze-compare-idol')));
    await tester.pumpAndSettle();
    expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
    expect(statusIcons(), Brightness.dark);

    // Two levels up: the video screen, then the Analyze tab, then the Home tab.
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(statusIcons(), Brightness.dark, reason: 'Analyze follows the theme');
    await tester.tap(find.byKey(const ValueKey('tab-home')));
    await tester.pumpAndSettle();
    expect(statusIcons(), Brightness.light);
  }, variant: TargetPlatformVariant.only(TargetPlatform.android));
}
