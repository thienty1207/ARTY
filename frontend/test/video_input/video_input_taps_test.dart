import 'dart:convert';
import 'dart:io';

import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 06 / D3. Measures the happy path with one counting harness, so before and after use
/// the same rules:
///  * start: the Video Input screen is open (route `/analysis/new`), nothing chosen;
///  * end: the "Videos ready" panel is on screen;
///  * a tap is every `tester.tap`; the system picker's own choice counts as one more tap per
///    video, because the user does choose a file there (the fake picker answers at once);
///  * a scroll is counted when the thing about to be tapped is not hit-testable where it is
///    (it is off screen or under the pinned bar), so the user would have had to scroll first.
class _Counter {
  int taps = 0;
  int pickerSelections = 0;
  int scrolls = 0;
  final Map<String, int> scrollsByStep = {};
  String step = 'add';

  Future<void> tap(WidgetTester tester, Finder finder) async {
    if (finder.hitTestable().evaluate().isEmpty) {
      scrolls++;
      scrollsByStep[step] = (scrollsByStep[step] ?? 0) + 1;
      await tester.ensureVisible(finder);
      await tester.pumpAndSettle();
    }
    await tester.tap(finder);
    taps++;
    await tester.pumpAndSettle();
  }
}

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

Future<Map<String, Object?>> _run(
  WidgetTester tester, {
  required Size size,
  double textScale = 1,
}) async {
  await pumpArty(
    tester,
    route: '/analysis/new',
    size: size,
    textScale: textScale,
    overrides: _overrides(),
  );
  final c = _Counter();

  // Step 1: add both videos (zone button, rights box, rights Continue, then the picker).
  for (var i = 0; i < 2; i++) {
    await c.tap(tester, find.text('Choose video').first);
    await c.tap(tester, _sheetCheckbox);
    await c.tap(
      tester,
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.widgetWithText(FilledButton, 'Continue'),
      ),
    );
    c.pickerSelections++;
  }
  await c.tap(tester, find.widgetWithText(FilledButton, 'Continue'));

  // Step 2: answer every question "Yes", in whatever form the screen offers them.
  c.step = 'review';
  // Inline questions put "Yes" chips on the page at once; the old sheet kept them hidden.
  final sheetFlow = find.widgetWithText(ChoiceChip, 'Yes').evaluate().isEmpty;
  var answered = 0;
  while (answered < 6) {
    if (sheetFlow) {
      await c.tap(tester, find.text('Answer questions').first);
      final yes = find.descendant(
        of: find.byType(BottomSheet),
        matching: find.widgetWithText(ChoiceChip, 'Yes'),
      );
      for (var q = 0; q < 3; q++) {
        await c.tap(tester, yes.at(q));
        answered++;
      }
      await c.tap(
        tester,
        find.descendant(
          of: find.byType(BottomSheet),
          matching: find.widgetWithText(FilledButton, 'Done'),
        ),
      );
    } else {
      // Inline: the first unanswered "Yes" chip that is on screen at all.
      final yes = find.widgetWithText(ChoiceChip, 'Yes');
      final open = yes.evaluate().where((e) {
        final chip = e.widget as ChoiceChip;
        return !chip.selected;
      }).toList();
      expect(open, isNotEmpty, reason: 'ran out of questions at $answered');
      await c.tap(tester, find.byWidget(open.first.widget));
      answered++;
    }
  }
  await c.tap(tester, find.widgetWithText(FilledButton, 'Continue'));

  // Step 3: foot, angle, consent, prepare.
  c.step = 'confirm';
  await c.tap(tester, find.text('Right'));
  await c.tap(tester, find.widgetWithText(ChoiceChip, 'Yes'));
  await c.tap(tester, find.byType(SwitchListTile));
  await c.tap(tester, find.text('Prepare for analysis'));
  expect(find.text('Videos ready'), findsOneWidget);
  expect(tester.takeException(), isNull);

  return {
    'viewport': '${size.width.toInt()}x${size.height.toInt()}',
    'text_scale': textScale,
    'taps': c.taps,
    'picker_selections': c.pickerSelections,
    'taps_total': c.taps + c.pickerSelections,
    'scrolls': c.scrolls,
    'scrolls_by_step': c.scrollsByStep,
    'review_form': sheetFlow ? 'bottom_sheet' : 'inline',
  };
}

void main() {
  failOnMissedTaps();

  // The same flow on four viewports. The budget is a test: a later change that adds a tap fails.
  for (final size in const [
    Size(320, 568),
    Size(390, 844),
    Size(430, 932),
    Size(844, 390),
  ]) {
    testWidgets('happy path ${size.width.toInt()}x${size.height.toInt()}', (
      tester,
    ) async {
      final result = await _run(tester, size: size);
      // ignore: avoid_print
      print('UX_METRICS ${jsonEncode([result])}');
      final out = Platform.environment['ARTY_UX_METRICS_OUT'];
      if (out != null) {
        File(
          out,
        ).writeAsStringSync('${jsonEncode(result)}\n', mode: FileMode.append);
      }
      if (result['review_form'] == 'inline') {
        // Prompt 06 goal: at most 20 taps, the two picker selections included.
        expect(result['taps_total'] as int, lessThanOrEqualTo(20));
      }
    });
  }
}
