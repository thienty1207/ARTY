import 'package:arty/core/theme/app_theme.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';

void main() {
  testWidgets('shows the wordmark, primary action and history in English', (
    tester,
  ) async {
    await pumpArty(tester);
    expect(find.text('ARTY'), findsOneWidget);
    expect(find.text('Analyze technique'), findsOneWidget);
    expect(find.textContaining('Recent analysis'), findsOneWidget);
  });

  testWidgets('follows the platform locale: Vietnamese', (tester) async {
    await pumpArty(tester, locale: const Locale('vi'));
    expect(find.text('Phân tích kỹ thuật'), findsOneWidget);
    expect(find.textContaining('Phân tích gần đây'), findsOneWidget);
  });

  testWidgets('an unsupported locale falls back to English', (tester) async {
    await pumpArty(tester, locale: const Locale('fr'));
    expect(find.text('Analyze technique'), findsOneWidget);
  });

  for (final (brightness, tokens) in [
    (Brightness.light, ArtyColors.light),
    (Brightness.dark, ArtyColors.dark),
  ]) {
    testWidgets('uses the ${brightness.name} design tokens', (tester) async {
      await pumpArty(tester, brightness: brightness);
      // Home's own Scaffold (the outer one is the frame of the five tabs).
      final scaffold = tester.widget<Scaffold>(
        find
            .ancestor(of: find.text('ARTY'), matching: find.byType(Scaffold))
            .first,
      );
      expect(
        Theme.of(tester.element(find.byType(Navigator).first)).brightness,
        brightness,
      );
      expect(
        Theme.of(tester.element(find.byType(Navigator).first))
            .scaffoldBackgroundColor,
        tokens.background,
      );
      expect(scaffold.backgroundColor, HomeColors.background);
    });
  }

  for (final (name, size) in [
    ('small phone 320x568', const Size(320, 568)),
    ('phone 390x844', const Size(390, 844)),
    ('tablet 820x1180', const Size(820, 1180)),
    ('landscape phone 844x390', const Size(844, 390)),
  ]) {
    testWidgets('lays out without overflow at 200% text on $name', (
      tester,
    ) async {
      await pumpArty(
        tester,
        size: size,
        textScale: 2.0,
        locale: const Locale('vi'),
      );
      expect(tester.takeException(), isNull);
      expect(find.text('ARTY'), findsOneWidget);
    });
  }

  testWidgets('an unknown address shows the localized not-found screen', (
    tester,
  ) async {
    await pumpArty(tester);
    GoRouter.of(tester.element(find.byType(Scaffold).first))
        .go('/no-such-page');
    await tester.pumpAndSettle();
    expect(find.text('Page not found'), findsOneWidget);
  });
}
