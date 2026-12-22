import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';
import 'support/strict_taps.dart';

/// PROMPT 09 / J. Every tab at every required size, theme, language and text size: no overflow,
/// the page ends above the bar, and nothing sits under a notch or a home indicator.

const _sizes = [
  Size(320, 568),
  Size(360, 800),
  Size(390, 844),
  Size(430, 932),
  Size(844, 390),
  Size(820, 1180),
  Size(1366, 768),
  Size(1920, 1080),
];

/// The visible page of the current tab.
Finder get _page => find.byType(SingleChildScrollView);

Future<void> _scrollToEnd(WidgetTester tester) async {
  final position = tester
      .state<ScrollableState>(
        find.descendant(of: _page, matching: find.byType(Scrollable)).first,
      )
      .position;
  position.jumpTo(position.maxScrollExtent);
  await tester.pumpAndSettle();
}

/// The bar and the page do not overlap, and the content stays inside the safe area.
void _expectLayout(WidgetTester tester, Size size, EdgeInsets safe) {
  final nav = tester.getRect(find.byType(AppBottomNavigation));
  final page = tester.getRect(_page);
  expect(nav.bottom, closeTo(size.height, .5));
  expect(page.bottom, lessThanOrEqualTo(nav.top + .5));
  expect(page.top, greaterThanOrEqualTo(safe.top - .5));
  for (final tab in AppTab.values) {
    final item = tester.getRect(find.byKey(ValueKey('tab-${tab.name}')));
    expect(item.bottom, lessThanOrEqualTo(size.height - safe.bottom + .5));
    expect(item.left, greaterThanOrEqualTo(safe.left - .5));
    expect(item.right, lessThanOrEqualTo(size.width - safe.right + .5));
    expect(item.height, greaterThanOrEqualTo(48));
    expect(item.width, greaterThanOrEqualTo(48));
  }
}

void main() {
  failOnMissedTaps();

  for (final tab in AppTab.values) {
    for (final size in _sizes) {
      for (final scale in [1.0, 2.0]) {
        for (final brightness in Brightness.values) {
          for (final locale in ['en', 'vi']) {
            testWidgets(
              '${tab.name} ${size.width.toInt()}x${size.height.toInt()} '
              '${scale}x ${brightness.name} $locale',
              (tester) async {
                await pumpArty(
                  tester,
                  route: tab.path,
                  size: size,
                  textScale: scale,
                  brightness: brightness,
                  locale: Locale(locale),
                );
                _expectLayout(tester, size, EdgeInsets.zero);
                await _scrollToEnd(tester);
                expect(tester.takeException(), isNull);
              },
            );
          }
        }
      }
    }

    // An iPhone with a Dynamic Island and a home indicator, upright and on its side.
    for (final (name, size, safe) in [
      (
        'upright',
        const Size(430, 932),
        const EdgeInsets.only(top: 59, bottom: 34),
      ),
      (
        'on its side',
        const Size(932, 430),
        const EdgeInsets.fromLTRB(59, 0, 59, 21),
      ),
    ]) {
      testWidgets('${tab.name} keeps clear of the notch $name', (tester) async {
        final padding = FakeViewPadding(
          left: safe.left * 3,
          top: safe.top * 3,
          right: safe.right * 3,
          bottom: safe.bottom * 3,
        );
        tester.view.padding = padding;
        tester.view.viewPadding = padding;
        addTearDown(tester.view.resetPadding);
        addTearDown(tester.view.resetViewPadding);
        await pumpArty(tester, route: tab.path, size: size);
        _expectLayout(tester, size, safe);
        await _scrollToEnd(tester);
        expect(tester.takeException(), isNull);
      });
    }
  }
}
