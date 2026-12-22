import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_session.dart'
    show DominantFoot;
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 06 / D6. The result of "Prepare for analysis" is drawn at the top of the Confirm step
/// (ready) or near its end (what is missing). A user who scrolled down to switch the consent on
/// must still see it. The page may scroll on its own only as the answer to that button press,
/// never while someone is editing.
List<Override> _overrides() {
  var n = 0;
  return [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        onPick: (role) async => Picked(
          LocalMediaRef(
            path: '/cache/${role.name}_${n++}.mp4',
            ownedByArty: true,
          ),
        ),
      ),
    ),
    mediaProbeProvider.overrideWithValue(
      FakeMediaProbe(
        onProbe: (media, id) async => ProbeSucceeded(
          syntheticMetadata(),
          thumbnail: const ThumbnailRef(
            width: 90,
            height: 160,
            synthetic: true,
          ),
        ),
        onBrightness: (_) async => 0.5,
      ),
    ),
    clipFilesProvider.overrideWithValue(FakeClipFiles()),
  ];
}

final _sheetCheckbox = find.descendant(
  of: find.byType(BottomSheet),
  matching: find.byType(CheckboxListTile),
);

Future<void> _tap(WidgetTester tester, Finder f) async {
  await tester.ensureVisible(f);
  await tester.tap(f);
  await tester.pumpAndSettle();
}

Future<void> _toConfirm(
  WidgetTester tester, {
  Size? size,
  double scale = 1,
}) async {
  await pumpArty(
    tester,
    route: '/analysis/new',
    size: size ?? const Size(390, 844),
    textScale: scale,
    overrides: _overrides(),
  );
  for (var i = 0; i < 2; i++) {
    await _tap(tester, find.text('Choose video').first);
    await _tap(tester, _sheetCheckbox);
    await _tap(
      tester,
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.widgetWithText(FilledButton, 'Continue'),
      ),
    );
  }
  await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));
  for (var i = 0; i < 6; i++) {
    final open = find
        .widgetWithText(ChoiceChip, 'Yes')
        .evaluate()
        .where((e) => !(e.widget as ChoiceChip).selected)
        .toList();
    await _tap(tester, find.byWidget(open.first.widget));
  }
  await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));
  expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
}

/// The scrollable of the page body (the one that holds the step content), not "the first
/// Scrollable in the tree": a second scrollable (a sheet, a list) must not change what is measured.
final _page = find.descendant(
  of: find.byType(SingleChildScrollView),
  matching: find.byType(Scrollable),
);

double _offset(WidgetTester tester) =>
    tester.state<ScrollableState>(_page.first).position.pixels;

