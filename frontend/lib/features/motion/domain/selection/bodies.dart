/// One body in one picture: where it is, how large, and in which posture. `_readable` and `_move`
/// of subject_check.py, `_body`, `_shape` and what compares them of subject_select.py.
library;

import 'dart:math' as math;

import 'arithmetic.dart';
import 'regions.dart';

/// Between two sightings of one person at most: `LIMITS` of subject_check.py.
const maxGapMs = 500;
const jumpFloor = 0.25; // body lengths, at any time
const _maxSpeed = 7.2; // body lengths a second; a camera that moves is in it
const _sizeFloor = 0.25; // ln of the ratio
const _maxSizeRate = 4.0; // a second

/// How much a body changes, in body lengths: at any speed, and a second. The face is the way from
/// the middle of the ears to the nose; the posture is head, trunk, elbows, wrists, knees and ankles
/// on average, so that the one leg that kicks does not count for much.
const _faceChange = (atOnce: 0.015, aSecond: 0.3);
const _postureChange = (atOnce: 0.06, aSecond: 0.5);

/// Places in the MediaPipe order: the same as in `pose_landmarks.dart`, which a test checks.
const nose = 0;
const ears = [7, 8];
const shoulders = [11, 12];
const elbows = [13, 14];
const wrists = [15, 16];
const hips = [23, 24];
const knees = [25, 26];
const ankles = [27, 28];

/// Ends of a part and its share of the standing height (Drillis and Contini).
const _parts = [
  (shoulders, hips, 0.288),
  (hips, knees, 0.245),
  (knees, ankles, 0.246),
];
const _shortestPart = 1e-6; // pixels

class Readable {
  const Readable(this.ptsMs, this.position, this.parts, this.height);

  final int ptsMs;

  /// The middle of the trunk, in pixels.
  final Point position;

  /// Length in pixels of the trunk, thigh and shank, the longer of left and right; null when it
  /// is not seen.
  final List<double?> parts;
  final double height;
}

/// In body lengths.
double moveBetween(Readable a, Readable b) =>
    distance(a.position, b.position) / math.max(a.height, b.height);

double secondsBetween(Readable before, Readable now) =>
    (now.ptsMs - before.ptsMs) / 1000;

/// ln of the ratio of the sizes: the middle one of the parts that are seen both times. Null when
/// there is none.
double? _growth(Readable before, Readable now) {
  final each = [
    for (var i = 0; i < _parts.length; i++)
      if ((before.parts[i], now.parts[i]) case (final was?, final being?))
        math.log(being / was),
  ];
  return each.isEmpty ? null : middleOf(each);
}

bool isSameSize(Readable before, Readable now) {
  final change = _growth(before, now);
  return change == null ||
      change.abs() <= _sizeFloor + _maxSizeRate * secondsBetween(before, now);
}

/// How far a body gets in [ms] at most, in body lengths.
double reachIn(int ms) => jumpFloor + _maxSpeed * (ms / 1000);

bool mayBeTheSame(Readable before, Readable now) =>
    moveBetween(before, now) <= reachIn(now.ptsMs - before.ptsMs) &&
    isSameSize(before, now);

/// Where the parts of a body are, in pixels from its own trunk or head; null when not seen. Left
/// and right have no order, because the model confuses them.
class _Shape {
  const _Shape({required this.face, required this.posture});

  final List<Point>? face;

  /// Trunk, head, elbows, wrists, knees, ankles.
  final List<List<Point>?> posture;
}

class Body {
  const Body._(this.pose, this.measured, this.edges, this.usable, this._shape);

  final Pose pose;
  final Readable measured;

  /// Around the landmarks that may be measured.
  final Edges edges;

  /// How many landmarks may be measured.
  final int usable;
  final _Shape _shape;

  /// Null when the shoulders and hips, or every part of the body, cannot be measured.
  static Body? of(Pose pose, int ptsMs, PictureSize size) {
    final points = {
      for (var i = 0; i < Pose.landmarks; i++)
        if (pose.unusableReason(i) == null) i: pose.at(i, size),
    };
    List<Point> seen(List<int> which) => [for (final i in which) ?points[i]];

    final lengths = <double?>[];
    var height = 0.0;
    for (final (upper, lower, share) in _parts) {
      double? longest;
      for (final side in const [0, 1]) {
        if ((points[upper[side]], points[lower[side]]) case (
          final a?,
          final b?,
        )) {
          longest = math.max(longest ?? 0, distance(a, b));
        }
      }
      if (longest != null && longest <= _shortestPart) longest = null;
      lengths.add(longest);
      if (longest != null) height = math.max(height, longest / share);
    }
    final [above, below] = [seen(shoulders), seen(hips)];
    if (above.isEmpty || below.isEmpty || height == 0) return null;
    final shoulder = middlePoint(above), hip = middlePoint(below);
    final measured = Readable(
      ptsMs,
      middlePoint([shoulder, hip]),
      lengths,
      height,
    );

    final head = points[nose], heard = seen(ears);
    List<Point>? pair(List<int> which) => switch (seen(which)) {
      [final a, final b] => [
        _from(measured.position, a),
        _from(measured.position, b),
      ],
      _ => null,
    };
    return Body._(
      pose,
      measured,
      (
        left: points.values.map((p) => p.x).reduce(math.min),
        top: points.values.map((p) => p.y).reduce(math.min),
        right: points.values.map((p) => p.x).reduce(math.max),
        bottom: points.values.map((p) => p.y).reduce(math.max),
      ),
      points.length,
      _Shape(
        face: head == null || heard.isEmpty
            ? null
            : [_from(middlePoint(heard), head)],
        posture: [
          [_from(hip, shoulder)],
          head == null ? null : [_from(shoulder, head)],
          for (final joint in const [elbows, wrists, knees, ankles])
            pair(joint),
        ],
      ),
    );
  }
}

Point _from(Point origin, Point p) => (x: p.x - origin.x, y: p.y - origin.y);

/// The change of the face and of the posture but for the size, in body lengths; what is not seen
/// both times says nothing.
({double face, double posture}) changeBetween(Body before, Body now) {
  final tall = before.measured.height;
  final grown = math.exp(_growth(before.measured, now.measured) ?? 0);

  double? change(List<Point>? was, List<Point>? being) {
    if (was == null || being == null) return null;
    final same = [for (final p in being) (x: p.x / grown, y: p.y / grown)];
    double farthest(Iterable<Point> order) {
      var most = 0.0, i = 0;
      for (final p in order) {
        most = math.max(most, distance(was[i++], p));
      }
      return most / tall;
    }

    return math.min(farthest(same), farthest(same.reversed));
  }

  final a = before._shape, b = now._shape;
  return (
    face: change(a.face, b.face) ?? 0,
    posture:
        sumOf([
          for (var i = 0; i < a.posture.length; i++)
            ?change(a.posture[i], b.posture[i]),
        ]) /
        a.posture.length,
  );
}

bool isSamePosture(Body before, Body now) {
  final seconds = secondsBetween(before.measured, now.measured);
  final (:face, :posture) = changeBetween(before, now);
  return face <= _faceChange.atOnce + _faceChange.aSecond * seconds &&
      posture <= _postureChange.atOnce + _postureChange.aSecond * seconds;
}
