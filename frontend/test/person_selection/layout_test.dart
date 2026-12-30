import 'package:arty/features/preview/person_selection_scenario_screen.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

const _sizes = [
  Size(320, 568),
  Size(568, 320),
  Size(390, 844),
  Size(1024, 768),
];

Finder get _buttons =>
    find.byWidgetPredicate((w) => w is FilledButton || w is OutlinedButton);

void main() {
  // An overflow anywhere fails the test by itself.
  for (final size in _sizes) {
    for (final textScale in [1.0, 2.0]) {
      for (final language in ['en', 'vi']) {
        testWidgets('${size.width.toInt()}x${size.height.toInt()}, text '
            '${(textScale * 100).toInt()}%, $language: every state fits and '
            'its buttons can be reached', (tester) async {
          for (final brightness in Brightness.values) {
            for (final scenario in PersonScenario.values) {
              final why = '$scenario $brightness';
              await pumpPersonScreen(
                tester,
                PersonSelectionScenarioScreen(
                  key: ValueKey((scenario, brightness)),
                  scenario: scenario,
                  onBack: () {},
                ),
                size: size,
                textScale: textScale,
                brightness: brightness,
                locale: Locale(language),
              );
              // Nothing moves by itself, so reduced motion has nothing to stop.
              expect(tester.binding.transientCallbackCount, 0, reason: why);
              final count = _buttons.evaluate().length;
              expect(count, greaterThan(0), reason: why);
              for (var i = 0; i < count; i++) {
                final button = _buttons.at(i);
                await tester.ensureVisible(button);
                await tester.pumpAndSettle();
                final rect = tester.getRect(button);
                expect(button.hitTestable(), findsOneWidget, reason: why);
                expect(rect.height, greaterThanOrEqualTo(48), reason: why);
                expect(rect.left, greaterThanOrEqualTo(0), reason: why);
                expect(rect.right, lessThanOrEqualTo(size.width), reason: why);
              }
            }
          }
        });
      }
    }
  }

  testWidgets('a notch and a home indicator are left free', (tester) async {
    tester.view.padding = const FakeViewPadding(
      left: 59 * 3,
      right: 59 * 3,
      bottom: 21 * 3,
    );
    addTearDown(tester.view.resetPadding);
    for (final scenario in PersonScenario.values) {
      await pumpPersonScreen(
        tester,
        PersonSelectionScenarioScreen(
          key: ValueKey(scenario),
          scenario: scenario,
          onBack: () {},
        ),
        size: const Size(844, 390),
      );
      final count = _buttons.evaluate().length;
      for (var i = 0; i < count; i++) {
        await tester.ensureVisible(_buttons.at(i));
        await tester.pumpAndSettle();
        final rect = tester.getRect(_buttons.at(i));
        expect(rect.left, greaterThanOrEqualTo(59), reason: '$scenario');
        expect(rect.right, lessThanOrEqualTo(844 - 59), reason: '$scenario');
        expect(rect.bottom, lessThanOrEqualTo(390 - 21), reason: '$scenario');
      }
    }
  });
}
