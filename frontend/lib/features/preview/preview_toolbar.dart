import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:device_preview/device_preview.dart';
import 'package:device_preview/presets.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Debug-only controls drawn over the running app, driven by [DevicePreviewController]:
/// device preset, orientation, Light/Dark, English/Vietnamese and text scale. They do not depend
/// on the DevTools panel, so they work in Brave and in a phone browser alike.
class PreviewToolbarHost extends StatefulWidget {
  const PreviewToolbarHost({
    super.key,
    required this.child,
    required this.router,
  });

  final Widget child;

  /// Passed in because this widget sits above the router, where `context.go` cannot find it.
  final GoRouter router;

  @override
  State<PreviewToolbarHost> createState() => _PreviewToolbarHostState();
}

class _PreviewToolbarHostState extends State<PreviewToolbarHost> {
  bool _open = false;

  @override
  void initState() {
    super.initState();
    // Wide browser windows start as an iPhone so the phone layout is the first thing reviewed;
    // a phone browser keeps its own (real) screen.
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final controller = DevicePreview.maybeController;
      if (controller == null || controller.simulation?.presetId != null) return;
      if (controller.realDevice.logicalSize.width >= 700) {
        await controller.applyPreset(DevicePresets.iPhone16);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Positioned.fill(child: widget.child),
        Positioned(
          top: 0,
          right: 0,
          child: SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(Space.s),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Semantics(
                    container: true,
                    button: true,
                    excludeSemantics: true,
                    label: _open
                        ? 'Hide preview toolbar'
                        : 'Show preview toolbar',
                    child: Material(
                      color: const Color(0xFF22C55E),
                      shape: const StadiumBorder(),
                      child: InkWell(
                        customBorder: const StadiumBorder(),
                        onTap: () => setState(() => _open = !_open),
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(
                            minWidth: 48,
                            minHeight: 48,
                          ),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: Space.m,
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  _open ? Icons.close : Icons.tune,
                                  size: 22,
                                  color: const Color(0xFF101820),
                                ),
                                if (_open) ...[
                                  const SizedBox(width: Space.xs),
                                  const Text(
                                    'Close',
                                    style: TextStyle(
                                      color: Color(0xFF101820),
                                      fontWeight: FontWeight.w700,
                                      fontSize: 13,
                                    ),
                                  ),
                                ],
                              ],
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                  if (_open) ...[
                    const SizedBox(height: Space.s),
                    _Panel(router: widget.router),
                  ],
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

const _textScales = <double>[0.8, 1.0, 1.3, 1.6, 2.0];

const _devices = <(String, DevicePreset)>[
  ('iPhone SE', DevicePresets.iPhoneSe3),
  ('iPhone 16', DevicePresets.iPhone16),
  ('Pixel 10', DevicePresets.pixel10),
  ('Galaxy S25', DevicePresets.galaxyS25),
  ('iPad Air 11"', DevicePresets.iPadAir11M2),
  ('Galaxy Tab S11', DevicePresets.galaxyTabS11),
];

class _Panel extends StatelessWidget {
  const _Panel({required this.router});

  final GoRouter router;

  @override
  Widget build(BuildContext context) {
    final controller = DevicePreview.maybeController;
    final maxHeight = MediaQuery.sizeOf(context).height * 0.7;
    return ConstrainedBox(
      constraints: BoxConstraints(maxWidth: 340, maxHeight: maxHeight),
      child: Material(
        color: Theme.of(context).colorScheme.surface,
        elevation: 8,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: Theme.of(context).colorScheme.outline),
        ),
        clipBehavior: Clip.antiAlias,
        child: controller == null
            ? const Padding(
                padding: EdgeInsets.all(Space.l),
                child: Text('Device Preview is not active in this build.'),
              )
            : ListenableBuilder(
                listenable: controller,
                builder: (context, _) =>
                    _PanelBody(controller: controller, router: router),
              ),
      ),
    );
  }
}

class _PanelBody extends StatelessWidget {
  const _PanelBody({required this.controller, required this.router});

  final DevicePreviewController controller;
  final GoRouter router;

  @override
  Widget build(BuildContext context) {
    final simulation = controller.simulation;
    final presetId = simulation?.presetId;
    final orientation = simulation?.orientation ?? Orientation.portrait;
    final brightness = simulation?.platformBrightness;
    final language = simulation?.locales?.firstOrNull?.languageCode;
    final text = Theme.of(context).textTheme;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(Space.m),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text('Device', style: text.labelLarge),
          const SizedBox(height: Space.xs),
          Wrap(
            spacing: Space.s,
            runSpacing: Space.xs,
            children: [
              ChoiceChip(
                label: const Text('This screen'),
                selected: presetId == null,
                onSelected: (_) => controller.reset(),
              ),
              for (final (label, preset) in _devices)
                ChoiceChip(
                  label: Text(label),
                  selected: presetId == preset.id,
                  onSelected: (_) =>
                      controller.applyPreset(preset, orientation: orientation),
                ),
            ],
          ),
          const SizedBox(height: Space.m),
          Text('Orientation', style: text.labelLarge),
          const SizedBox(height: Space.xs),
          SegmentedButton<Orientation>(
            showSelectedIcon: false,
            segments: const [
              ButtonSegment(
                value: Orientation.portrait,
                label: Text('Portrait'),
              ),
              ButtonSegment(
                value: Orientation.landscape,
                label: Text('Landscape'),
              ),
            ],
            selected: {orientation},
            onSelectionChanged: presetId == null
                ? null
                : (value) => controller.setOrientation(value.first),
          ),
          const SizedBox(height: Space.m),
          Text('Theme', style: text.labelLarge),
          const SizedBox(height: Space.xs),
          SegmentedButton<Brightness?>(
            showSelectedIcon: false,
            segments: const [
              ButtonSegment(value: null, label: Text('System')),
              ButtonSegment(value: Brightness.light, label: Text('Light')),
              ButtonSegment(value: Brightness.dark, label: Text('Dark')),
            ],
            selected: {brightness},
            onSelectionChanged: (value) => controller.update(
              (s) => s.copyWith(platformBrightness: value.first),
            ),
          ),
          const SizedBox(height: Space.m),
          Text('Language', style: text.labelLarge),
          const SizedBox(height: Space.xs),
          SegmentedButton<String?>(
            showSelectedIcon: false,
            segments: const [
              ButtonSegment(value: null, label: Text('System')),
              ButtonSegment(value: 'en', label: Text('English')),
              ButtonSegment(value: 'vi', label: Text('Tiếng Việt')),
            ],
            selected: {language},
            onSelectionChanged: (value) => controller.update(
              (s) => s.copyWith(
                locales: value.first == null ? null : [Locale(value.first!)],
              ),
            ),
          ),
          const SizedBox(height: Space.m),
          Text('Text size', style: text.labelLarge),
          const SizedBox(height: Space.xs),
          // Buttons, not a Slider: this panel sits above the Navigator, so there is no Overlay.
          Wrap(
            spacing: Space.s,
            runSpacing: Space.xs,
            children: [
              ChoiceChip(
                label: const Text('Auto'),
                selected: simulation?.textScaleFactor == null,
                onSelected: (_) =>
                    controller.update((s) => s.copyWith(textScaleFactor: null)),
              ),
              for (final scale in _textScales)
                ChoiceChip(
                  label: Text('${(scale * 100).round()}%'),
                  selected: simulation?.textScaleFactor == scale,
                  onSelected: (_) => controller.update(
                    (s) => s.copyWith(textScaleFactor: scale),
                  ),
                ),
            ],
          ),
          const SizedBox(height: Space.m),
          const Divider(),
          Wrap(
            spacing: Space.s,
            children: [
              FilledButton.tonalIcon(
                onPressed: () => router.go(kPreviewGalleryPath),
                icon: const Icon(Icons.dashboard_customize_outlined),
                label: const Text('Gallery'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
