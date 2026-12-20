import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';

Future<void> open(WidgetTester tester, String location) async {
  GoRouter.of(tester.element(find.byType(Scaffold).first)).go(location);
  await tester.pumpAndSettle();
}

void main() {
  // DESIGN.md: "no hard-coded UI copy in widgets". The debug preview follows the app language.
  testWidgets('home has no preview gallery entry in either language', (
    tester,
  ) async {
    await pumpArty(tester, locale: const Locale('vi'));
    expect(find.text('Thư viện xem trước (chỉ bản debug)'), findsNothing);
    expect(find.text('Preview gallery (debug only)'), findsNothing);
  });

  testWidgets('gallery is fully Vietnamese under vi', (tester) async {
    await pumpArty(tester, locale: const Locale('vi'));
    await open(tester, kPreviewGalleryPath);
    expect(find.text('Thư viện xem trước'), findsOneWidget);
    expect(find.text('Preview gallery'), findsNothing);
    expect(find.textContaining('Chỉ bản debug'), findsOneWidget);
    expect(find.text('Màn hình'), findsOneWidget);
    expect(find.text('Trạng thái'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Trạng thái · đang tải'), 120);
    expect(find.text('Trạng thái · đang tải'), findsOneWidget);
  });

  testWidgets('each state screen has a Vietnamese title under vi', (
    tester,
  ) async {
    await pumpArty(tester, locale: const Locale('vi'));
    await open(tester, previewStatePath(PreviewScenario.error));
    expect(find.text('Trạng thái · lỗi'), findsOneWidget);
  });

  testWidgets('probe screen is Vietnamese under vi and keeps its counters', (
    tester,
  ) async {
    await pumpArty(tester, locale: const Locale('vi'));
    await open(tester, kPreviewProbePath);
    expect(find.text('Số đếm state của widget: 0'), findsOneWidget);
    await tester.tap(find.text('Tăng cả hai'));
    await tester.pump();
    expect(find.text('Số đếm state của widget: 1'), findsOneWidget);
    expect(find.text('Số đếm state Riverpod: 1'), findsOneWidget);
  });

  testWidgets('toolbar button label follows the app language', (tester) async {
    final handle = tester.ensureSemantics();
    await pumpArty(
      tester,
      locale: const Locale('vi'),
      route: kPreviewGalleryPath,
    );
    expect(
      tester.getSemantics(find.byIcon(Icons.tune)).label,
      contains('Hiện thanh công cụ xem trước'),
    );
    handle.dispose();
  });
}
