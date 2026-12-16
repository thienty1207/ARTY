import 'package:arty/core/router/app_router.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

class ArtyApp extends ConsumerWidget {
  const ArtyApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(routerProvider);
    return MaterialApp.router(
      onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
      debugShowCheckedModeBanner: false,
      routerConfig: router,
      theme: buildTheme(Brightness.light),
      darkTheme: buildTheme(Brightness.dark),
      themeMode: ThemeMode.system,
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      // Debug builds wrap the app with the preview toolbar; in release this returns the child.
      builder: (context, child) =>
          wrapWithPreviewToolbar(child ?? const SizedBox.shrink(), router),
    );
  }
}
