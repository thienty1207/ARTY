import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/app_sheet.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/home_score.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// One past analysis, as Home, Analyze and Progress show it. All three read the same
/// [homeProvider] data: there is no second history.
class AnalysisRow extends StatelessWidget {
  const AnalysisRow(this.row, {super.key, required this.onTap, this.colors});
  final AnalysisSummary row;
  final VoidCallback onTap;

  /// Home's dark palette when not given.
  final MainColors? colors;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final colors = this.colors ?? MainColors.dark;
    final score = ScoreValue(
      row.score,
      color: colors.text,
      mutedColor: colors.secondary,
    );
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: LayoutBuilder(
          builder: (context, box) {
            final compact =
                box.maxWidth <
                336 * MediaQuery.textScalerOf(context).scale(14) / 14;
            return Row(
              children: [
                SizedBox(
                  width: box.maxWidth * (compact ? .31 : .345),
                  child: AnalysisThumbnail(row),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        techniqueName(t, row),
                        style: TextStyle(
                          color: colors.text,
                          fontSize: 18,
                          fontWeight: FontWeight.w700,
                          height: 1.2,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        analysisDate(t, row.time),
                        style: TextStyle(
                          color: colors.secondary,
                          fontSize: 14,
                          height: 1.3,
                        ),
                      ),
                      if (compact)
                        FittedBox(fit: BoxFit.scaleDown, child: score),
                    ],
                  ),
                ),
                if (!compact) score,
                const SizedBox(width: 5),
                Icon(Icons.chevron_right_rounded, color: colors.text, size: 23),
              ],
            );
          },
        ),
      ),
    );
  }
}

class AnalysisThumbnail extends StatelessWidget {
  const AnalysisThumbnail(this.row, {super.key, this.play = true});
  final AnalysisSummary row;
  final bool play;

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(12),
    child: AspectRatio(
      aspectRatio: 1.68,
      child: Stack(
        fit: StackFit.expand,
        children: [
          Image.asset(
            row.image,
            fit: BoxFit.cover,
            alignment: row.technique == Technique.dribbling
                ? const Alignment(0, .04)
                : const Alignment(0, .16),
          ),
          if (play)
            Positioned(
              right: 5,
              bottom: 5,
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: HomeColors.overlay,
                  borderRadius: BorderRadius.circular(7),
                ),
                child: const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 3, vertical: 1),
                  child: Icon(
                    Icons.play_arrow_rounded,
                    color: HomeColors.primary,
                    size: 20,
                  ),
                ),
              ),
            ),
        ],
      ),
    ),
  );
}

String techniqueName(AppLocalizations t, AnalysisSummary item) =>
    switch (item.technique) {
      Technique.shooting => t.homeShooting,
      Technique.dribbling => t.homeDribbling,
    };

String analysisDate(AppLocalizations t, DateTime time) {
  final now = DateTime.now();
  final day = DateUtils.isSameDay(time, now)
      ? t.homeToday
      : DateUtils.isSameDay(time, DateTime(now.year, now.month, now.day - 1))
      ? t.homeYesterday
      : DateFormat.MMMd(t.localeName).format(time);
  return '$day, ${DateFormat.Hm(t.localeName).format(time)}';
}

/// What there is to see about one past analysis until analysis details exist (SPEC-012).
void showAnalysisDetails(
  BuildContext context,
  AnalysisSummary row, {
  required bool demo,
  required MainColors colors,
}) {
  final t = AppLocalizations.of(context);
  showAppSheet(
    context,
    techniqueName(t, row),
    colors: colors,
    Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AnalysisThumbnail(row, play: false),
        const SizedBox(height: 14),
        ScoreValue(row.score, color: colors.text, mutedColor: colors.secondary),
        sheetNote(analysisDate(t, row.time), colors),
        if (demo) sheetNote(t.homeDemo, colors),
      ],
    ),
  );
}
