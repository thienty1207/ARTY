import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/app_sheet.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/tab_page.dart';
import 'package:arty/features/training/training_data.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// The Training tab. Until there is a training engine (SPEC-027/028) it is a foundation: a new
/// user sees how to start; a debug build shows sample data to review the layout.
class TrainingScreen extends ConsumerWidget {
  const TrainingScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    final data = ref.watch(trainingProvider);
    final language = Localizations.localeOf(context).languageCode;

    void previewOnly(String title) => showAppSheet(
      context,
      title,
      sheetNote(t.trainingPreviewOnly, colors),
      colors: colors,
    );

    return TabPage(
      tab: AppTab.training,
      title: t.homeTraining,
      children: [
        if (data.isEmpty)
          EmptyState(
            icon: Icons.sports_soccer_rounded,
            title: t.trainingEmptyTitle,
            body: t.trainingEmptyBody,
            action: t.homeNewAnalysis,
            onAction: () => context.go(AppTab.analyze.path),
          )
        else ...[
          if (data.current case final session?) ...[
            SectionTitle(t.trainingCurrent),
            const SizedBox(height: 10),
            _SessionCard(
              session: session,
              language: language,
              onContinue: () => previewOnly(session.title.of(language)),
            ),
            const SizedBox(height: 24),
          ],
          if (data.drills.isNotEmpty) ...[
            SectionTitle(t.trainingDrills),
            const SizedBox(height: 4),
            for (final (index, drill) in data.drills.indexed) ...[
              if (index > 0) Divider(color: colors.border, height: 1),
              _DrillRow(
                drill: drill,
                language: language,
                onTap: () => previewOnly(drill.title.of(language)),
              ),
            ],
            const SizedBox(height: 24),
          ],
          if (data.history.isNotEmpty) ...[
            SectionTitle(t.trainingHistory),
            const SizedBox(height: 4),
            for (final past in data.history)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 10),
                child: MergeSemantics(
                  child: Row(
                    children: [
                      Icon(
                        Icons.check_circle_outline_rounded,
                        color: colors.accentText,
                        size: 22,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              past.title.of(language),
                              style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            Text(
                              '${t.trainingDone} · ${DateFormat.MMMd(t.localeName).format(DateTime.now().subtract(Duration(days: past.daysAgo)))}',
                              style: TextStyle(
                                color: colors.secondary,
                                fontSize: 13,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            const SizedBox(height: 16),
          ],
          sheetNote(t.homeDemo, colors),
        ],
      ],
    );
  }
}

class _SessionCard extends StatelessWidget {
  const _SessionCard({
    required this.session,
    required this.language,
    required this.onContinue,
  });

  final TrainingSession session;
  final String language;
  final VoidCallback onContinue;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    final muted = TextStyle(color: colors.secondary, fontSize: 14, height: 1.3);
    final progress = t.trainingDrillsDone(
      session.drillsDone,
      session.drillsTotal,
    );
    return MainCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            session.title.of(language),
            style: const TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.w800,
              height: 1.25,
            ),
          ),
          const SizedBox(height: 4),
          Text(session.focus.of(language), style: muted),
          const SizedBox(height: 14),
          Semantics(
            label: progress,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(3),
              child: LinearProgressIndicator(
                value: session.drillsDone / session.drillsTotal,
                minHeight: 6,
                color: colors.accentText,
                backgroundColor: colors.border,
              ),
            ),
          ),
          const SizedBox(height: 8),
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            spacing: 12,
            children: [
              ExcludeSemantics(child: Text(progress, style: muted)),
              Text(t.trainingMinutes(session.minutes), style: muted),
            ],
          ),
          const SizedBox(height: 16),
          MainButton(t.trainingContinue, onPressed: onContinue),
        ],
      ),
    );
  }
}

class _DrillRow extends StatelessWidget {
  const _DrillRow({
    required this.drill,
    required this.language,
    required this.onTap,
  });

  final Drill drill;
  final String language;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    return MergeSemantics(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: ExcludeSemantics(
                  child: Image.asset(
                    drill.image,
                    width: 72,
                    height: 56,
                    fit: BoxFit.cover,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      drill.title.of(language),
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        height: 1.25,
                      ),
                    ),
                    const SizedBox(height: 4),
                    // Words and an icon: the state does not rest on colour.
                    Wrap(
                      spacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(
                          t.trainingMinutes(drill.minutes),
                          style: TextStyle(
                            color: colors.secondary,
                            fontSize: 13,
                          ),
                        ),
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              drill.done
                                  ? Icons.check_circle_rounded
                                  : Icons.radio_button_unchecked,
                              size: 16,
                              color: drill.done
                                  ? colors.accentText
                                  : colors.secondary,
                            ),
                            const SizedBox(width: 4),
                            Flexible(
                              child: Text(
                                drill.done
                                    ? t.trainingDone
                                    : t.trainingNotStarted,
                                style: TextStyle(
                                  color: colors.secondary,
                                  fontSize: 13,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, color: colors.secondary),
            ],
          ),
        ),
      ),
    );
  }
}
