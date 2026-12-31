/// One person as far as he was seen: `Track` of subject_select.py.
library;

import 'dart:math' as math;

import 'arithmetic.dart';
import 'bodies.dart';

/// Body lengths that the middle of a torso moves between two looks at somebody who stands still.
const _placeFloor = 0.12;

/// Body lengths a second, about 4 m/s: running, or the leap of a kick.
const _topSpeed = 2.2;

/// Of somebody else the doubt counts: he may have come a quarter further than that.
const _rivalMargin = 1.25;

/// Body lengths a second, each second: 1 g for somebody of 1.75 m.
const _acceleration = 5.6;

/// Speed is measured over the sightings of the last 210 ms, and over 60 ms at least.
const _speedMs = (least: 60, most: 210);

/// Body lengths, about 9 cm: two trunks this close are one person whom the model reports twice.
const _twice = 0.05;

/// Somebody else is in another shirt when fewer of his sightings than this pass for the chosen
/// one's.
const _alike = 0.25;

/// Whether one is counted for him beforehand ([doubt] 1), his first three sightings never tell.
bool isAlike({
  required int inHisShirt,
  required int sightings,
  required int doubt,
}) => inHisShirt + doubt >= _alike * (sightings + doubt);

class Track {
  Track(this.body);

  Body body;

  /// Time and place, of the last [_speedMs] only.
  List<(int, Point)> _seen = [];
  int sightings = 0;

  /// Sightings whose torso could be that of the chosen one.
  int inHisShirt = 0;

  /// He was seen where the chosen one could not be: these are two people.
  bool elsewhere = false;

  void see(Body now) {
    final ms = now.measured.ptsMs;
    body = now;
    _seen = [
      for (final one in _seen)
        if (ms - one.$1 <= _speedMs.most) one,
      (ms, now.measured.position),
    ];
  }

  double distanceTo(Body other) => moveBetween(body.measured, other.measured);

  /// In reach of somebody who moves as a person does, and of his size.
  bool reaches(Body other) {
    final before = body.measured, now = other.measured;
    final seconds = secondsBetween(before, now);
    var speed = _topSpeed;
    final (firstMs, first) = _seen.first;
    final ms = before.ptsMs - firstMs;
    if (ms >= _speedMs.least) {
      final was = distance(first, before.position) / before.height / ms * 1000;
      speed = math.min(_topSpeed, was + _acceleration * seconds);
    }
    return distanceTo(other) <= _placeFloor + speed * seconds &&
        isSameSize(before, now);
  }

  /// In another shirt and only ever in his place: that was he, with an arm before the shirt.
  bool get alike => isAlike(
    inHisShirt: inHisShirt,
    sightings: sightings,
    doubt: elsewhere ? 1 : 0,
  );

  /// This is most likely the same person, whatever he wears.
  bool goesOn(Body other) => reaches(other) && isSamePosture(body, other);

  /// Of somebody else it is the doubt that counts: a quarter further than anybody was seen to go,
  /// and in any posture if he is known to be another person.
  bool cannotBeRuledOut(Body other) =>
      distanceTo(other) <=
          farthestOfAnother(secondsBetween(body.measured, other.measured)) &&
      isSameSize(body.measured, other.measured) &&
      (elsewhere || isSamePosture(body, other));
}

/// Body lengths that somebody else may have gone in this time.
double farthestOfAnother(double seconds) =>
    _rivalMargin * (_placeFloor + _topSpeed * seconds);

/// Without the second pose of a person whom the model reports twice.
List<Body> onceEach(List<Body> bodies) {
  final kept = <Body>[];
  for (final body in sortedBy(bodies, (body) => -body.usable)) {
    if (kept.every(
      (other) => moveBetween(other.measured, body.measured) > _twice,
    )) {
      kept.add(body);
    }
  }
  return kept;
}

/// Equal ones keep their order, which `List.sort` does not promise.
List<Body> sortedBy(List<Body> bodies, num Function(Body) key) {
  final keyed = [for (final (i, body) in bodies.indexed) (key(body), i, body)]
    ..sort((a, b) {
      final byKey = a.$1.compareTo(b.$1);
      return byKey != 0 ? byKey : a.$2 - b.$2;
    });
  return [for (final (_, _, body) in keyed) body];
}

/// Two people, not two poses of one.
bool areApart(Body a, Body b) =>
    moveBetween(a.measured, b.measured) > jumpFloor;

/// The nearest pair of those that [reach] allows, the first of equals; null when there is none.
(int, int)? nearestPair(
  int rows,
  int columns, {
  required bool Function(int, int) reach,
  required double Function(int, int) far,
}) {
  (int, int)? nearest;
  var least = double.infinity;
  for (var i = 0; i < rows; i++) {
    for (var j = 0; j < columns; j++) {
      if (!reach(i, j)) continue;
      final now = far(i, j);
      if (nearest == null || now < least) (nearest, least) = ((i, j), now);
    }
  }
  return nearest;
}
