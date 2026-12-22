import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/tab_reselect.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// The common frame of a main screen: a title, then the content in one centred column that
/// scrolls. No app bar and no back arrow: a tab root has nowhere to go back to.
class TabPage extends StatelessWidget {
  const TabPage({
    super.key,
    required this.tab,
    required this.children,
    this.title,
    this.subtitle,
  });

  final AppTab tab;

  /// The page heading; `null` when the content brings its own (Profile).
  final String? title;
  final String? subtitle;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: systemOverlayFor(Theme.of(context).brightness),
      child: ScrollTopOnReselect(
        tab: tab,
        child: Scaffold(
          backgroundColor: colors.background,
          body: SafeArea(
            bottom: false,
            child: SingleChildScrollView(
              primary: true,
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: kMainMaxWidth),
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
                    child: DefaultTextStyle.merge(
                      style: TextStyle(color: colors.text),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (title case final title?) ...[
                            Semantics(
                              header: true,
                              child: Text(
                                title,
                                style: TextStyle(
                                  color: colors.text,
                                  fontSize: 26,
                                  fontWeight: FontWeight.w800,
                                  height: 1.2,
                                ),
                              ),
                            ),
                            if (subtitle case final subtitle?) ...[
                              const SizedBox(height: 4),
                              Text(
                                subtitle,
                                style: TextStyle(
                                  color: colors.secondary,
                                  fontSize: 14,
                                  height: 1.3,
                                ),
                              ),
                            ],
                            const SizedBox(height: 20),
                          ],
                          ...children,
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// A section heading of a main screen, with an optional action on the same line.
class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key, this.action, this.onAction});

  final String text;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return Wrap(
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Semantics(
          header: true,
          child: Text(
            text,
            style: TextStyle(
              color: colors.text,
              fontSize: 19,
              fontWeight: FontWeight.w700,
              height: 1.2,
            ),
          ),
        ),
        if (action case final action?)
          TextButton(
            onPressed: onAction,
            style: TextButton.styleFrom(
              foregroundColor: colors.accentText,
              padding: const EdgeInsets.only(left: 8),
            ),
            child: Text(
              action,
              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
            ),
          ),
      ],
    );
  }
}

/// A flat card: a surface with a hairline edge, no shadow.
class MainCard extends StatelessWidget {
  const MainCard({super.key, required this.child, this.padding});

  final Widget child;
  final EdgeInsetsGeometry? padding;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return Material(
      color: colors.surface,
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: colors.border),
      ),
      child: padding == null ? child : Padding(padding: padding!, child: child),
    );
  }
}

/// The one call to action of a main screen.
class MainButton extends StatelessWidget {
  const MainButton(this.label, {super.key, required this.onPressed});

  final String label;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return FilledButton(
      onPressed: onPressed,
      style: FilledButton.styleFrom(
        backgroundColor: colors.accent,
        foregroundColor: colors.onAccent,
        minimumSize: const Size(48, 52),
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        side: BorderSide(color: colors.accentOutline, width: 1.5),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
      ),
      child: Text(label, textAlign: TextAlign.center),
    );
  }
}

/// What a screen shows before there is anything real to show: a picture, what will appear and
/// the way to start. Never invented numbers.
class EmptyState extends StatelessWidget {
  const EmptyState({
    super.key,
    required this.icon,
    required this.title,
    required this.body,
    required this.action,
    required this.onAction,
  });

  final IconData icon;
  final String title;
  final String body;
  final String action;
  final VoidCallback onAction;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 32),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Icon(icon, size: 64, color: colors.accentText),
          const SizedBox(height: 16),
          Semantics(
            header: true,
            child: Text(
              title,
              textAlign: TextAlign.center,
              style: TextStyle(
                color: colors.text,
                fontSize: 20,
                fontWeight: FontWeight.w700,
                height: 1.25,
              ),
            ),
          ),
          const SizedBox(height: 8),
          Text(
            body,
            textAlign: TextAlign.center,
            style: TextStyle(
              color: colors.secondary,
              fontSize: 15,
              height: 1.4,
            ),
          ),
          const SizedBox(height: 24),
          MainButton(action, onPressed: onAction),
        ],
      ),
    );
  }
}
