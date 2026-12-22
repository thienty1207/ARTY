import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/progress/progress_data.dart';
import 'package:arty/features/shell/analysis_row.dart';
import 'package:arty/features/shell/app_sheet.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/home_score.dart';
import 'package:arty/features/shell/tab_page.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// The Progress tab. It shows only measurements that exist: a release build has none yet, so it
/// says how to start, never a score or a zero.
class ProgressScreen extends ConsumerWidget {
  const ProgressScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    final overview = ref.watch(homeProvider);

    return TabPage(
      tab: AppTab.progress,
      title: t.homeProgress,
      children: overview.when(
        loading: () => [LinearProgressIndicator(color: colors.accentText)],
        error: (_, _) => [
          Text(t.homeFailed, style: TextStyle(color: colors.secondary)),
          TextButton(
            onPressed: () => ref.invalidate(homeProvider),
            child: Text(t.stateRetry),
          ),
        ],
        data: (data) {
          final skill = data.skill;
          if (skill == null && data.recent.isEmpty) {
            return [
              EmptyState(
                icon: Icons.bar_chart_rounded,
                title: t.progressEmptyTitle,
                body: t.progressEmptyBody,
                action: t.homeNewAnalysis,
                onAction: () => context.go(AppTab.analyze.path),
              ),
            ];
          }
          final breakdown = ref.watch(skillBreakdownProvider);
          return [
            if (skill != null)
              _Score(skill)
            else
              Text(t.homeNoScore, style: TextStyle(color: colors.secondary)),
            if (breakdown.isNotEmpty) ...[
              const SizedBox(height: 24),
              SectionTitle(t.progressBreakdown),
              const SizedBox(height: 8),
              for (final MapEntry(:key, :value) in breakdown.entries)
                _SkillBar(_skillName(t, key), value),
            ],
            if (data.recent.isNotEmpty) ...[
              const SizedBox(height: 24),
              SectionTitle(t.progressHistory),
              for (final (index, row) in data.recent.indexed) ...[
                if (index > 0) Divider(color: colors.border, height: 1),
                AnalysisRow(
                  row,
                  colors: colors,
                  onTap: () => showAnalysisDetails(
                    context,
                    row,
                    demo: data.demo,
                    colors: colors,
                  ),
                ),
              ],
            ],
            if (data.demo) ...[
              const SizedBox(height: 16),
              sheetNote(t.homeDemo, colors),
            ],
          ];
        },
      ),
    );
  }

  static String _skillName(AppLocalizations t, SkillArea area) =>
      switch (area) {
        SkillArea.shooting => t.homeShooting,
        SkillArea.dribbling => t.homeDribbling,
        SkillArea.passing => t.progressPassing,
        SkillArea.firstTouch => t.progressFirstTouch,
      };
}

class _Score extends StatelessWidget {
  const _Score(this.trend);
  final SkillTrend trend;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    final label = TextStyle(color: colors.secondary, fontSize: 12);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          t.homeScore,
          style: const TextStyle(
            fontSize: 19,
            fontWeight: FontWeight.w700,
            height: 1.2,
          ),
        ),
        const SizedBox(height: 6),
        Wrap(
          crossAxisAlignment: WrapCrossAlignment.end,
          alignment: WrapAlignment.spaceBetween,
          spacing: 12,
          children: [
            ScoreValue(
              trend.score,
              large: true,
              color: colors.text,
              mutedColor: colors.secondary,
            ),
            TrendDelta(
              trend,
              color: colors.accentText,
              mutedColor: colors.secondary,
            ),
          ],
        ),
        const SizedBox(height: 12),
        SizedBox(
          height: 160,
          child: ScoreChart(
            trend.values,
            color: colors.accentText,
            gridColor: colors.border,
          ),
        ),
        const SizedBox(height: 6),
        // The time axis: oldest on the left, newest on the right.
        Row(
          children: [
            Expanded(child: Text(t.progressFourWeeksAgo, style: label)),
            Expanded(
              child: Text(
                t.progressTwoWeeksAgo,
                textAlign: TextAlign.center,
                style: label,
              ),
            ),
            Expanded(
              child: Text(
                t.progressNow,
                textAlign: TextAlign.end,
                style: label,
              ),
            ),
          ],
        ),
      ],
    );
  }
}

/// A skill with its number written out; the bar only repeats it.
class _SkillBar extends StatelessWidget {
  const _SkillBar(this.name, this.value);
  final String name;
  final int value;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: MergeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(name, style: const TextStyle(fontSize: 15)),
                ),
                Text(
                  '$value',
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            ExcludeSemantics(
              child: ClipRRect(
                borderRadius: BorderRadius.circular(3),
                child: LinearProgressIndicator(
                  value: value / 100,
                  minHeight: 6,
                  color: colors.accentText,
                  backgroundColor: colors.border,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
