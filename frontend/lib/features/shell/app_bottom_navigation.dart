import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// Widest the bar, and the content of the main screens, grow on a large screen.
const double kMainMaxWidth = 510;

/// The one bottom bar, shown under every tab root and nowhere else. The design is the Home
/// design the Owner approved: dark in both themes, icon above label, lime for the current tab.
class AppBottomNavigation extends StatelessWidget {
  const AppBottomNavigation({
    super.key,
    required this.current,
    required this.onSelect,
  });

  final AppTab current;
  final ValueChanged<AppTab> onSelect;

  static const _fontSize = 12.0;
  static const _itemPadding = 2.0;
  static const _labelStyle = TextStyle(
    fontSize: _fontSize,
    height: 1.1,
    fontWeight: FontWeight.w600,
  );

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    return AnnotatedRegion<SystemUiOverlayStyle>(
      // The system navigation buttons sit on this bar.
      value: systemOverlayFor(
        Brightness.dark,
        navigationBarColor: HomeColors.background,
      ),
      child: Material(
        color: HomeColors.background,
        child: DecoratedBox(
          decoration: const BoxDecoration(
            border: Border(top: BorderSide(color: HomeColors.line)),
          ),
          child: SafeArea(
            top: false,
            child: Align(
              heightFactor: 1,
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: kMainMaxWidth),
                child: LayoutBuilder(
                  builder: (context, box) {
                    final scaler = _labelScaler(
                      context,
                      t,
                      box.maxWidth / AppTab.values.length - 2 * _itemPadding,
                    );
                    return Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        for (final tab in AppTab.values)
                          Expanded(child: _item(t, tab, scaler)),
                      ],
                    );
                  },
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  /// The system text size, up to the size at which the longest word of any label still fits in
  /// one item. All five labels share it, so they stay equal and no word is broken in the middle.
  TextScaler _labelScaler(
    BuildContext context,
    AppLocalizations t,
    double room,
  ) {
    final scaler = MediaQuery.textScalerOf(context);
    final style = DefaultTextStyle.of(context).style.merge(_labelStyle);
    // Letter spacing does not grow with the text size, so only the rest is scaled. One pixel
    // of slack keeps rounding from wrapping the word that fits exactly.
    var fit = 1.0;
    for (final tab in AppTab.values) {
      for (final word in tab.label(t).split(' ')) {
        final painter = TextPainter(
          text: TextSpan(text: word, style: style),
          textDirection: Directionality.of(context),
          textScaler: scaler,
        )..layout();
        final spacing = (style.letterSpacing ?? 0) * word.length;
        fit = math.min(fit, (room - 1 - spacing) / (painter.width - spacing));
        painter.dispose();
      }
    }
    if (fit >= 1) return scaler;
    return TextScaler.linear(scaler.scale(_fontSize) / _fontSize * fit);
  }

  Widget _item(AppLocalizations t, AppTab tab, TextScaler scaler) {
    final selected = tab == current;
    final color = selected ? HomeColors.lime : HomeColors.secondary;
    return MergeSemantics(
      child: Semantics(
        selected: selected,
        button: true,
        child: InkWell(
          key: ValueKey('tab-${tab.name}'),
          focusColor: HomeColors.lime.withValues(alpha: .28),
          onTap: () => onSelect(tab),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              vertical: 10,
              horizontal: _itemPadding,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(tab.icon, size: 27, color: color),
                const SizedBox(height: 3),
                Text(
                  tab.label(t),
                  textAlign: TextAlign.center,
                  textScaler: scaler,
                  style: _labelStyle.copyWith(color: color),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
