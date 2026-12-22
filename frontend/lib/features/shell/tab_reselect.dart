import 'dart:async';

import 'package:arty/features/shell/app_tab.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// The tab the user tapped again while already on it, with a count so that each tap is a new
/// event. It does not say which tab is current: only the router knows that.
final tabReselectProvider =
    NotifierProvider<TabReselect, ({AppTab? tab, int count})>(TabReselect.new);

class TabReselect extends Notifier<({AppTab? tab, int count})> {
  @override
  ({AppTab? tab, int count}) build() => (tab: null, count: 0);

  void reselect(AppTab tab) => state = (tab: tab, count: state.count + 1);
}

/// Scrolls the tab's primary scroll view to the top when its tab is tapped again.
class ScrollTopOnReselect extends ConsumerWidget {
  const ScrollTopOnReselect({
    super.key,
    required this.tab,
    required this.child,
  });

  final AppTab tab;
  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.listen(tabReselectProvider, (_, next) {
      if (next.tab != tab) return;
      final scroll = PrimaryScrollController.maybeOf(context);
      if (scroll == null || !scroll.hasClients) return;
      if (MediaQuery.disableAnimationsOf(context)) {
        scroll.jumpTo(0);
      } else {
        unawaited(
          scroll.animateTo(
            0,
            duration: const Duration(milliseconds: 220),
            curve: Curves.easeOut,
          ),
        );
      }
    });
    return child;
  }
}
