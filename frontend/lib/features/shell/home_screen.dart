import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// S001 app shell: the brand and a note that features arrive later. No product action exists yet,
/// so none is shown (DESIGN.md §3: no dead buttons). In debug builds a link opens the gallery.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      body: SafeArea(
        // Scrollable so large text sizes and short landscape screens never overflow.
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 560),
                  child: Padding(
                    padding: const EdgeInsets.all(Space.l),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Semantics(
                          container: true,
                          header: true,
                          child: Text(
                            l10n.appTitle,
                            style: text.displaySmall?.copyWith(
                              fontWeight: FontWeight.w800,
                              letterSpacing: 4,
                              color: scheme.primary,
                            ),
                          ),
                        ),
                        const SizedBox(height: Space.s),
                        Text(l10n.homeTagline, style: text.headlineSmall),
                        const SizedBox(height: Space.xl),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(Space.l),
                            child: Text(
                              l10n.homeFoundationNote,
                              style: text.bodyLarge?.copyWith(
                                color: scheme.onSurfaceVariant,
                              ),
                            ),
                          ),
                        ),
                        if (kPreviewEnabled) ...[
                          const SizedBox(height: Space.xl),
                          FilledButton.icon(
                            onPressed: () => context.go(kPreviewGalleryPath),
                            icon: const Icon(
                              Icons.dashboard_customize_outlined,
                            ),
                            label: const Text('Preview gallery (debug only)'),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
