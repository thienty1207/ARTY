import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:flutter/rendering.dart';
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
/// What a step shows sits in the middle of the free height; a picture takes what the rest leaves of
/// it. The actions stay at the bottom while the page is tall enough for them; on a short page, or
/// with very large text, they follow the content and scroll with it, so nothing is covered. A wide
/// landscape page puts the picture on the left and everything else on the right.
class PersonStepScaffold extends StatelessWidget {
  const PersonStepScaffold({
    super.key,
    this.title,
    required this.content,
    required this.actions,
    this.picture,
    this.onBack,
    this.maxWidth,
  });

  /// The widest the page gets, where the default is too narrow for what it shows.
  final double? maxWidth;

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

  /// The least a picture is shrunk to before the page scrolls instead.
  static const double _smallestPicture = 160;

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
          // On a page that scrolls anyway, a person in the picture must stay large enough to tap.
          final floor = pinned
              ? _smallestPicture
              : math.max(180.0, page.maxHeight * 0.46);
          return Center(
            child: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth:
                    maxWidth ?? (picture == null ? _textWidth : _maxWidth),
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
                        Flexible(
                          child: _ShrinkableTo(
                            height: floor,
                            child: LayoutBuilder(
                              builder: (context, room) => Align(
                                heightFactor: 1,
                                child: picture(room.maxHeight),
                              ),
                            ),
                          ),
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
    final page = CustomScrollView(
      slivers: [
        SliverFillRemaining(
          hasScrollBody: false,
          child: Padding(
            padding: const EdgeInsets.all(Space.l),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ...body,
                if (!pinned) ...[const SizedBox(height: Space.l), bar],
              ],
            ),
          ),
        ),
      ],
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

/// Says that it needs only [height], whatever its child would like, so that a column in a scroll
/// view can give the child what is left of the page. The child is laid out as it would be without
/// this.
class _ShrinkableTo extends SingleChildRenderObjectWidget {
  const _ShrinkableTo({required this.height, required super.child});

  final double height;

  @override
  RenderObject createRenderObject(BuildContext context) =>
      _RenderShrinkableTo(height);

  @override
  void updateRenderObject(BuildContext context, _RenderShrinkableTo box) =>
      box.height = height;
}

class _RenderShrinkableTo extends RenderProxyBox {
  _RenderShrinkableTo(this._height);

  double _height;

  set height(double value) {
    if (value == _height) return;
    _height = value;
    markNeedsLayout();
  }

  @override
  double computeMinIntrinsicHeight(double width) => _height;

  @override
  double computeMaxIntrinsicHeight(double width) => _height;

  @override
  void performLayout() {
    // A column gives a flexible child at most its share; never less than asked for above.
    child!.layout(constraints, parentUsesSize: true);
    size = child!.size;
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
    padding: const EdgeInsets.only(top: Space.m),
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

/// A step that is one message: what happened and what to do about it, read out when it appears.
class StepMessage extends StatelessWidget {
  const StepMessage({
    super.key,
    required this.icon,
    required this.iconColor,
    required this.title,
    required this.text,
  });

  final IconData icon;
  final Color iconColor;
  final String title;
  final String text;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Icon(icon, size: 64, color: iconColor),
        const SizedBox(height: Space.l),
        Semantics(
          container: true,
          header: true,
          liveRegion: true,
          child: Text(
            title,
            textAlign: TextAlign.center,
            style: style.headlineSmall,
          ),
        ),
        const SizedBox(height: Space.m),
        Semantics(
          container: true,
          liveRegion: true,
          child: Text(
            text,
            textAlign: TextAlign.center,
            style: style.bodyLarge,
          ),
        ),
      ],
    );
  }
}

/// How much of the video the button above would keep.
class MeasuredPart extends StatelessWidget {
  const MeasuredPart({
    super.key,
    required this.texts,
    required this.measured,
    required this.total,
  });

  final PersonSelectionTexts texts;
  final Duration measured;
  final Duration total;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: Space.xs),
    child: Text(
      texts.measuredPart(
        secondsNumber(texts, measured),
        secondsNumber(texts, total),
      ),
      textAlign: TextAlign.center,
      style: Theme.of(context).textTheme.bodySmall
          ?.copyWith(color: ArtyColors.of(context).textSecondary),
    ),
  );
}
