import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/tab_reselect.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// The frame of the five main screens: their navigators, kept alive side by side, and the one
/// bottom bar. Feature screens are routes on the root navigator, above this frame.
class AppShell extends ConsumerWidget {
  const AppShell({super.key, required this.shell});

  final StatefulNavigationShell shell;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final current = AppTab.values[shell.currentIndex];
    // Back at the root of another tab goes to Home; at Home the system decides (leave).
    return PopScope(
      canPop: current == AppTab.home,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) shell.goBranch(AppTab.home.index);
      },
      child: Scaffold(
        // Under a sheet or a feature screen nothing here animates (the Home carousel waits).
        body: TickerMode(
          enabled: ModalRoute.isCurrentOf(context) ?? true,
          child: shell,
        ),
        bottomNavigationBar: AppBottomNavigation(
          current: current,
          onSelect: (tab) {
            if (tab == current) {
              ref.read(tabReselectProvider.notifier).reselect(tab);
            } else {
              shell.goBranch(tab.index);
            }
          },
        ),
      ),
    );
  }
}
