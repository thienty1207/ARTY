/// Plain values behind the proposed screens of ADR-031 part (c), which is not approved: no
/// engine, model, camera or file stands behind them, and no route of the app leads to them.
library;

import 'dart:math' as math;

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
}

/// Who is chosen in the frame on screen, and whether the last tap met nobody.
class PersonChoice {
  const PersonChoice({this.chosen, this.missed = false});

  /// One person only is chosen beforehand; the user still has to confirm.
  PersonChoice.initial(List<FoundPerson> people)
    : this(chosen: people.length == 1 ? 0 : null);

  /// Index in the list of people found, or null.
  final int? chosen;
  final bool missed;

  PersonChoice chose(int index) => PersonChoice(chosen: index);

  /// A tap on nobody keeps the choice.
  PersonChoice tappedNobody() => PersonChoice(chosen: chosen, missed: true);

  /// The user moved to another moment: the "nobody here" answer no longer applies.
  PersonChoice moved() => PersonChoice(chosen: chosen);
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
