/// Numeric rules shared with the Python reference engine, so that both give the same
/// values: medians over finite values and rounding with exact ties to even.
library;

/// Python's `round(value, digits)`: correctly rounded, an exact tie goes to the even digit.
double roundHalfEven(double value, int digits) {
  if (!value.isFinite) return value;
  // value * 10^digits can be n + 0.5 exactly only when value * 2^(digits+1) is an odd integer.
  final halves = value * (1 << (digits + 1));
  if (halves == halves.truncateToDouble() && halves % 2 != 0) {
    var scale = 1.0;
    for (var i = 0; i < digits; i++) {
      scale *= 10;
    }
    final lower = (value * scale).floorToDouble();
    final even = lower % 2 == 0 ? lower : lower + 1;
    return even / scale;
  }
  return double.parse(value.toStringAsFixed(digits));
}

/// The value rounded to 3 decimals, or null when it is not a number.
double? metricNumber(double value) =>
    value.isFinite ? roundHalfEven(value, 3) : null;

/// The median of [values] (not empty): the middle one, or the mean of the middle two.
double median(Iterable<double> values) {
  final sorted = values.toList()..sort();
  final middle = sorted.length ~/ 2;
  return sorted.length.isOdd
      ? sorted[middle]
      : (sorted[middle - 1] + sorted[middle]) / 2;
}

const _circle = 360000; // thousandths of a degree

/// The direction with the smallest sum of distances, the short way round, to these finite
/// [degrees]: in (-180, 180] with 3 decimals, or null when there is no such direction or no single
/// one. Where a whole arc is equally near, it is the middle of that arc, so directions on less than
/// half a circle have their ordinary median. Which directions are nearest is decided in whole
/// thousandths of a degree, as they are written, like `median_direction` in Python.
double? medianDirection(Iterable<double> degrees) {
  final placed = <(int, double)>[
    for (final value in degrees)
      if ((roundHalfEven(value, 3) * 1000).round() case final at)
        at > -_circle ~/ 2 ? (at, value) : (at + _circle, value + 360),
  ]..sort((a, b) => a.$1 != b.$1 ? a.$1 - b.$1 : a.$2.compareTo(b.$2));
  final count = placed.length;
  // Twice round, so that half a circle ahead of any of them is one slice.
  final line = [
    for (final (at, _) in placed) at,
    for (final (at, _) in placed) at + _circle,
  ];
  final sums = [0];
  for (final at in line) {
    sums.add(sums.last + at);
  }
  int? least;
  // First and last position of each nearest direction, and whether the arc after it is as near.
  var nearest = <(int, int, bool)>[];
  var first = 0;
  var half = 0;
  for (var last = 0; last < count; last++) {
    final at = line[last];
    if (line[last + 1] == at) continue;
    while (half < line.length && line[half] <= at + _circle ~/ 2) {
      half++;
    }
    final ahead = half - last - 1;
    final behind = count - ahead; // itself and its equals too
    final total =
        (sums[half] - sums[last + 1] - ahead * at) +
        (behind * (at + _circle) - (sums[last + 1 + count] - sums[half]));
    if (least == null || total < least) {
      least = total;
      nearest = [];
    }
    if (total == least) nearest.add((first, last, ahead == behind));
    first = last + 1;
  }
  final ends = [
    for (final (i, (_, _, goesOn)) in nearest.indexed)
      if (!goesOn) i,
  ];
  if (ends.length != 1) return null; // several apart, or the whole circle
  final start = placed[nearest[(ends.single + 1) % nearest.length].$2];
  final end = placed[nearest[ends.single].$1];
  final turn = end.$1 < start.$1 ? 360 : 0;
  final middle = roundHalfEven((start.$2 + end.$2 + turn) / 2, 3);
  return middle > 180 ? roundHalfEven(middle - 360, 3) : middle;
}

/// The median of the finite values, or NaN when there is none.
double nanMedian(Iterable<double> values) {
  final finite = [
    for (final v in values)
      if (v.isFinite) v,
  ];
  return finite.isEmpty ? double.nan : median(finite);
}

/// The largest finite value, or 0 when there is none.
double peakOf(Iterable<double> values) {
  double? best;
  for (final v in values) {
    if (v.isFinite && (best == null || v > best)) best = v;
  }
  return best ?? 0;
}
