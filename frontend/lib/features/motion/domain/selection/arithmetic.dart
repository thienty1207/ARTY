/// Arithmetic of the Python reference to the last bit, for the numbers that end in a region or a
/// decision. A length one step of the last bit longer can move the edge of a region by a pixel.
///
/// The files of `selection/` use nothing from the folder above: the rule of this layer is that a
/// file imports its own folder only (motion_architecture_test.dart).
library;

import 'dart:math' as math;

typedef Point = ({double x, double y});

/// The length of the hypotenuse as CPython 3.12+ computes `math.dist` (`vector_norm` in
/// mathmodule.c): scaled by a power of two, squared and summed without loss, then corrected once.
double distance(Point a, Point b) {
  final x = (a.x - b.x).abs(), y = (a.y - b.y).abs();
  final longest = math.max(x, y);
  if (longest == 0 || !longest.isFinite) return longest;
  var scale = 1.0; // longest * scale is in [0.5, 1)
  while (longest * scale >= 1) {
    scale /= 2;
  }
  while (longest * scale < 0.5) {
    scale *= 2;
  }
  var whole = 1.0, lowProducts = 0.0, lowSums = 0.0;
  void add(double a, double b) {
    final product = a * b;
    final sum = whole + product;
    lowProducts += _lostByProduct(a, b, product);
    lowSums += (whole - sum) + product;
    whole = sum;
  }

  for (final side in [x * scale, y * scale]) {
    add(side, side);
  }
  final root = math.sqrt(whole - 1 + (lowProducts + lowSums));
  add(-root, root);
  final rest = whole - 1 + (lowProducts + lowSums);
  return (root + rest / (2 * root)) / scale;
}

/// a * b - [product], exactly (Dekker): Dart has no fused multiply-add. For values around 1.
double _lostByProduct(double a, double b, double product) {
  final (aHigh, aLow) = _halves(a);
  final (bHigh, bLow) = _halves(b);
  return ((aHigh * bHigh - product) + aHigh * bLow + aLow * bHigh) +
      aLow * bLow;
}

(double, double) _halves(double value) {
  final far = 134217729.0 * value; // 2^27 + 1
  final high = far - (far - value);
  return (high, value - high);
}

/// Python's `sum` of floats since 3.12: with the rounding of every step added at the end.
double sumOf(Iterable<double> values) {
  var sum = 0.0, lost = 0.0;
  for (final value in values) {
    final next = sum + value;
    lost += sum.abs() >= value.abs()
        ? (sum - next) + value
        : (value - next) + sum;
    sum = next;
  }
  return sum + lost;
}

/// The middle one of [values] (not empty), or the mean of the middle two.
double middleOf(Iterable<double> values) {
  final sorted = values.toList()..sort();
  final middle = sorted.length ~/ 2;
  return sorted.length.isOdd
      ? sorted[middle]
      : (sorted[middle - 1] + sorted[middle]) / 2;
}

/// The middle of one or two points.
Point middlePoint(List<Point> points) => (
  x: sumOf([for (final p in points) p.x]) / points.length,
  y: sumOf([for (final p in points) p.y]) / points.length,
);

/// [count] values from [first] to [last] at equal steps, as `numpy.linspace`.
List<double> evenly(double first, double last, int count) {
  final step = (last - first) / (count - 1);
  return [for (var i = 0; i < count - 1; i++) i * step + first, last];
}