void main() {
  failOnMissedTaps();

  for (final scale in [1.0, 2.0]) {
    testWidgets(
      'ready result is in view after prepare, scrolled to the bottom (text ${scale}x)',
      (tester) async {
        await _toConfirm(tester, scale: scale);
        await _tap(tester, find.text('Right'));
        await _tap(tester, find.widgetWithText(ChoiceChip, 'Yes'));
        await _tap(
          tester,
          find.byType(SwitchListTile),
        ); // scrolls to the bottom
        expect(
          _offset(tester),
          greaterThan(0),
          reason: 'the consent switch is low',
        );
        final before = _offset(tester);
        await _tap(tester, find.text('Prepare for analysis'));
        expect(find.text('Videos ready'), findsOneWidget);
        expect(
          find.text('Videos ready').hitTestable(),
          findsOneWidget,
          reason:
              'the user pressed the button: the result must be where they look',
        );
        expect(_offset(tester), lessThan(before));
      },
    );
  }

  testWidgets('what is missing is in view after prepare', (tester) async {
    await _toConfirm(tester);
    // Scroll to the top, where nothing of "Still needed" (at the bottom) can be seen.
    await tester.drag(_page.first, const Offset(0, 2000));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Prepare for analysis'));
    await tester.pumpAndSettle();
    expect(find.text('Still needed'), findsOneWidget);
    expect(find.text('Still needed').hitTestable(), findsOneWidget);
  });

  for (final size in [const Size(320, 568), const Size(390, 844)]) {
    testWidgets(
      'the rights sheet does not overflow at 2x text, ${size.width}',
      (tester) async {
        await pumpArty(
          tester,
          route: '/analysis/new',
          size: size,
          textScale: 2,
          locale: const Locale('vi'),
          overrides: _overrides(),
        );
        await _tap(tester, find.text('Chọn video').first);
        expect(find.byType(BottomSheet), findsOneWidget);
        expect(tester.takeException(), isNull);
      },
    );
  }

  group('D7 · the system Back button (Android back, browser back)', () {
    testWidgets(
      'on Confirm and Review it goes one step back and keeps the clips',
      (tester) async {
        await _toConfirm(tester);
        expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
        await tester.binding.handlePopRoute();
        await tester.pumpAndSettle();
        expect(find.text('Step 2 of 3: Review'), findsOneWidget);
        await tester.binding.handlePopRoute();
        await tester.pumpAndSettle();
        expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
        // Both videos are still there: nothing was lost by stepping back.
        expect(find.text('Replace'), findsNWidgets(2));
        expect(find.text('Choose video'), findsNothing);
      },
    );

    testWidgets('on the first step it leaves the screen', (tester) async {
      await pumpArty(tester, overrides: _overrides());
      await openVideoInput(tester);
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.text('Step 1 of 3: Add videos'), findsNothing);
      // PROMPT 09: back to the Analyze tab it was opened from, then to Home.
      expect(find.text('Choose your analysis mode'), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.text('Analyze technique'), findsOneWidget);
    });

    testWidgets('the answers survive going back and forward', (tester) async {
      await _toConfirm(tester);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      expect(find.text('All 3 questions answered'), findsNWidgets(2));
    });
  });

  testWidgets('a replaced clip does not inherit "opened by hand"', (
    tester,
  ) async {
    await _toConfirm(tester);
    await tester.binding.handlePopRoute(); // Confirm -> Review
    await tester.pumpAndSettle();
    expect(find.text('All 3 questions answered'), findsNWidgets(2));
    // Open the first clip by hand: it now offers "Hide answers".
    await _tap(tester, find.text('Edit answers').first);
    expect(find.text('Hide answers'), findsOneWidget);
    // Replace that clip (rights box, then the picker), then answer the new clip's questions.
    await _tap(tester, find.text('Replace').first);
    await _tap(tester, _sheetCheckbox);
    await _tap(
      tester,
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.widgetWithText(FilledButton, 'Continue'),
      ),
    );
    for (var i = 0; i < 3; i++) {
      final open = find
          .widgetWithText(ChoiceChip, 'Yes')
          .evaluate()
          .where((e) => !(e.widget as ChoiceChip).selected)
          .toList();
      await _tap(tester, find.byWidget(open.first.widget));
    }
    // The new clip is complete and folds; the old "opened by hand" does not carry over.
    expect(find.text('Hide answers'), findsNothing);
    expect(find.text('All 3 questions answered'), findsNWidgets(2));
  });

  // PROMPT 07 / A1. The old version of this test dragged the page, then tapped "Right" at a point
  // that was under the app bar: the tap hit "New analysis", nothing changed, the offset did not
  // move and the test passed without the user action it names. This one brings the control into
  // view first, proves it is hit-testable, proves the choice really changes, and only then
  // compares the scroll position. `failOnMissedTaps()` above turns any miss into a failure.
  for (final scale in [1.0, 2.0]) {
    testWidgets('editing never moves the page by itself (text ${scale}x)', (
      tester,
    ) async {
      await _toConfirm(tester, scale: scale);
      final foot = find.byType(SegmentedButton<DominantFoot>);
      DominantFoot? chosen() => tester
          .widget<SegmentedButton<DominantFoot>>(foot)
          .selected
          .firstOrNull;
      expect(chosen(), isNull, reason: 'nothing is pre-selected');

      // Scroll down to the consent switch, then back up just far enough to see the foot control,
      // so the page is left somewhere in the middle (a real position, not the top).
      await tester.ensureVisible(find.byType(SwitchListTile));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Right'));
      await tester.pumpAndSettle();
      final before = _offset(tester);
      expect(before, greaterThan(0), reason: 'the page is not at the top');
      expect(
        find.text('Right').hitTestable(),
        findsOneWidget,
        reason: 'the control must be where a finger can reach it',
      );

      await tester.tap(find.text('Right'));
      await tester.pumpAndSettle();
      expect(
        chosen(),
        DominantFoot.right,
        reason: 'the tap changed the choice',
      );
      expect(_offset(tester), before, reason: 'choosing Right moved the page');

      // The other way round: Right to Left.
      expect(find.text('Left').hitTestable(), findsOneWidget);
      await tester.tap(find.text('Left'));
      await tester.pumpAndSettle();
      expect(chosen(), DominantFoot.left, reason: 'the tap changed the choice');
      expect(_offset(tester), before, reason: 'choosing Left moved the page');
    });
  }
}
