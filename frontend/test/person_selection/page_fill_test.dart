import 'package:arty/features/person_selection/presentation/person_picture.dart';
import 'package:arty/features/preview/person_selection_scenario_screen.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

/// Portrait phones.
const _phones = [
  Size(320, 568),
  Size(360, 640),
  Size(390, 844),
  Size(430, 932),
];

bool _seen(Widget widget) =>
    widget is Text ||
    widget is Icon ||
    widget is Slider ||
    widget is Card ||
    widget is FrameBox ||
    widget is LinearProgressIndicator ||
    widget is ButtonStyleButton;

void main() {
  // On a portrait phone a page never leaves its content at the top with a blank below: what is
  // shown sits in the middle of the free height, or nearly fills it.
  for (final size in _phones) {
    for (final language in ['en', 'vi']) {
      testWidgets('${size.width.toInt()}x${size.height.toInt()}, $language: '
          'every state is centred in the free height or fills it', (
        tester,
      ) async {
        final failed = <String>[];
        for (final scenario in PersonScenario.values) {
          await pumpPersonScreen(
            tester,
            PersonSelectionScenarioScreen(
              key: ValueKey(scenario),
              scenario: scenario,
              onBack: () {},
            ),
            size: size,
            locale: Locale(language),
            settle: !scenario.moves,
          );
          final page = find.byType(Scrollable).first;
          final free = tester.getRect(page);
          final shown = find.descendant(
            of: page,
            matching: find.byWidgetPredicate(_seen),
          );
          final rects = [
            for (var i = 0; i < shown.evaluate().length; i++)
              tester.getRect(shown.at(i)),
          ];
          final top = rects.map((r) => r.top).reduce((a, b) => a < b ? a : b);
          final bottom = rects
              .map((r) => r.bottom)
              .reduce((a, b) => a > b ? a : b);
          final above = top - free.top;
          final below = free.bottom - bottom;
          final centred = (above - below).abs() <= 2;
          if (!centred && above + below > size.height / 6) {
            failed.add(
              '${scenario.name}: ${above.round()} above, ${below.round()} below',
            );
          }
        }
        expect(failed, isEmpty);
      });
    }
  }
}
