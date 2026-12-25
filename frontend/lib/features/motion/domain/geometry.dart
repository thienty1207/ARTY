/// 2D geometry in display pixels. Points are multiplied by the frame width and height, so a
/// 16:9 and a 9:16 frame give the same angle for the same body. A missing point is NaN and
/// stays NaN; every function returns NaN for it.
library;

import 'dart:math' as math;
import 'dart:typed_data';

import 'pose_landmarks.dart';
import 'pose_sequence.dart';

/// Points this close (pixels) coincide: no direction.
const _degenerate = 1e-6;

/// The usable landmarks of every frame in display pixels, NaN where unusable.
class Points {
  Points(this.frames)
    : _data = Float64List(frames * landmarkCount * 2)
        ..fillRange(0, frames * landmarkCount * 2, double.nan);

  Points._(this.frames, this._data);

  final int frames;
  final Float64List _data;

  double x(int frame, int joint) => _data[(frame * landmarkCount + joint) * 2];

  double y(int frame, int joint) =>
      _data[(frame * landmarkCount + joint) * 2 + 1];

  void set(int frame, int joint, double x, double y) {
    final at = (frame * landmarkCount + joint) * 2;
    _data[at] = x;
    _data[at + 1] = y;
  }

  Points copy() => Points._(frames, Float64List.fromList(_data));
}

Points pixelPoints(PoseSequence sequence) {
  final points = Points(sequence.frames.length);
  final width = sequence.displayWidth.toDouble();
  final height = sequence.displayHeight.toDouble();
  for (var f = 0; f < sequence.frames.length; f++) {
    final frame = sequence.frames[f];
    for (final j in frame.usableLandmarks) {
      final row = frame.landmarks![j];
      points.set(f, j, row[0]! * width, row[1]! * height);
    }
  }
  return points;
}

/// Signed degrees from [start] to [end] the short way round, in [-180, 180]: a trunk that leans
/// -179 and then 179 degrees has turned by 2, not by 358. Joint angles (0 to 180) differ by at
/// most 180, so for them it is the plain difference.
double turn(double start, double end) {
  final difference = end - start;
  if (difference > 180) return difference - 360;
  return difference < -180 ? difference + 360 : difference;
}

/// Angle at the middle point b of a-b-c in degrees, in [0, 180]; NaN when a point is missing
/// or two coincide.
double angleAt(
  double ax,
  double ay,
  double bx,
  double by,
  double cx,
  double cy,
) {
  final bax = ax - bx;
  final bay = ay - by;
  final bcx = cx - bx;
  final bcy = cy - by;
  final norm =
      math.sqrt(bax * bax + bay * bay) * math.sqrt(bcx * bcx + bcy * bcy);
  if (!(norm > _degenerate * _degenerate)) return double.nan;
  final cosine = (bax * bcx + bay * bcy) / norm;
  return math.acos(cosine.clamp(-1.0, 1.0)) * 180 / math.pi;
}

/// Signed degrees of bottom->top from the image's upward direction; + leans to image right.
double leanFromVertical(
  double bottomX,
  double bottomY,
  double topX,
  double topY,
) {
  final dx = topX - bottomX;
  final dy = topY - bottomY;
  if (!(math.sqrt(dx * dx + dy * dy) > _degenerate)) return double.nan;
  return math.atan2(dx, -dy) * 180 / math.pi;
}
