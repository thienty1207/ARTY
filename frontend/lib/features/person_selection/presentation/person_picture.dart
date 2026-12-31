import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter/rendering.dart';
import 'package:material_ui/material_ui.dart';

/// The frame alone, as large as the space allows without passing [maxHeight].
class FrameBox extends StatelessWidget {
  const FrameBox({
    super.key,
    required this.aspectRatio,
    required this.maxHeight,
    required this.child,
  });

  final double aspectRatio;
  final double maxHeight;
  final Widget child;

  @override
  Widget build(BuildContext context) => ConstrainedBox(
    constraints: BoxConstraints(maxHeight: maxHeight),
    child: AspectRatio(
      aspectRatio: aspectRatio,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(Radii.control),
        child: child,
      ),
    ),
  );
}

/// The part of a picture, in shares of it, that is drawn as a person's, on a frame or on a
/// still. The box of a person spans the points of his body, and the highest of them is at the
/// eyes: more is left above the box, for the head, and a little at the other sides.
///
/// For drawing only. What a tap hits and the choice handed on are the box itself.
Rect framedArea(FoundPerson person) {
  final width = person.right - person.left;
  final height = person.bottom - person.top;
  return Rect.fromLTRB(
    math.max(0, person.left - 0.08 * width),
    math.max(0, person.top - 0.15 * height),
    math.min(1, person.right + 0.08 * width),
    math.min(1, person.bottom + 0.04 * height),
  );
}

/// A frame with an outline around each person found, to choose one of them.
///
/// The chosen one differs by a thicker unbroken line, a name and darkness around him, not by
/// colour alone. A screen reader gets "Person 1, Person 2..." in order, each where the person is.
class PersonPicture extends StatelessWidget {
  const PersonPicture({
    super.key,
    required this.frame,
    required this.aspectRatio,
    required this.maxHeight,
    required this.people,
    required this.chosen,
    required this.chosenLabel,
    required this.personName,
    required this.onChoose,
    required this.onTapNobody,
  });

  final Widget frame;
  final double aspectRatio;
  final double maxHeight;
  final List<FoundPerson> people;
  final int? chosen;
  final String chosenLabel;
  final String Function(int number) personName;
  final ValueChanged<int> onChoose;
  final VoidCallback onTapNobody;

  @override
  Widget build(BuildContext context) => FrameBox(
    aspectRatio: aspectRatio,
    maxHeight: maxHeight,
    child: LayoutBuilder(
      builder: (context, constraints) {
        final size = constraints.biggest;
        final chosen = this.chosen;
        return Stack(
          key: const Key('person-frame'),
          fit: StackFit.expand,
          children: [
            frame,
            CustomPaint(painter: _Outlines(people, chosen)),
            if (chosen != null)
              CustomSingleChildLayout(
                delegate: _LabelPlace(
                  _scaled(framedArea(people[chosen]), size),
                ),
                child: _Label(chosenLabel),
              ),
            for (var i = 0; i < people.length; i++)
              Positioned.fromRect(
                rect: _target(_boxOf(people[i], size), size),
                child: Semantics(
                  container: true,
                  button: true,
                  selected: i == chosen,
                  label: personName(i + 1),
                  sortKey: OrdinalSortKey(i.toDouble()),
                  onTap: () => onChoose(i),
                ),
              ),
            GestureDetector(
              behavior: HitTestBehavior.opaque,
              excludeFromSemantics: true,
              onTapUp: (details) {
                final index = personAt(
                  people,
                  x: details.localPosition.dx,
                  y: details.localPosition.dy,
                  width: size.width,
                  height: size.height,
                );
                index == null ? onTapNobody() : onChoose(index);
              },
            ),
          ],
        );
      },
    ),
  );
}

Rect _boxOf(FoundPerson person, Size size) => _scaled(
  Rect.fromLTRB(person.left, person.top, person.right, person.bottom),
  size,
);

Rect _scaled(Rect shares, Size size) => Rect.fromLTRB(
  shares.left * size.width,
  shares.top * size.height,
  shares.right * size.width,
  shares.bottom * size.height,
);

