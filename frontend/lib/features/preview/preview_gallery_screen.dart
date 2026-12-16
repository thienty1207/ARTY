import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/qr_view.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Debug-only index of screens and synthetic states, plus the LAN address and QR for a phone.
class PreviewGalleryScreen extends StatelessWidget {
  const PreviewGalleryScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        leading: BackButton(onPressed: () => context.go('/')),
        title: const Text('Preview gallery'),
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(Space.l),
          children: [
            Text(
              'Debug build only. Synthetic data and fake adapters; no real service is called.',
              style: text.bodyMedium,
            ),
            const SizedBox(height: Space.l),
            const _Section('Screens'),
            _Tile(
              'Home (app shell)',
              Icons.home_outlined,
              () => context.go('/'),
            ),
            _Tile(
              'Not found',
              Icons.report_gmailerrorred_outlined,
              () => context.go('/__preview/missing-example'),
            ),
            const SizedBox(height: Space.l),
            const _Section('States'),
            for (final scenario in PreviewScenario.values)
              _Tile('State · ${scenario.name}', switch (scenario) {
                PreviewScenario.loading => Icons.hourglass_empty,
                PreviewScenario.empty => Icons.inbox_outlined,
                PreviewScenario.error => Icons.error_outline,
                PreviewScenario.success => Icons.check_circle_outline,
              }, () => context.go(previewStatePath(scenario))),
            const SizedBox(height: Space.l),
            const _Section('Tools'),
            _Tile(
              'State probe (Hot Reload check)',
              Icons.bolt_outlined,
              () => context.go(kPreviewProbePath),
            ),
            const SizedBox(height: Space.l),
            const _Section('Open on a phone (same Wi-Fi)'),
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
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(Space.l),
        child: hasUrl
            ? Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Scan with the phone camera, or type the address.',
                  ),
                  const SizedBox(height: Space.m),
                  Center(child: QrView(data: kPreviewLanUrl)),
                  const SizedBox(height: Space.m),
                  SelectableText(kPreviewLanUrl),
                  const SizedBox(height: Space.s),
                  const Text(
                    'Local network only. Never expose this port to the Internet.',
                  ),
                ],
              )
            : const Text(
                'No LAN address was passed. Start the preview with scripts/preview.ps1 to show '
                'the address and QR code here.',
              ),
      ),
    );
  }
}
