import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/home_score.dart';
import 'package:arty/features/shell/promotion_carousel.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

const _title = TextStyle(
  color: HomeColors.primary,
  fontSize: 21,
  fontWeight: FontWeight.w700,
  height: 1.2,
);
const _secondary = TextStyle(
  color: HomeColors.secondary,
  fontSize: 14,
  height: 1.3,
);
const _maxWidth = 510.0;
const _wordmarkWeight = [
  Shadow(color: HomeColors.primary, offset: Offset(1.5, 0)),
  Shadow(color: HomeColors.primary, offset: Offset(-1.5, 0)),
  Shadow(color: HomeColors.primary, offset: Offset(0, 1)),
  Shadow(color: HomeColors.primary, offset: Offset(0, -1)),
];

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final data = ref.watch(homeProvider);
    return Theme(
      data: buildTheme(Brightness.dark),
      child: Builder(
        builder: (context) {
          final t = AppLocalizations.of(context);
          void analyze() => context.push('/analysis/new');
          void unavailable(String title) => _sheet(
            context,
            title,
            Text(t.homeNotAvailable, style: _secondary),
          );
          void profile() => unavailable(t.homeProfile);
          return Scaffold(
            backgroundColor: HomeColors.background,
            bottomNavigationBar: _HomeNav(
              onAnalyze: analyze,
              onProfile: profile,
              onTraining: () => unavailable(t.homeTraining),
              onProgress: () {
                final skill = data.value?.skill;
                _sheet(
                  context,
                  t.homeProgress,
                  skill == null ? Text(t.homeNoScore) : HomeScore(skill),
                );
              },
            ),
            body: SafeArea(
              bottom: false,
              child: SingleChildScrollView(
                primary: true,
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: _maxWidth),
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          _Header(avatar: data.value?.avatar, profile: profile),
                          const SizedBox(height: 16),
                          _AnalyzeButton(analyze),
                          const SizedBox(height: 22),
                          data.when(
                            loading: () => const LinearProgressIndicator(
                              color: HomeColors.lime,
                            ),
                            error: (_, _) => Column(
                              children: [
                                Text(t.homeFailed, style: _secondary),
                                TextButton(
                                  onPressed: () => ref.invalidate(homeProvider),
                                  child: Text(t.stateRetry),
                                ),
                              ],
                            ),
                            data: (value) => _Overview(value),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.avatar, required this.profile});
  final String? avatar;
  final VoidCallback profile;
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    return Row(
      children: [
        Expanded(
          child: Align(
            alignment: Alignment.centerLeft,
            child: GestureDetector(
              onLongPress: kPreviewEnabled
                  ? () => showHomePreviewTools(context)
                  : null,
              child: Semantics(
                header: true,
                container: true,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Transform(
                    alignment: Alignment.centerLeft,
                    transform: Matrix4.skewX(-.38)
                      ..scaleByDouble(1.18, 1, 1, 1),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const SizedBox(width: 9),
                        Container(
                          width: 10,
                          height: 27,
                          color: HomeColors.lime,
                        ),
                        const SizedBox(width: 7),
                        Text(
                          t.appTitle,
                          textScaler: TextScaler.noScaling,
                          style: const TextStyle(
                            fontSize: 36,
                            height: 1,
                            letterSpacing: .1,
                            shadows: _wordmarkWeight,
                            color: HomeColors.primary,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                        const SizedBox(width: 34),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
        IconButton(
          tooltip: t.homeAlerts,
          onPressed: () => _sheet(
            context,
            t.homeAlerts,
            Text(t.homeNoAlerts, style: _secondary),
          ),
          icon: const Icon(
            Icons.notifications_none_rounded,
            color: HomeColors.primary,
            size: 28,
          ),
        ),
        const SizedBox(width: 5),
        IconButton(
          tooltip: t.homeProfile,
          padding: EdgeInsets.zero,
          onPressed: profile,
          icon: avatar != null
              ? ClipOval(
                  child: Image.asset(
                    avatar!,
                    width: 44,
                    height: 44,
                    fit: BoxFit.cover,
                  ),
                )
              : const Icon(
                  Icons.account_circle_outlined,
                  size: 36,
                  color: HomeColors.primary,
                ),
        ),
      ],
    );
  }
}

class _AnalyzeButton extends StatelessWidget {
  const _AnalyzeButton(this.analyze);
  final VoidCallback analyze;
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    return FilledButton(
      key: const ValueKey('home-analyze'),
      onPressed: analyze,
      style: FilledButton.styleFrom(
        backgroundColor: HomeColors.lime,
        foregroundColor: HomeColors.ink,
        minimumSize: const Size(0, 58),
        visualDensity: VisualDensity.standard,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
      child: Row(
        children: [
          const Icon(Icons.videocam_outlined, size: 36, color: HomeColors.ink),
          const SizedBox(width: 14),
          Expanded(
            child: Text(
              t.homeNewAnalysis,
              style: const TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.w800,
                shadows: [
                  Shadow(color: HomeColors.ink, offset: Offset(.55, 0)),
                ],
                height: 1.18,
              ),
            ),
          ),
          const Icon(Icons.north_east_rounded, size: 26, color: HomeColors.ink),
        ],
      ),
    );
  }
}

class _Overview extends StatelessWidget {
  const _Overview(this.data);
  final HomeData data;
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    void details(AnalysisSummary row) {
      _sheet(
        context,
        _name(t, row),
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Thumbnail(row, play: false),
            const SizedBox(height: 14),
            ScoreValue(row.score),
            Text(_date(t, row.time), style: _secondary),
            if (data.demo) Text(t.homeDemo, style: _secondary),
          ],
        ),
      );
    }

    void history() => _sheet(
      context,
      t.homeHistory,
      Column(
        children: [
          for (final row in data.recent) _Result(row, () => details(row)),
        ],
      ),
    );
    void promo(Promotion item) => _sheet(
      context,
      '${item.title} ${item.highlight}',
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(16),
            child: Image.asset(item.image, fit: BoxFit.cover),
          ),
          if (data.demo)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Text(t.homeDemo, style: _secondary),
            ),
        ],
      ),
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (data.skill case final skill?) ...[
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 3),
            child: HomeScore(skill),
          ),
          const SizedBox(height: 20),
        ],
        if (data.promos.isNotEmpty) ...[
          PromotionCarousel(items: data.promos, onOpen: promo),
          const SizedBox(height: 6),
        ],
        Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Semantics(header: true, child: Text(t.homeRecent, style: _title)),
            if (data.recent.isNotEmpty)
              TextButton(
                onPressed: history,
                style: TextButton.styleFrom(
                  foregroundColor: HomeColors.lime,
                  padding: const EdgeInsets.only(left: 8),
                ),
                child: Text(
                  t.homeAll,
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
          ],
        ),
        if (data.recent.isEmpty) ...[
          const SizedBox(height: 16),
          Text(t.homeEmptyTitle),
          const SizedBox(height: 6),
          Text(t.homeEmptyBody, style: _secondary),
        ],
        for (final (index, row) in data.recent.take(2).indexed) ...[
          if (index > 0)
            const Divider(color: HomeColors.line, height: 1, thickness: 1),
          _Result(row, () => details(row)),
        ],
      ],
    );
  }
}

