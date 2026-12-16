import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// The four states every screen must handle (DESIGN.md §5). Product screens reuse these so that
/// loading, empty, error and success look the same everywhere.
enum ViewState { loading, empty, error, success }

class StateView extends StatelessWidget {
  const StateView.loading({super.key})
    : state = ViewState.loading,
      onRetry = null,
      successChild = null;

  const StateView.empty({super.key})
    : state = ViewState.empty,
      onRetry = null,
      successChild = null;

  const StateView.error({super.key, this.onRetry})
    : state = ViewState.error,
      successChild = null;

  const StateView.success({super.key, required Widget this.successChild})
    : state = ViewState.success,
      onRetry = null;

  final ViewState state;
  final VoidCallback? onRetry;
  final Widget? successChild;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    switch (state) {
      case ViewState.success:
        return successChild!;
      case ViewState.loading:
        return _Message(
          leading: const SizedBox(
            width: 32,
            height: 32,
            child: CircularProgressIndicator(strokeWidth: 3),
          ),
          title: l10n.stateLoadingTitle,
          body: l10n.stateLoadingBody,
        );
      case ViewState.empty:
        return _Message(
          leading: Icon(
            Icons.video_library_outlined,
            size: 40,
            color: scheme.onSurfaceVariant,
          ),
          title: l10n.stateEmptyTitle,
          body: l10n.stateEmptyBody,
        );
      case ViewState.error:
        return _Message(
          leading: Icon(Icons.error_outline, size: 40, color: scheme.error),
          title: l10n.stateErrorTitle,
          body: l10n.stateErrorBody,
          action: onRetry == null
              ? null
              : OutlinedButton(
                  onPressed: onRetry,
                  child: Text(l10n.stateRetry),
                ),
        );
    }
  }
}

class _Message extends StatelessWidget {
  const _Message({
    required this.leading,
    required this.title,
    required this.body,
    this.action,
  });

  final Widget leading;
  final String title;
  final String body;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(Space.xl),
        child: Semantics(
          container: true,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              leading,
              const SizedBox(height: Space.l),
              Text(title, style: text.titleMedium, textAlign: TextAlign.center),
              const SizedBox(height: Space.s),
              Text(
                body,
                style: text.bodyMedium?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
                textAlign: TextAlign.center,
              ),
              if (action != null) ...[const SizedBox(height: Space.l), action!],
            ],
          ),
        ),
      ),
    );
  }
}
