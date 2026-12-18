import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Home: the brand, one real action (a new analysis) and, in debug builds, a link to the gallery.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final tokens = ArtyColors.of(context);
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
                              color: tokens.accentText,
                            ),
                          ),
                        ),
                        const SizedBox(height: Space.s),
                        Text(l10n.homeTagline, style: text.headlineSmall),
                        const SizedBox(height: Space.xl),
                        Material(
                          color: tokens.surface,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(Radii.card),
                            side: BorderSide(color: tokens.border),
                          ),
                          child: Padding(
                            padding: const EdgeInsets.all(Space.l),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  l10n.homeNewAnalysisBody,
                                  style: text.bodyLarge?.copyWith(
                                    color: tokens.textSecondary,
                                  ),
                                ),
                                const SizedBox(height: Space.l),
                                SizedBox(
                                  width: double.infinity,
                                  child: FilledButton.icon(
                                    onPressed: () =>
                                        context.push('/analysis/new'),
                                    icon: const Icon(Icons.add),
                                    label: Text(l10n.homeNewAnalysis),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(height: Space.l),
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(
                              Icons.history,
                              color: tokens.textSecondary,
                              size: 20,
                            ),
                            const SizedBox(width: Space.s),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    l10n.homeEmptyTitle,
                                    style: text.titleSmall,
                                  ),
                                  Text(
                                    l10n.homeEmptyBody,
                                    style: text.bodyMedium?.copyWith(
                                      color: tokens.textSecondary,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        if (kPreviewEnabled) ...[
                          const SizedBox(height: Space.xl),
                          previewGalleryLink(context),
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
