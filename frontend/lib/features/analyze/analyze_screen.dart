import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/analysis_row.dart';
import 'package:arty/features/shell/app_sheet.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/tab_page.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// The route of the two-video flow (SPEC-002). Its own address is kept from before the tabs.
const String kVideoInputPath = '/analysis/new';

/// The Analyze tab: the three ways of analysing, of which only Compare with Idol exists. The
/// screen holds no video, player or session; those start inside the flow it opens.
class AnalyzeScreen extends ConsumerWidget {
  const AnalyzeScreen({super.key});

  /// Opens the flow once, however fast the card is pressed.
  void _openVideoInput(BuildContext context) {
    final router = GoRouter.of(context);
    final current = router.routerDelegate.currentConfiguration;
    if (current.isNotEmpty && current.last.matchedLocation == kVideoInputPath) {
      return;
    }
    router.push<void>(kVideoInputPath);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    final data = ref.watch(homeProvider).value;
    final recent = data?.recent ?? const <AnalysisSummary>[];

    void soon(String title) => showAppSheet(
      context,
      title,
      sheetNote(t.soonBody, colors),
      colors: colors,
    );

    return TabPage(
      tab: AppTab.analyze,
      title: t.homeAnalyze,
      subtitle: t.analyzeSubtitle,
      children: [
        _IdolCard(
          key: const ValueKey('analyze-compare-idol'),
          title: t.analyzeIdolTitle,
          body: t.analyzeIdolBody,
          onTap: () => _openVideoInput(context),
        ),
        const SizedBox(height: 16),
        _ComingSoonCard(
          key: const ValueKey('analyze-my-technique'),
          icon: Icons.person_search_outlined,
          title: t.analyzeMineTitle,
          body: t.analyzeMineBody,
          onTap: () => soon(t.analyzeMineTitle),
        ),
        const SizedBox(height: 12),
        _ComingSoonCard(
          key: const ValueKey('analyze-compare-myself'),
          icon: Icons.history_rounded,
          title: t.analyzeSelfTitle,
          body: t.analyzeSelfBody,
          onTap: () => soon(t.analyzeSelfTitle),
        ),
        // Nothing here until there is a history to show; no empty box in its place.
        if (recent.isNotEmpty) ...[
          const SizedBox(height: 24),
          SectionTitle(
            t.homeRecent,
            action: t.homeAll,
            onAction: () => context.go(AppTab.progress.path),
          ),
          for (final (index, row) in recent.take(2).indexed) ...[
            if (index > 0) Divider(color: colors.border, height: 1),
            AnalysisRow(
              row,
              colors: colors,
              onTap: () => showAnalysisDetails(
                context,
                row,
                demo: data!.demo,
                colors: colors,
              ),
            ),
          ],
        ],
      ],
    );
  }
}

/// Darkens the picture from `from` at the top to `to` at the bottom.
BoxDecoration _scrim(double from, double to) => BoxDecoration(
  gradient: LinearGradient(
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
    colors: [
      HomeColors.ink.withValues(alpha: from),
      HomeColors.ink.withValues(alpha: to),
    ],
  ),
);

/// The primary choice: a picture of football, the name and what it does. The whole card opens.
class _IdolCard extends StatelessWidget {
  const _IdolCard({
    super.key,
    required this.title,
    required this.body,
    required this.onTap,
  });

  final String title;
  final String body;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return MergeSemantics(
      child: Semantics(
        button: true,
        child: Material(
          color: HomeColors.ink,
          clipBehavior: Clip.antiAlias,
          borderRadius: BorderRadius.circular(20),
          child: InkWell(
            onTap: onTap,
            focusColor: HomeColors.lime.withValues(alpha: .28),
            child: LayoutBuilder(
              builder: (context, box) => Stack(
                children: [
                  const Positioned.fill(
                    child: ExcludeSemantics(
                      child: Image(
                        image: AssetImage('assets/home/dribbling.jpg'),
                        fit: BoxFit.cover,
                        alignment: Alignment(0, .2),
                      ),
                    ),
                  ),
                  // As tall as the picture, and taller when large text needs the
                  // room. A short screen (a phone on its side) gets a shorter
                  // picture, so the whole card stays above the bar.
                  Container(
                    constraints: BoxConstraints(
                      minHeight: math
                          .min(
                            box.maxWidth / 1.5,
                            MediaQuery.sizeOf(context).height * .5,
                          )
                          .clamp(160, 280),
                    ),
                    alignment: Alignment.bottomLeft,
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // The picture fades into the dark just above the words,
                        // however tall they are.
                        SizedBox(
                          height: 48,
                          child: DecoratedBox(decoration: _scrim(0, .7)),
                        ),
                        DecoratedBox(
                          decoration: _scrim(.7, .92),
                          child: Padding(
                            padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                Expanded(
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        title,
                                        style: const TextStyle(
                                          color: HomeColors.primary,
                                          fontSize: 24,
                                          fontWeight: FontWeight.w800,
                                          height: 1.2,
                                        ),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        body,
                                        style: const TextStyle(
                                          color: HomeColors.primary,
                                          fontSize: 14,
                                          height: 1.3,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: 12),
                                const DecoratedBox(
                                  decoration: BoxDecoration(
                                    color: HomeColors.lime,
                                    shape: BoxShape.circle,
                                  ),
                                  child: SizedBox.square(
                                    dimension: 44,
                                    child: Icon(
                                      Icons.north_east_rounded,
                                      color: HomeColors.ink,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// A mode that does not exist yet. It says so and only explains when pressed.
class _ComingSoonCard extends StatelessWidget {
  const _ComingSoonCard({
    super.key,
    required this.icon,
    required this.title,
    required this.body,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String body;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    return MergeSemantics(
      child: Semantics(
        button: true,
        child: MainCard(
          child: InkWell(
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(icon, color: colors.secondary, size: 26),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: TextStyle(
                            color: colors.text,
                            fontSize: 16,
                            fontWeight: FontWeight.w700,
                            height: 1.25,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          body,
                          style: TextStyle(
                            color: colors.secondary,
                            fontSize: 13,
                            height: 1.35,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              Icons.lock_clock_outlined,
                              size: 16,
                              color: colors.secondary,
                            ),
                            const SizedBox(width: 6),
                            Flexible(
                              child: Text(
                                t.soonBadge,
                                style: TextStyle(
                                  color: colors.secondary,
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
