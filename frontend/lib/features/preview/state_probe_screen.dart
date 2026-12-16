import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/preview_strings.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Debug-only screen with two kinds of state, used to prove what Hot Reload keeps:
/// a `State` field and a Riverpod provider. Hot Restart and a browser refresh reset both.
class StateProbeScreen extends ConsumerStatefulWidget {
  const StateProbeScreen({super.key});

  @override
  ConsumerState<StateProbeScreen> createState() => _StateProbeScreenState();
}

class _StateProbeScreenState extends ConsumerState<StateProbeScreen> {
  int _localCount = 0;

  // Edit this text while the app runs, then Hot Reload: the text changes, the counts stay.
  static const String _buildLabel = 'build A';

  @override
  Widget build(BuildContext context) {
    final providerCount = ref.watch(probeCounterProvider);
    final text = Theme.of(context).textTheme;
    final strings = PreviewStrings.of(context);
    return Scaffold(
      appBar: AppBar(
        leading: BackButton(onPressed: () => context.go(kPreviewGalleryPath)),
        title: Text(strings.probeTitle),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(Space.l),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                strings.probeLabel(_buildLabel),
                key: const Key('probe-label'),
                style: text.titleMedium,
              ),
              const SizedBox(height: Space.l),
              Text(
                strings.probeWidgetCount(_localCount),
                key: const Key('probe-local'),
              ),
              Text(
                strings.probeRiverpodCount(providerCount),
                key: const Key('probe-provider'),
              ),
              const SizedBox(height: Space.l),
              FilledButton(
                key: const Key('probe-increment'),
                onPressed: () {
                  setState(() => _localCount++);
                  ref.read(probeCounterProvider.notifier).increment();
                },
                child: Text(strings.probeIncrement),
              ),
              const SizedBox(height: Space.l),
              Text(strings.probeHelp, style: text.bodySmall),
            ],
          ),
        ),
      ),
    );
  }
}
