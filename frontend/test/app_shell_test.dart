import 'package:arty/core/theme/app_theme.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';

void main() {
  testWidgets('shows the wordmark, tagline and foundation note in English', (
    tester,
  ) async {
    await pumpArty(tester);
    expect(find.text('ARTY'), findsOneWidget);
    expect(find.text('Master the art of football.'), findsOneWidget);
    expect(find.textContaining('Choose two short clips'), findsOneWidget);
  });

  testWidgets('follows the platform locale: Vietnamese', (tester) async {
    await pumpArty(tester, locale: const Locale('vi'));
    expect(find.text('Làm chủ nghệ thuật bóng đá.'), findsOneWidget);
    expect(find.textContaining('Chọn hai clip ngắn'), findsOneWidget);
  });

  testWidgets('an unsupported locale falls back to English', (tester) async {
    await pumpArty(tester, locale: const Locale('fr'));
    expect(find.text('Master the art of football.'), findsOneWidget);
  });

  for (final (brightness, tokens) in [
    (Brightness.light, ArtyColors.light),
    (Brightness.dark, ArtyColors.dark),
  ]) {
    testWidgets('uses the ${brightness.name} design tokens', (tester) async {
      await pumpArty(tester, brightness: brightness);
      final scaffold = tester.widget<Scaffold>(find.byType(Scaffold).first);
      expect(
        Theme.of(tester.element(find.byType(Scaffold).first)).brightness,
        brightness,
      );
      expect(
        Theme.of(tester.element(find.byType(Scaffold).first))
            .scaffoldBackgroundColor,
        tokens.background,
      );
      expect(scaffold, isNotNull);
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
