import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';
import 'support/strict_taps.dart';

/// PROMPT 09 / F. The words on the Compare with Idol picture are white, so the card has to
/// darken whatever is behind them at every text size, and it has to fit a phone on its side.

final _card = find.byKey(const ValueKey('analyze-compare-idol'));

/// How dark the card's scrims make the picture at one height: 0 leaves it as it is.
double _darkening(WidgetTester tester, double y) {
  var light = 1.0;
  for (final element
      in find
          .descendant(of: _card, matching: find.byType(DecoratedBox))
          .evaluate()) {
    final decoration = (element.widget as DecoratedBox).decoration;
    final gradient = decoration is BoxDecoration ? decoration.gradient : null;
    if (gradient is! LinearGradient) continue;
    final box = element.renderObject! as RenderBox;
    final rect = box.localToGlobal(Offset.zero) & box.size;
    if (y < rect.top || y > rect.bottom) continue;
    final t = (y - rect.top) / rect.height;
    final stops =
        gradient.stops ??
        [
          for (var i = 0; i < gradient.colors.length; i++)
            i / (gradient.colors.length - 1),
        ];
    var color = t <= stops.first ? gradient.colors.first : gradient.colors.last;
    for (var i = 0; i + 1 < stops.length; i++) {
      if (t >= stops[i] && t <= stops[i + 1]) {
        color = Color.lerp(
          gradient.colors[i],
          gradient.colors[i + 1],
          (t - stops[i]) / (stops[i + 1] - stops[i]),
        )!;
      }
    }
    light *= 1 - color.a;
  }
  return 1 - light;
}

void main() {
  failOnMissedTaps();

  for (final (size, scale, locale) in [
    (const Size(390, 844), 1.0, 'en'),
    (const Size(320, 568), 2.0, 'vi'),
    (const Size(430, 932), 2.0, 'en'),
    (const Size(844, 390), 2.0, 'vi'),
  ]) {
    testWidgets('the picture is dark behind the words at ${size.width.toInt()}x'
        '${size.height.toInt()} ${scale}x $locale', (tester) async {
      await pumpArty(
        tester,
        route: '/analyze',
        size: size,
        textScale: scale,
        locale: Locale(locale),
      );
      final words = find.descendant(of: _card, matching: find.byType(Text));
      expect(words, findsNWidgets(2));
      for (var i = 0; i < 2; i++) {
        final text = tester.getRect(words.at(i));
        expect(
          _darkening(tester, text.top + 1),
          greaterThanOrEqualTo(.55),
          reason: 'white words ${i + 1} start over an almost untouched picture',
        );
      }
    });
  }

  for (final size in const [Size(844, 390), Size(932, 430)]) {
    testWidgets('the whole card is above the bar at ${size.width.toInt()}x'
        '${size.height.toInt()}', (tester) async {
      await pumpArty(tester, route: '/analyze', size: size);
      final nav = tester.getRect(find.byType(AppBottomNavigation));
      expect(tester.getRect(_card).bottom, lessThanOrEqualTo(nav.top));
    });
  }
}
