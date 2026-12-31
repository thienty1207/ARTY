/// What the user chose, the parts of the picture that are looked at, and the poses seen there.
library;

import 'dart:math' as math;
import 'dart:typed_data';

import 'arithmetic.dart';

/// Sides of the squares looked at around a point, as shares of the longer side of the picture; the
/// last one is the whole picture.
const _startScales = [0.25, 0.5, 1.0];

/// Added on every side of a box, as a share of its longer side.
const _boxMargin = 0.5;

typedef PictureSize = ({int width, int height});

/// In pixels of the picture.
typedef Edges = ({double left, double top, double right, double bottom});

/// Whom the user chose, in shares of the upright picture at the time of one real frame, counted
/// from the first frame of the clip (`arty.subject_selection` v1).
sealed class SubjectChoice {
  SubjectChoice(this.timeMs) {
    if (timeMs < 0) throw ArgumentError.value(timeMs, 'timeMs');
  }

  final int timeMs;

  /// The regions that are looked at to find him.
  List<Region> startRegions(PictureSize size);
}

class PointChoice extends SubjectChoice {
  PointChoice(super.timeMs, {required this.x, required this.y}) {
    _checkShares([x, y]);
  }

  final double x;
  final double y;

  Point at(PictureSize size) => (x: x * size.width, y: y * size.height);

  @override
  List<Region> startRegions(PictureSize size) {
    final (:x, :y) = at(size);
    return [
      for (final scale in _startScales)
        if (scale == 1)
          Region(0, 0, size.width, size.height)
        else
          Region.around(
            (left: x, top: y, right: x, bottom: y),
            scale * math.max(size.width, size.height) / 2,
            size,
          ),
    ];
  }
}

class BoxChoice extends SubjectChoice {
  BoxChoice(
    super.timeMs, {
    required this.left,
    required this.top,
    required this.right,
    required this.bottom,
  }) {
    _checkShares([left, top, right, bottom]);
    if (left >= right || top >= bottom) {
      throw ArgumentError('the box has no inside');
    }
  }

  final double left;
  final double top;
  final double right;
  final double bottom;

  Edges edges(PictureSize size) => (
    left: left * size.width,
    top: top * size.height,
    right: right * size.width,
    bottom: bottom * size.height,
  );

  @override
  List<Region> startRegions(PictureSize size) {
    final box = edges(size);
    final long = math.max(box.right - box.left, box.bottom - box.top);
    return [Region.around(box, _boxMargin * long, size)];
  }
}

void _checkShares(List<double> values) {
  for (final value in values) {
    if (!(value >= 0 && value <= 1)) {
      throw ArgumentError.value(value, 'share of the picture');
    }
  }
}

/// Whole pixels of the picture; never beyond it.
class Region {
  const Region(this.left, this.top, this.width, this.height);

  factory Region.around(Edges edges, double margin, PictureSize size) {
    final left = math.max(0, (edges.left - margin).floor());
    final top = math.max(0, (edges.top - margin).floor());
    final right = math.min(size.width, (edges.right + margin).ceil());
    final bottom = math.min(size.height, (edges.bottom + margin).ceil());
    return Region(
      left,
      top,
      math.max(1, right - left),
      math.max(1, bottom - top),
    );
  }

  final int left;
  final int top;
  final int width;
  final int height;

  @override
  bool operator ==(Object other) =>
      other is Region &&
      other.left == left &&
      other.top == top &&
      other.width == width &&
      other.height == height;

  @override
  int get hashCode => Object.hash(left, top, width, height);

  @override
  String toString() => '[$left, $top, $width, $height]';
}

/// 33 landmarks of x, y (shares of the whole picture), z, visibility and presence, one after the
/// other. NaN is "no number", never 0.
extension type Pose(Float64List values) {
  static const landmarks = 33;

  /// Below these the engine does not measure a landmark, nor this far beyond the picture:
  /// `DEFAULT_THRESHOLDS` version 1 of extract.py.
  static const minConfidence = 0.5;
  static const edgeMargin = 0.02;

  double x(int i) => values[5 * i];
  double y(int i) => values[5 * i + 1];
  double z(int i) => values[5 * i + 2];
  double visibility(int i) => values[5 * i + 3];
  double presence(int i) => values[5 * i + 4];

  Point at(int i, PictureSize size) =>
      (x: x(i) * size.width, y: y(i) * size.height);

  /// Why landmark [i] may not be measured, with the names of PoseSequence v1; null when it may.
  String? unusableReason(int i) {
    for (var at = 5 * i; at < 5 * i + 5; at++) {
      if (!values[at].isFinite) return 'non_finite';
    }
    if (presence(i) < minConfidence) return 'low_presence';
    if (visibility(i) < minConfidence) return 'low_visibility';
    return _isInPicture(x(i)) && _isInPicture(y(i)) ? null : 'out_of_frame';
  }

  static bool _isInPicture(double share) =>
      -edgeMargin <= share && share <= 1 + edgeMargin;

  /// This pose without what the model guessed in a part of the picture that [region] did not show
  /// it. Beyond the picture the rule of [unusableReason] decides instead.
  Pose seenIn(Region region, PictureSize size) {
    final kept = Float64List.fromList(values);
    for (var i = 0; i < landmarks; i++) {
      if (_isInPicture(x(i)) &&
          _isInPicture(y(i)) &&
          (_isCut(x(i), region.left, region.width, size.width) ||
              _isCut(y(i), region.top, region.height, size.height))) {
        kept.fillRange(5 * i, 5 * i + 5, double.nan);
      }
    }
    return Pose(kept);
  }
}

/// Python asks this of the model's own value, before it is mapped to the picture; here it has been
/// mapped already. This many pixels cover the rounding of that, so that a landmark exactly on the
/// edge of the region stays, as it does there.
const _rounding = 1e-6;

bool _isCut(double share, int start, int length, int full) {
  final at = share * full, end = start + length;
  return start > 0 && at < start - _rounding ||
      end < full && at > end + _rounding;
}
