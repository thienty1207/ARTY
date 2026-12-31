import 'package:arty/core/pose_trial.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/analyze/analyze_screen.dart';
import 'package:arty/features/person_selection/presentation/trial_flow_screen.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/features/profile/profile_screen.dart';
import 'package:arty/features/progress/progress_screen.dart';
import 'package:arty/features/shell/app_shell.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/home_screen.dart';
import 'package:arty/features/training/training_screen.dart';
import 'package:arty/features/video_input/presentation/video_input_screen.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

final routerProvider = Provider<GoRouter>(
  (ref) =>
      buildRouter(poseTrial: kTrialCanExist && ref.watch(poseTrialProvider)),
);

/// Two levels. The five tabs live in one shell with its bottom bar, each with its own
/// navigator; feature screens are top-level routes, so they cover the shell and its bar.
GoRouter buildRouter({String initialLocation = '/', bool poseTrial = false}) {
  return GoRouter(
    initialLocation: initialLocation,
    routes: [
      StatefulShellRoute.indexedStack(
        builder: (context, state, shell) => AppShell(shell: shell),
        branches: [
          for (final tab in AppTab.values)
            StatefulShellBranch(
              routes: [
                GoRoute(
                  path: tab.path,
                  builder: (context, state) => _screenOf(tab),
                ),
              ],
            ),
        ],
      ),
      // Opened from the Analyze tab. An address opened directly has no screen below it, and
      // the screen then leads back to Analyze.
      GoRoute(
        path: kVideoInputPath,
        builder: (context, state) => const VideoInputScreen(),
      ),
      // The trial of the pose engine (ADR-033); not in a release build.
      if (kTrialCanExist && poseTrial) poseTrialRoute(),
      // Debug builds only; an empty list in release (see preview_entry.dart).
      ...previewRoutes(),
    ],
    errorBuilder: (context, state) => const NotFoundScreen(),
  );
}

Widget _screenOf(AppTab tab) => switch (tab) {
  AppTab.home => const HomeScreen(),
  AppTab.analyze => const AnalyzeScreen(),
  AppTab.training => const TrainingScreen(),
  AppTab.progress => const ProgressScreen(),
  AppTab.profile => const ProfileScreen(),
};

class NotFoundScreen extends StatelessWidget {
  const NotFoundScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(Space.xl),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  l10n.notFoundTitle,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: Space.s),
                Text(l10n.notFoundBody, textAlign: TextAlign.center),
                const SizedBox(height: Space.l),
                FilledButton(
                  onPressed: () => context.go('/'),
                  child: Text(l10n.goHome),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
