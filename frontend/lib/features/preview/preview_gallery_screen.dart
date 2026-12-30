import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/preview_strings.dart';
import 'package:arty/features/preview/video_input_scenarios.dart';
import 'package:arty/features/preview/qr_view.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Debug-only index of screens and synthetic states, plus the LAN address and QR for a phone.
class PreviewGalleryScreen extends StatelessWidget {
  const PreviewGalleryScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final strings = PreviewStrings.of(context);
    return Scaffold(
      appBar: AppBar(
        leading: BackButton(onPressed: () => context.go('/')),
        title: Text(strings.galleryTitle),
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(Space.l),
          children: [
            Text(strings.galleryIntro, style: text.bodyMedium),
            const SizedBox(height: Space.l),
            _Section(strings.sectionScreens),
            _Tile(strings.tileHome, Icons.home_outlined, () => context.go('/')),
            _Tile(
              strings.tileNotFound,
              Icons.report_gmailerrorred_outlined,
              () => context.go('/__preview/missing-example'),
            ),
            const SizedBox(height: Space.l),
            _Section(strings.sectionStates),
            for (final scenario in PreviewScenario.values)
              _Tile(strings.stateTitle(scenario), switch (scenario) {
                PreviewScenario.loading => Icons.hourglass_empty,
                PreviewScenario.empty => Icons.inbox_outlined,
                PreviewScenario.error => Icons.error_outline,
                PreviewScenario.success => Icons.check_circle_outline,
              }, () => context.go(previewStatePath(scenario))),
            const SizedBox(height: Space.l),
            _Section(strings.sectionVideoInput),
            _Tile(
              strings.tileRealVideoInput,
              Icons.video_library_outlined,
              () => context.go('/analysis/new'),
            ),
            for (final scenario in VideoInputScenario.values)
              _Tile(
                strings.videoInputScenario(scenario),
                Icons.movie_filter_outlined,
                () => context.go(previewVideoInputPath(scenario)),
              ),
            const SizedBox(height: Space.l),
            _Section(strings.sectionPersonSelection),
            for (final scenario in PersonScenario.values)
              _Tile(
                strings.personScenario(scenario),
                Icons.person_search_outlined,
                () => context.go(previewPersonPath(scenario)),
              ),
            const SizedBox(height: Space.l),
            _Section(strings.sectionTools),
            _Tile(
              strings.tileProbe,
              Icons.bolt_outlined,
              () => context.go(kPreviewProbePath),
            ),
            const SizedBox(height: Space.l),
            _Section(strings.sectionPhone),
            const _LanCard(),
          ],
        ),
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section(this.label);

  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: Space.s),
    child: Semantics(
      container: true,
      header: true,
      child: Text(label, style: Theme.of(context).textTheme.titleMedium),
    ),
  );
}

class _Tile extends StatelessWidget {
  const _Tile(this.label, this.icon, this.onTap);

  final String label;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: Space.s),
    child: Card(
      child: ListTile(
        minTileHeight: 48,
        leading: Icon(icon),
        title: Text(label),
        trailing: const Icon(Icons.chevron_right),
        onTap: onTap,
      ),
    ),
  );
}

class _LanCard extends StatelessWidget {
  const _LanCard();

  @override
  Widget build(BuildContext context) {
    final hasUrl = kPreviewLanUrl.isNotEmpty;
    final strings = PreviewStrings.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(Space.l),
        child: hasUrl
            ? Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(strings.lanScan),
                  const SizedBox(height: Space.m),
                  Center(child: QrView(data: kPreviewLanUrl)),
                  const SizedBox(height: Space.m),
                  SelectableText(kPreviewLanUrl),
                  const SizedBox(height: Space.s),
                  Text(strings.lanLocalOnly),
                ],
              )
            : Text(strings.lanNone),
      ),
    );
  }
}
