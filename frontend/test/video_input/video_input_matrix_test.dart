import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/video_input_scenarios.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// Every synthetic Video Input state, in both languages and both themes, on a phone, a small
/// phone, a landscape phone and tablets, with large text. A state must lay out without overflow
/// or any other framework exception.
/// One state per screen and per kind of content: each step, a rejected clip, the pair-level
/// rejection and the final ready state.
const _stepsUnderTest = [
  VideoInputScenario.empty,
  VideoInputScenario.twoClips,
  VideoInputScenario.reviewNeedsAnswers,
  VideoInputScenario.fullBodyWarning,
  VideoInputScenario.durationExceeded,
  VideoInputScenario.missingConsent,
  VideoInputScenario.ready,
  VideoInputScenario.rejected,
];

void main() {
  failOnMissedTaps();

  const sizes = <String, Size>{
    'phone 390x844': Size(390, 844),
    'small phone 320x568': Size(320, 568),
    'landscape phone 844x390': Size(844, 390),
    'tablet portrait 768x1024': Size(768, 1024),
    'tablet landscape 1024x768': Size(1024, 768),
  };

  for (final scenario in VideoInputScenario.values) {
    for (final locale in const [Locale('en'), Locale('vi')]) {
      for (final brightness in Brightness.values) {
        testWidgets(
          '${scenario.name} · ${locale.languageCode} · ${brightness.name} lays out',
          (tester) async {
            await pumpArty(
              tester,
              locale: locale,
              brightness: brightness,
              settle:
                  scenario != VideoInputScenario.picking &&
                  scenario != VideoInputScenario.validating,
              route: previewVideoInputPath(scenario),
            );
            expect(tester.takeException(), isNull);
            expect(find.byType(Scaffold), findsOneWidget);
          },
        );
      }
    }
  }

  for (final entry in sizes.entries) {
    for (final scale in const [1.0, 2.0]) {
      for (final scenario in _stepsUnderTest) {
        testWidgets(
          '${scenario.name} on ${entry.key} at text ${scale}x has no overflow',
          (tester) async {
            await pumpArty(
              tester,
              size: entry.value,
              textScale: scale,
              locale: const Locale('vi'),
              route: previewVideoInputPath(scenario),
            );
            expect(tester.takeException(), isNull);
          },
        );
      }
    }
  }

  group('accessibility guidelines', () {
    for (final scenario in _stepsUnderTest) {
      for (final brightness in Brightness.values) {
        testWidgets(
          '${scenario.name} · ${brightness.name}: tap targets, labels, contrast',
          (tester) async {
            final handle = tester.ensureSemantics();
            await pumpArty(
              tester,
              brightness: brightness,
              route: previewVideoInputPath(scenario),
            );
            await expectLater(
              tester,
              meetsGuideline(androidTapTargetGuideline),
            );
            await expectLater(tester, meetsGuideline(iOSTapTargetGuideline));
            await expectLater(
              tester,
              meetsGuideline(labeledTapTargetGuideline),
            );
            await expectLater(tester, meetsGuideline(textContrastGuideline));
            handle.dispose();
          },
        );
      }
    }
  });
}
