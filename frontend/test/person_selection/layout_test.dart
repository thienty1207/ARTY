import 'package:arty/features/preview/person_selection_scenario_screen.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

const _sizes = [
  Size(320, 568),
  Size(360, 640),
  Size(390, 844),
  Size(430, 932),
  Size(568, 320),
  Size(844, 390),
  Size(1024, 768),
];

Finder get _buttons => find.byWidgetPredicate(
  (w) => w is FilledButton || w is OutlinedButton || w is TextButton,
);

Widget _screen(PersonScenario scenario, Key key) =>
    PersonSelectionScenarioScreen(key: key, scenario: scenario, onBack: () {});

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
              final moving = scenario.moves;
              await pumpPersonScreen(
                tester,
                _screen(scenario, ValueKey((scenario, brightness))),
                size: size,
                textScale: textScale,
                brightness: brightness,
                locale: Locale(language),
                settle: !moving,
              );
              // Apart from a bar that runs until the work is done, nothing moves by itself, so reduced
              // motion has nothing to stop.
              if (!moving) {
                expect(tester.binding.transientCallbackCount, 0, reason: why);
              }
              final count = _buttons.evaluate().length;
              expect(count, greaterThan(0), reason: why);
              for (var i = 0; i < count; i++) {
                final button = _buttons.at(i);
                await tester.ensureVisible(button);
                await (moving ? tester.pump() : tester.pumpAndSettle());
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

  testWidgets('a screen reader meets the buttons from top to bottom', (
    tester,
  ) async {
    final semantics = tester.ensureSemantics();
    for (final scenario in PersonScenario.values) {
      await pumpPersonScreen(
        tester,
        _screen(scenario, ValueKey(scenario)),
        // The result is a long page; all of its buttons must be on it to be met in turn.
        size: Size(390, scenario.name.startsWith('result') ? 3000 : 844),
        settle: !scenario.moves,
      );
      final read = [
        for (final node in tester.semantics.simulatedAccessibilityTraversal())
          node.id,
      ];
      final seen =
          [
            for (var i = 0; i < _buttons.evaluate().length; i++)
              (
                at: tester.getTopLeft(_buttons.at(i)),
                turn: read.indexOf(tester.getSemantics(_buttons.at(i)).id),
              ),
          ]..sort(
            (a, b) =>
                (a.at.dy - b.at.dy != 0 ? a.at.dy - b.at.dy : a.at.dx - b.at.dx)
                    .sign
                    .toInt(),
          );
      final turns = [for (final button in seen) button.turn];
      expect(turns, everyElement(isNonNegative), reason: '$scenario');
      expect(turns, orderedEquals([...turns]..sort()), reason: '$scenario');
    }
    semantics.dispose();
  });

  testWidgets('a notch and a home indicator are left free', (tester) async {
    tester.view.padding = const FakeViewPadding(
      left: 59 * 3,
      right: 59 * 3,
      bottom: 21 * 3,
    );
    addTearDown(tester.view.resetPadding);
    for (final scenario in PersonScenario.values) {
      final moving = scenario.moves;
      await pumpPersonScreen(
        tester,
        _screen(scenario, ValueKey(scenario)),
        size: const Size(844, 390),
        settle: !moving,
      );
      final count = _buttons.evaluate().length;
      for (var i = 0; i < count; i++) {
        await tester.ensureVisible(_buttons.at(i));
        await (moving ? tester.pump() : tester.pumpAndSettle());
        final rect = tester.getRect(_buttons.at(i));
        expect(rect.left, greaterThanOrEqualTo(59), reason: '$scenario');
        expect(rect.right, lessThanOrEqualTo(844 - 59), reason: '$scenario');
        expect(rect.bottom, lessThanOrEqualTo(390 - 21), reason: '$scenario');
      }
    }
  });
}
