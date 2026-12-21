import 'dart:async';

import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/promotion_carousel.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';

/// Both system themes must display the dark Home without losing functionality.
void main() {
  const sizes = [
    Size(320, 568),
    Size(390, 844),
    Size(430, 932),
    Size(844, 390),
    Size(820, 1180),
  ];

  for (final size in sizes) {
    for (final scale in [1.0, 2.0]) {
      for (final brightness in Brightness.values) {
        testWidgets(
          'no overflow at ${size.width.toInt()}x${size.height.toInt()}, text ${scale}x, ${brightness.name}',
          (tester) async {
            await pumpArty(
              tester,
              size: size,
              textScale: scale,
              brightness: brightness,
              locale: const Locale('vi'),
            );
            expect(tester.takeException(), isNull);
            expect(find.text('Phân tích kỹ thuật'), findsOneWidget);
          },
        );
      }
    }
  }

  testWidgets('debug dashboard, two latest entries and no gallery shortcut', (
    tester,
  ) async {
    await pumpArty(tester);
    expect(find.text('Analyze technique'), findsOneWidget);
    expect(find.textContaining('Preview gallery'), findsNothing);
    expect(find.byIcon(Icons.tune), findsNothing);
    expect(find.text('Shooting'), findsOneWidget);
    expect(find.text('Dribbling'), findsOneWidget);
    expect(find.text('+6'), findsOneWidget);
    expect(find.bySemanticsLabel('ARTY'), findsWidgets);
    await tester.tap(find.text('See all'));
    await tester.pumpAndSettle();
    expect(find.text('All analyses'), findsOneWidget);
    await tester.tap(find.text('Shooting').last);
    await tester.pumpAndSettle();
    expect(find.text('Sample data for preview only.'), findsOneWidget);
  });

  testWidgets('empty data has no sample promotions, history or score', (
    tester,
  ) async {
    await pumpArty(
      tester,
      overrides: [homeProvider.overrideWith((_) async => const HomeData())],
    );
    expect(find.text('No analyses yet'), findsOneWidget);
    expect(find.byType(PromotionCarousel), findsNothing);
    expect(find.text('See all'), findsNothing);
    expect(find.text('Skill score'), findsNothing);
  });

  testWidgets(
    'loading and failed overview can retry without blocking Analyze',
    (tester) async {
      final result = Completer<HomeData>();
      var calls = 0;
      await pumpArty(
        tester,
        settle: false,
        overrides: [
          homeProvider.overrideWith(
            (_) async => calls++ == 0 ? result.future : const HomeData(),
          ),
        ],
      );
      expect(find.byType(LinearProgressIndicator), findsOneWidget);
      expect(find.text('Analyze technique'), findsOneWidget);
      result.completeError(Exception('offline'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('No analyses yet'), findsOneWidget);
    },
  );

  for (final action in ['Analyze technique', 'Analyze']) {
    testWidgets('$action opens video input', (tester) async {
      await pumpArty(tester);
      await tester.tap(find.text(action));
      await tester.pumpAndSettle();
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      expect(find.byIcon(Icons.tune), findsOneWidget);
    });
  }

  testWidgets('carousel auto-advances, swipes and opens the current item', (
    tester,
  ) async {
    await pumpArty(tester);
    expect(find.text('VELOCITY'), findsOneWidget);
    await tester.pump(const Duration(seconds: 8));
    await tester.pumpAndSettle();
    expect(find.text('MATCH'), findsOneWidget);
    await tester.drag(find.byType(PageView), const Offset(-300, 0));
    await tester.pumpAndSettle();
    expect(find.text('Sponsored'), findsNothing);
    await tester.tap(find.text('PREMIUM'));
    await tester.pumpAndSettle();
    expect(find.text('ARTY PREMIUM'), findsOneWidget);
  });

  testWidgets('header and tab actions respond without entering another SPEC', (
    tester,
  ) async {
    await pumpArty(tester);
    for (final (target, content) in [
      (find.byTooltip('Notifications'), 'No notifications yet.'),
      (find.byTooltip('Profile'), 'This section is not available yet.'),
      (find.text('Training'), 'This section is not available yet.'),
      (find.text('Progress'), 'Skill score'),
      (find.text('Profile'), 'This section is not available yet.'),
    ]) {
      await tester.tap(target);
      await tester.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byType(BottomSheet),
          matching: find.text(content),
        ),
        findsOneWidget,
      );
      await tester.tap(find.byType(CloseButton));
      await tester.pumpAndSettle();
    }
  });

  testWidgets('carousel stops on pause and resumes on demand', (tester) async {
    await pumpArty(tester);
    await tester.tap(find.bySemanticsLabel('Pause promotions'));
    await tester.pump(const Duration(seconds: 9));
    expect(find.text('VELOCITY'), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Resume promotions'));
    await tester.pump(const Duration(seconds: 8));
    await tester.pumpAndSettle();
    expect(find.text('MATCH'), findsOneWidget);
  });
  testWidgets('the pause control is a 48 x 48 target a keyboard can press', (
    tester,
  ) async {
    final handle = tester.ensureSemantics();
    await pumpArty(tester);
    final control = find.bySemanticsLabel('Pause promotions');
    final size = tester.getSize(control);
    expect(size.width, greaterThanOrEqualTo(48));
    expect(size.height, greaterThanOrEqualTo(48));
    // A tap near its edge counts, not only one on the dots.
    final rect = tester.getRect(control);
    await tester.tapAt(rect.topLeft + const Offset(4, 4));
    await tester.pump();
    expect(find.bySemanticsLabel('Resume promotions'), findsOneWidget);
    Focus.of(tester.element(find.byIcon(Icons.play_arrow))).requestFocus();
    await tester.pump();
    await tester.sendKeyEvent(LogicalKeyboardKey.enter);
    await tester.pump();
    expect(find.bySemanticsLabel('Pause promotions'), findsOneWidget);
    handle.dispose();
  });

  testWidgets('recent result opens its detail and home returns to the top', (
    tester,
  ) async {
    await pumpArty(tester, size: const Size(320, 568));
    await tester.ensureVisible(find.text('Dribbling'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Dribbling'));
    await tester.pumpAndSettle();
    expect(
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.text('Dribbling'),
      ),
      findsOneWidget,
    );
    await tester.tap(find.byType(CloseButton));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Home'));
    await tester.pumpAndSettle();
    expect(find.text('ARTY').hitTestable(), findsOneWidget);
  });
}
