import 'package:arty/app.dart';
import 'package:arty/core/router/app_router.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

/// Pumps the real app (router, theme, localisation) with the given platform locale and
/// brightness, as the operating system would report them.
Future<void> pumpArty(
  WidgetTester tester, {
  Locale locale = const Locale('en'),
  Brightness brightness = Brightness.light,
  Size size = const Size(390, 844),
  double textScale = 1.0,
  bool settle = true,
  String route = '/',
  List<Override> overrides = const [],
}) async {
  tester.view.physicalSize = size * 3;
  tester.view.devicePixelRatio = 3;
  tester.platformDispatcher.localesTestValue = [locale];
  tester.platformDispatcher.platformBrightnessTestValue = brightness;
  tester.platformDispatcher.textScaleFactorTestValue = textScale;
  addTearDown(() {
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
    tester.platformDispatcher.clearLocalesTestValue();
    tester.platformDispatcher.clearPlatformBrightnessTestValue();
    tester.platformDispatcher.clearTextScaleFactorTestValue();
  });
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        if (route != '/')
          routerProvider.overrideWithValue(buildRouter(initialLocation: route)),
        ...overrides,
      ],
      child: const ArtyApp(),
    ),
  );
  // Screens with a running progress indicator never settle; give them a few frames instead.
  if (settle) {
    await tester.pumpAndSettle();
  } else {
    await tester.pump(const Duration(milliseconds: 600));
  }
}

/// From Home, the way a user now reaches the two-video flow: the Analyze button, then the
/// Compare with Idol card on the Analyze tab.
Future<void> openVideoInput(WidgetTester tester) async {
  for (final key in ['home-analyze', 'analyze-compare-idol']) {
    final target = find.byKey(ValueKey(key));
    await tester.ensureVisible(target);
    await tester.pumpAndSettle();
    await tester.tap(target);
    await tester.pumpAndSettle();
  }
}
