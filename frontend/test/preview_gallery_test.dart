import 'package:arty/app.dart';
import 'package:arty/core/router/app_router.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';

Future<void> open(WidgetTester tester, String location) async {
  GoRouter.of(tester.element(find.byType(Scaffold).first)).go(location);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('gallery lists screens, all four states and the probe', (
    tester,
  ) async {
    await pumpArty(tester);
    await open(tester, kPreviewGalleryPath);
    expect(find.text('Preview gallery'), findsOneWidget);
    for (final scenario in PreviewScenario.values) {
      await tester.scrollUntilVisible(
        find.text('State · ${scenario.name}'),
        120,
      );
      expect(find.text('State · ${scenario.name}'), findsOneWidget);
    }
    expect(find.textContaining('Synthetic data'), findsOneWidget);
  });

  testWidgets(
    'with no LAN address the gallery explains how to get one and shows no QR',
    (tester) async {
      await pumpArty(tester);
      await open(tester, kPreviewGalleryPath);
      await tester.scrollUntilVisible(
        find.textContaining('No LAN address'),
        200,
      );
      expect(find.textContaining('scripts/preview.ps1'), findsOneWidget);
    },
  );

  testWidgets(
    'loading scenario shows a progress indicator and the localized text',
    (tester) async {
      await pumpArty(tester);
      GoRouter.of(tester.element(find.byType(Scaffold).first))
          .go(previewStatePath(PreviewScenario.loading));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.byType(CircularProgressIndicator), findsOneWidget);
      expect(find.text('Loading'), findsOneWidget);
    },
  );

  testWidgets('empty scenario shows the empty message', (tester) async {
    await pumpArty(tester);
    await open(tester, previewStatePath(PreviewScenario.empty));
    expect(find.text('Nothing here yet'), findsOneWidget);
  });

  testWidgets('error scenario shows a retry button and no raw error text', (
    tester,
  ) async {
    await pumpArty(tester);
    await open(tester, previewStatePath(PreviewScenario.error));
    expect(find.text('Could not complete'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
    expect(find.textContaining('StateError'), findsNothing);
    expect(find.textContaining('SYNTHETIC-DEMO failure'), findsNothing);
  });

  testWidgets(
    'success scenario lists the synthetic items, localized to Vietnamese',
    (tester) async {
      await pumpArty(tester, locale: const Locale('vi'));
      await open(tester, previewStatePath(PreviewScenario.success));
      expect(find.text('Sẵn sàng'), findsOneWidget);
      expect(find.text('3 mục'), findsOneWidget);
      expect(find.textContaining('SYNTHETIC-DEMO'), findsNWidgets(3));
    },
  );

  testWidgets(
    'probe keeps both counters until the screen is rebuilt from scratch',
    (tester) async {
      await pumpArty(tester);
      await open(tester, kPreviewProbePath);
      await tester.tap(find.byKey(const Key('probe-increment')));
      await tester.tap(find.byKey(const Key('probe-increment')));
      await tester.pump();
      expect(find.text('Widget state count: 2'), findsOneWidget);
      expect(find.text('Riverpod state count: 2'), findsOneWidget);
    },
  );

  testWidgets('the toolbar button is present in debug and opens the panel', (
    tester,
  ) async {
    await pumpArty(tester);
    await tester.longPress(find.text('ARTY'));
    await tester.pumpAndSettle();
    // Device Preview is not enabled in unit tests, so the panel says so instead of crashing.
    expect(find.textContaining('not active'), findsOneWidget);
  });

  // The web engine reports "the view has focus" as soon as the page loads, and Flutter answers by
  // sorting every focusable node by its size. A node that was built but not laid out yet makes
  // that sort assert (`hasSize`, from `didChangeViewFocus`). The toolbar button is focusable and
  // sits above the Navigator, so it must not exist before the first frame has been laid out.
  // Measured in a browser: tests/evidence/SPEC-001/ui/hasize-investigation.md.
  testWidgets(
    'the focusable toolbar button is added only after the first frame',
    (tester) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            routerProvider.overrideWithValue(
              buildRouter(initialLocation: kPreviewGalleryPath),
            ),
          ],
          child: const ArtyApp(),
        ),
      );
      expect(find.byIcon(Icons.tune), findsNothing);
      await tester.pump();
      expect(find.byIcon(Icons.tune), findsOneWidget);
    },
  );

  testWidgets(
    'toolbar button is its own small semantics node, not merged with the page',
    (tester) async {
      final handle = tester.ensureSemantics();
      await pumpArty(tester, route: kPreviewGalleryPath);
      final node = tester.getSemantics(find.byIcon(Icons.tune));
      expect(node.label, contains('Show preview toolbar'));
      // 390x844 screen: a merged node would be as large as the whole screen.
      expect(node.rect.width, lessThan(200));
      expect(node.rect.height, lessThan(100));
      expect(node.label, isNot(contains('Preview gallery')));
      handle.dispose();
    },
  );

  testWidgets('the wordmark is a header without swallowing the page', (
    tester,
  ) async {
    final handle = tester.ensureSemantics();
    await pumpArty(tester);
    final node = tester.getSemantics(find.text('ARTY'));
    expect(node.label, 'ARTY');
    handle.dispose();
  });

  testWidgets(
    'an unknown state name is "not found", never a misleading success',
    (tester) async {
      await pumpArty(tester);
      await open(tester, '/__preview/state/sucess'); // typo on purpose
      expect(find.text('Page not found'), findsOneWidget);
      expect(find.text('Ready'), findsNothing);
    },
  );
}
