import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// Seconds of [time] written for the language of [texts], without a unit.
String secondsNumber(
  PersonSelectionTexts texts,
  Duration time, {
  int digits = 1,
}) => NumberFormat.decimalPatternDigits(
  locale: texts.localeName,
  decimalDigits: digits,
).format(time.inMicroseconds / Duration.microsecondsPerSecond);

/// The layout the steps share.
///
/// The actions stay at the bottom while the page is tall enough for them; on a short page, or with
/// very large text, they follow the content and scroll with it, so nothing is covered. A wide
/// landscape page puts the picture on the left and everything else on the right.
class PersonStepScaffold extends StatelessWidget {
  const PersonStepScaffold({
    super.key,
    this.title,
    required this.content,
    required this.actions,
    this.picture,
    this.onBack,
  });

  /// Title of the app bar: which video this is about. None for a step about both.
  final String? title;

  /// Builds the frame of the video no taller than the height given.
  final Widget Function(double maxHeight)? picture;

  /// Heading first, then whatever goes under the picture.
  final List<Widget> content;
  final List<Widget> actions;
  final VoidCallback? onBack;

  static const double _maxWidth = 960;
  static const double _textWidth = 560;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      leading: onBack == null ? null : BackButton(onPressed: onBack),
      title: title == null ? null : Text(title!),
    ),
    body: SafeArea(
      child: LayoutBuilder(
        builder: (context, page) {
          final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
          final picture = this.picture;
          final sideBySide =
              picture != null &&
              page.maxWidth > page.maxHeight &&
              page.maxWidth >= 560 &&
              page.maxWidth * 0.4 >= 150 * scale;
          final pinned = page.maxHeight >= 460 * math.max(1, scale);
          return Center(
            child: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: picture == null ? _textWidth : _maxWidth,
              ),
              child: sideBySide
                  ? Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Expanded(
                          flex: 3,
                          child: Padding(
                            padding: const EdgeInsets.all(Space.l),
                            child: Center(
                              child: picture(page.maxHeight - 2 * Space.l),
                            ),
                          ),
                        ),
                        Expanded(flex: 2, child: _column(pinned, content)),
                      ],
                    )
                  : _column(pinned, [
                      if (content.isNotEmpty) content.first,
                      if (picture != null) ...[
                        const SizedBox(height: Space.m),
                        Center(
                          child: picture(math.max(180, page.maxHeight * 0.46)),
                        ),
                        const SizedBox(height: Space.m),
                      ],
                      ...content.skip(1),
                    ]),
            ),
          );
        },
      ),
    ),
  );

  Widget _column(bool pinned, List<Widget> body) {
    final bar = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: actions,
    );
    final page = SingleChildScrollView(
      padding: const EdgeInsets.all(Space.l),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ...body,
          if (!pinned) ...[const SizedBox(height: Space.l), bar],
        ],
      ),
    );
    if (!pinned) return page;
    return Column(
      children: [
        Expanded(child: page),
        Padding(
          padding: const EdgeInsets.fromLTRB(
            Space.l,
            Space.s,
            Space.l,
            Space.l,
          ),
          child: bar,
        ),
      ],
    );
  }
}

/// The heading of a step.
class StepHeading extends StatelessWidget {
  const StepHeading(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) => Semantics(
    header: true,
    child: Text(text, style: Theme.of(context).textTheme.headlineSmall),
  );
}

/// A sentence about what just happened, read out when it appears. An icon goes with the words so
/// that the kind of message does not rest on colour.
class StepNote extends StatelessWidget {
  const StepNote(this.text, {super.key, required this.icon, this.iconColor});

  final String text;
  final IconData icon;
  final Color? iconColor;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: Space.m),
    child: Semantics(
      container: true,
      liveRegion: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            icon,
            size: 20,
            color: iconColor ?? ArtyColors.of(context).textSecondary,
          ),
          const SizedBox(width: Space.s),
          Expanded(
            child: Text(text, style: Theme.of(context).textTheme.bodyMedium),
          ),
        ],
      ),
    ),
  );
}
