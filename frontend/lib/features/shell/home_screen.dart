import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/features/shell/analysis_row.dart';
import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_sheet.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/home_score.dart';
import 'package:arty/features/shell/promotion_carousel.dart';
import 'package:arty/features/shell/tab_reselect.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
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
          void analyze() => context.go(AppTab.analyze.path);
          void profile() => context.go(AppTab.profile.path);
          // Dark under the status bar whatever the phone's theme, so its icons are light.
          return AnnotatedRegion<SystemUiOverlayStyle>(
            value: systemOverlayFor(
              Brightness.dark,
              navigationBarColor: HomeColors.background,
            ),
            child: ScrollTopOnReselect(
              tab: AppTab.home,
              child: Scaffold(
                backgroundColor: HomeColors.background,
                body: SafeArea(
                  bottom: false,
                  child: SingleChildScrollView(
                    primary: true,
                    child: Center(
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(
                          maxWidth: kMainMaxWidth,
                        ),
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              _Header(
                                avatar: data.value?.avatar,
                                profile: profile,
                              ),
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
                                      onPressed: () =>
                                          ref.invalidate(homeProvider),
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
              // A developer's shortcut, not something to announce or to give a tap target.
              excludeFromSemantics: true,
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
          onPressed: () => showAppSheet(
            context,
            t.homeAlerts,
            sheetNote(t.homeNoAlerts, MainColors.dark),
            colors: MainColors.dark,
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
    void details(AnalysisSummary row) => showAnalysisDetails(
      context,
      row,
      demo: data.demo,
      colors: MainColors.dark,
    );

    void promo(Promotion item) => showAppSheet(
      context,
      '${item.title} ${item.highlight}',
      colors: MainColors.dark,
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
                onPressed: () => context.go(AppTab.progress.path),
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
          AnalysisRow(row, onTap: () => details(row)),
        ],
      ],
    );
  }
}
