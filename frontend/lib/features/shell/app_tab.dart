import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// The five main destinations, in the order of the bottom bar. The order is also the order of
/// the router's branches, so the router's current branch is the only record of the current tab.
enum AppTab {
  home('/', Icons.home_outlined),
  analyze('/analyze', Icons.photo_camera_outlined),
  training('/training', Icons.fitness_center_rounded),
  progress('/progress', Icons.bar_chart_rounded),
  profile('/profile', Icons.person_outline_rounded);

  const AppTab(this.path, this.icon);

  final String path;
  final IconData icon;

  String label(AppLocalizations t) => switch (this) {
    home => t.homeTab,
    analyze => t.homeAnalyze,
    training => t.homeTraining,
    progress => t.homeProgress,
    profile => t.homeProfile,
  };
}
