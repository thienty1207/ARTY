import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/features/shell/home_screen.dart';
import 'package:arty/features/video_input/presentation/video_input_screen.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

final routerProvider = Provider<GoRouter>((ref) => buildRouter());

GoRouter buildRouter({String initialLocation = '/'}) {
  return GoRouter(
    initialLocation: initialLocation,
    routes: [
      GoRoute(
        path: '/',
        builder: (context, state) => const HomeScreen(),
        routes: [
          // Below Home, so that an address opened directly still has a way back to it.
          GoRoute(
            path: 'analysis/new',
            builder: (context, state) => const VideoInputScreen(),
          ),
        ],
      ),
      // Debug builds only; an empty list in release (see preview_entry.dart).
      ...previewRoutes(),
    ],
    errorBuilder: (context, state) => const NotFoundScreen(),
  );
}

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
