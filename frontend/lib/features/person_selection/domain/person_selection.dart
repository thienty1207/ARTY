/// Plain values behind the proposed screens of ADR-031 part (c), which is not approved: no
/// engine, model, camera or file stands behind them, and no route of the app leads to them.
library;

import 'dart:math' as math;

import 'package:arty/features/person_selection/domain/clip_timeline.dart';

/// One person found in a frame: the box around the body, in fractions (0 to 1) of the picture.
class FoundPerson {
  const FoundPerson({
    required this.left,
    required this.top,
    required this.right,
    required this.bottom,
  });

  final double left;
  final double top;
  final double right;
  final double bottom;

  @override
  bool operator ==(Object other) =>
      other is FoundPerson &&
      other.left == left &&
      other.top == top &&
      other.right == right &&
      other.bottom == bottom;

  @override
  int get hashCode => Object.hash(left, top, right, bottom);
}

/// The people found in one real frame. Their order says nothing: a detector orders them anew.
class FramePeople {
  FramePeople({required this.moment, required List<FoundPerson> people})
    : people = List.unmodifiable(people);

  final FrameMoment moment;
  final List<FoundPerson> people;
}

/// One person in one real frame: what the user's choice means, and what a tracker starts from.
class PersonAnchor {
  const PersonAnchor({required this.moment, required this.box});

  final FrameMoment moment;
  final FoundPerson box;
}

/// Whom the user chose, on which frame, and whether the last tap met nobody.
///
/// Nobody is carried from one frame to another: no continuity is guessed.
class PersonChoice {
  const PersonChoice({this.anchor, this.missed = false});

  /// The person the user tapped, or null.
  final PersonAnchor? anchor;
  final bool missed;

  /// [index] is in the people of [frame].
  PersonChoice chose(FramePeople frame, int index) => PersonChoice(
    anchor: PersonAnchor(moment: frame.moment, box: frame.people[index]),
  );

  /// A tap on nobody keeps the choice.
  PersonChoice tappedNobody() => PersonChoice(anchor: anchor, missed: true);

  /// The user moved to another moment: the "nobody here" answer no longer applies.
  PersonChoice moved() => PersonChoice(anchor: anchor);

  /// Who is chosen in [frame], as an index in its people, or null.
  ///
  /// On the frame the user tapped, the body with that very box. Elsewhere one person alone is
  /// chosen beforehand; the user still has to confirm.
  int? chosenIn(FramePeople frame) {
    final anchor = this.anchor;
    if (anchor != null && anchor.moment == frame.moment) {
      final index = frame.people.indexOf(anchor.box);
      if (index >= 0) return index;
    }
    return frame.people.length == 1 ? 0 : null;
  }

  /// What confirming [frame] would mean, or null when nobody is chosen in it.
  PersonAnchor? personIn(FramePeople frame) {
    final index = chosenIn(frame);
    return index == null
        ? null
        : PersonAnchor(moment: frame.moment, box: frame.people[index]);
  }
}

/// The person a tap at ([x], [y]) means in a picture [width] by [height] dp, or null.
///
/// A person can be hit on the body or within [slack] of it, on an area never smaller than
/// [minTarget] on each side, so that a small figure far away can still be chosen. Where the areas
/// of several people overlap, the nearest body wins, then the nearest middle.
int? personAt(
  List<FoundPerson> people, {
  required double x,
  required double y,
  required double width,
  required double height,
  double minTarget = 48,
  double slack = 16,
}) {
  int? best;
  var bestBody = double.infinity;
  var bestMiddle = double.infinity;
  for (var i = 0; i < people.length; i++) {
    final person = people[i];
    final left = person.left * width;
    final top = person.top * height;
    final right = person.right * width;
    final bottom = person.bottom * height;
    final middleX = (left + right) / 2;
    final middleY = (top + bottom) / 2;
    final reachX = math.max(right - left, minTarget) / 2 + slack;
    final reachY = math.max(bottom - top, minTarget) / 2 + slack;
    if ((x - middleX).abs() > reachX || (y - middleY).abs() > reachY) continue;
    final body = _length(
      math.max(0, math.max(left - x, x - right)),
      math.max(0, math.max(top - y, y - bottom)),
    );
    final middle = _length(x - middleX, y - middleY);
    if (body < bestBody || (body == bestBody && middle < bestMiddle)) {
      best = i;
      bestBody = body;
      bestMiddle = middle;
    }
  }
  return best;
}

double _length(double x, double y) => math.sqrt(x * x + y * y);

/// Why ARTY stopped being sure whom it follows.
enum LostReason { alike, hidden }

/// Why a video could not be read.
enum UnreadableReason { hdr, other }