/// The area a screen reader can touch: the body, never under 48 dp a side, kept inside the frame.
Rect _target(Rect body, Size frame) {
  final width = math.min(math.max(body.width, 48.0), frame.width);
  final height = math.min(math.max(body.height, 48.0), frame.height);
  return Rect.fromLTWH(
    (body.center.dx - width / 2).clamp(0.0, frame.width - width),
    (body.center.dy - height / 2).clamp(0.0, frame.height - height),
    width,
    height,
  );
}

/// Share of the scrim's opacity laid around the chosen one. Choosing somebody else is how a mistake
/// is corrected, so the others must still be made out; line and label carry the choice.
const double _aroundChosen = 0.4;

/// The widest line, the dark edge under the chosen one.
const double _widestLine = 7;

/// The lines go on a picture of any colour, so they use the dark theme's light and dark values in
/// both themes: a dark edge under every line keeps it visible.
class _Outlines extends CustomPainter {
  const _Outlines(this.people, this.chosen);

  final List<FoundPerson> people;
  final int? chosen;

  @override
  void paint(Canvas canvas, Size size) {
    const tokens = ArtyColors.dark;
    // Held inside the picture with the whole of its line.
    final inside = (Offset.zero & size).deflate(_widestLine / 2);
    RRect outline(int i) => RRect.fromRectAndRadius(
      _scaled(framedArea(people[i]), size).inflate(Space.xs).intersect(inside),
      const Radius.circular(Space.s),
    );
    Paint line(Color color, double width) => Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..color = color
      ..strokeWidth = width;

    final chosen = this.chosen;
    if (chosen != null) {
      // Even-odd leaves a hole without a boolean path operation, which the web preview filled.
      canvas.drawPath(
        Path()
          ..fillType = PathFillType.evenOdd
          ..addRect(Offset.zero & size)
          ..addRRect(outline(chosen)),
        Paint()
          ..color = tokens.scrim.withValues(
            alpha: tokens.scrim.a * _aroundChosen,
          ),
      );
    }
    for (var i = 0; i < people.length; i++) {
      if (i == chosen) continue;
      for (final metric in (Path()..addRRect(outline(i))).computeMetrics()) {
        for (var at = 0.0; at < metric.length; at += 10) {
          final dash = metric.extractPath(at, at + 6);
          canvas.drawPath(dash, line(tokens.background, 4));
          canvas.drawPath(dash, line(tokens.text, 2));
        }
      }
    }
    if (chosen != null) {
      canvas.drawRRect(outline(chosen), line(tokens.background, _widestLine));
      canvas.drawRRect(outline(chosen), line(tokens.accent, 4));
    }
  }

  @override
  bool shouldRepaint(_Outlines old) =>
      old.chosen != chosen || old.people != people;
}

/// Above the person, under him when there is no room above, and always inside the frame.
class _LabelPlace extends SingleChildLayoutDelegate {
  const _LabelPlace(this.person);

  final Rect person;

  @override
  BoxConstraints getConstraintsForChild(BoxConstraints constraints) =>
      constraints.loosen();

  @override
  Offset getPositionForChild(Size size, Size childSize) {
    const gap = Space.s;
    var top = person.top - gap - childSize.height;
    if (top < 0) top = person.bottom + gap;
    return Offset(
      (person.center.dx - childSize.width / 2).clamp(
        0.0,
        math.max(0.0, size.width - childSize.width),
      ),
      top.clamp(0.0, math.max(0.0, size.height - childSize.height)),
    );
  }

  @override
  bool shouldRelayout(_LabelPlace old) => old.person != person;
}

class _Label extends StatelessWidget {
  const _Label(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: ArtyColors.dark.accent,
      borderRadius: BorderRadius.circular(Space.s),
      border: Border.all(color: ArtyColors.dark.background),
    ),
    child: Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: Space.s,
        vertical: Space.xs,
      ),
      child: Text(
        text,
        style: Theme.of(context).textTheme.labelLarge?.copyWith(
          color: ArtyColors.dark.onAccent,
          fontWeight: FontWeight.w700,
        ),
      ),
    ),
  );
}
