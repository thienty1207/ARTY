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