String _name(AppLocalizations t, AnalysisSummary item) =>
    switch (item.technique) {
      Technique.shooting => t.homeShooting,
      Technique.dribbling => t.homeDribbling,
    };

String _date(AppLocalizations t, DateTime time) {
  final now = DateTime.now();
  final day = DateUtils.isSameDay(time, now)
      ? t.homeToday
      : DateUtils.isSameDay(time, DateTime(now.year, now.month, now.day - 1))
      ? t.homeYesterday
      : DateFormat.MMMd(t.localeName).format(time);
  return '$day, ${DateFormat.Hm(t.localeName).format(time)}';
}

class _Thumbnail extends StatelessWidget {
  const _Thumbnail(this.row, {this.play = true});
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

class _Result extends StatelessWidget {
  const _Result(this.row, this.open);
  final AnalysisSummary row;
  final VoidCallback open;
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    return InkWell(
      onTap: open,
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
                  child: _Thumbnail(row),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(_name(t, row), style: _title.copyWith(fontSize: 18)),
                      const SizedBox(height: 4),
                      Text(_date(t, row.time), style: _secondary),
                      if (compact)
                        FittedBox(
                          fit: BoxFit.scaleDown,
                          child: ScoreValue(row.score),
                        ),
                    ],
                  ),
                ),
                if (!compact) ScoreValue(row.score),
                const SizedBox(width: 5),
                const Icon(
                  Icons.chevron_right_rounded,
                  color: HomeColors.primary,
                  size: 23,
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}

void _sheet(BuildContext context, String title, Widget body) {
  showModalBottomSheet<void>(
    context: context,
    useSafeArea: true,
    isScrollControlled: true,
    constraints: BoxConstraints(
      maxWidth: _maxWidth,
      maxHeight: MediaQuery.sizeOf(context).height * .85,
    ),
    backgroundColor: HomeColors.background,
    builder: (context) => SafeArea(
      top: false,
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 28),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(child: Text(title, style: _title)),
                CloseButton(onPressed: () => Navigator.pop(context)),
              ],
            ),
            const SizedBox(height: 12),
            body,
          ],
        ),
      ),
    ),
  );
}

class _HomeNav extends StatelessWidget {
  const _HomeNav({
    required this.onAnalyze,
    required this.onTraining,
    required this.onProgress,
    required this.onProfile,
  });
  final VoidCallback onAnalyze, onTraining, onProgress, onProfile;
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final tabs = [
      (
        Icons.home_outlined,
        t.homeTab,
        () {
          final scroll = PrimaryScrollController.maybeOf(context);
          if (scroll != null && scroll.hasClients) {
            scroll.animateTo(
              0,
              duration: const Duration(milliseconds: 220),
              curve: Curves.easeOut,
            );
          }
        },
      ),
      (Icons.photo_camera_outlined, t.homeAnalyze, onAnalyze),
      (Icons.fitness_center_rounded, t.homeTraining, onTraining),
      (Icons.bar_chart_rounded, t.homeProgress, onProgress),
      (Icons.person_outline_rounded, t.homeProfile, onProfile),
    ];
    return DecoratedBox(
      decoration: const BoxDecoration(
        border: Border(top: BorderSide(color: HomeColors.line)),
      ),
      child: SafeArea(
        top: false,
        child: Align(
          heightFactor: 1,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: _maxWidth),
            child: Row(
              children: [
                for (final (index, (icon, label, action)) in tabs.indexed)
                  Expanded(
                    child: Semantics(
                      selected: index == 0,
                      button: true,
                      child: InkWell(
                        onTap: action,
                        child: Padding(
                          padding: const EdgeInsets.symmetric(
                            vertical: 10,
                            horizontal: 2,
                          ),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                icon,
                                size: 27,
                                color: index == 0
                                    ? HomeColors.lime
                                    : HomeColors.secondary,
                              ),
                              const SizedBox(height: 3),
                              Text(
                                label,
                                textAlign: TextAlign.center,
                                style: TextStyle(
                                  fontSize: 12,
                                  height: 1.1,
                                  fontWeight: FontWeight.w600,
                                  color: index == 0
                                      ? HomeColors.lime
                                      : HomeColors.secondary,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
