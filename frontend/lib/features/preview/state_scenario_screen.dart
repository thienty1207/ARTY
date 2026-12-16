import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/preview_strings.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:arty/shared/widgets/state_view.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Renders one synthetic scenario through the shared [StateView], using the fake repository.
class StateScenarioScreen extends StatelessWidget {
  const StateScenarioScreen({super.key, required this.scenario});

  final PreviewScenario scenario;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        leading: BackButton(onPressed: () => context.go(kPreviewGalleryPath)),
        title: Text(PreviewStrings.of(context).stateTitle(scenario)),
      ),
      body: SafeArea(child: _SampleItemsView(scenario: scenario)),
    );
  }
}

class _SampleItemsView extends ConsumerWidget {
  const _SampleItemsView({required this.scenario});

  final PreviewScenario scenario;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final items = ref.watch(sampleItemsProvider(scenario));
    return items.when(
      loading: () => const StateView.loading(),
      error: (error, stack) => StateView.error(
        onRetry: () => ref.invalidate(sampleItemsProvider(scenario)),
      ),
      data: (list) {
        if (list.isEmpty) return const StateView.empty();
        final l10n = AppLocalizations.of(context);
        return StateView.success(
          successChild: ListView(
            padding: const EdgeInsets.all(Space.l),
            children: [
              Text(
                l10n.stateSuccessTitle,
                style: Theme.of(context).textTheme.titleLarge,
              ),
              Text(l10n.stateSuccessBody(list.length)),
              const SizedBox(height: Space.l),
              for (final item in list)
                Padding(
                  padding: const EdgeInsets.only(bottom: Space.m),
                  child: Card(
                    child: ListTile(
                      title: Text(item.title),
                      subtitle: Text(item.detail),
                    ),
                  ),
                ),
            ],
          ),
        );
      },
    );
  }
}
