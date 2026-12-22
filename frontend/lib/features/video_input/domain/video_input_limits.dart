/// Per-clip limits for SPEC-002 (Owner-approved for S002 in ADR-023, derived from ADR-011).
///
/// Units are explicit: bytes and milliseconds. 100 MB is 100 000 000 bytes and 60 s is 60 000 ms.
/// Both maxima are inclusive. Each clip is judged alone: the limit is never a total for two
/// clips. Change a value here (or override [videoInputLimitsProvider]); no widget holds a number.
///
/// A set of limits that makes no sense cannot exist: the only ways to get one are [defaults] and
/// the constructor, which checks the values in every build mode (an `assert` is removed from a
/// release build).
final class VideoInputLimits {
  /// Checked limits. Throws [ArgumentError] when a value makes no sense.
  factory VideoInputLimits({
    int maxDurationMs = 60000,
    int maxSizeBytes = 100000000,
    int recommendedMinDurationMs = 10000,
    int recommendedMaxDurationMs = 30000,
    double lowLightMeanLuma = 0.12,
  }) {
    _require(maxDurationMs > 0, maxDurationMs, 'maxDurationMs', 'must be > 0');
    _require(maxSizeBytes > 0, maxSizeBytes, 'maxSizeBytes', 'must be > 0');
    _require(
      recommendedMinDurationMs >= 0,
      recommendedMinDurationMs,
      'recommendedMinDurationMs',
      'must be >= 0',
    );
    _require(
      recommendedMaxDurationMs >= recommendedMinDurationMs,
      recommendedMaxDurationMs,
      'recommendedMaxDurationMs',
      'must be >= recommendedMinDurationMs',
    );
    // Written so that NaN, which fails every comparison, is refused too.
    _require(
      lowLightMeanLuma >= 0 && lowLightMeanLuma <= 1,
      lowLightMeanLuma,
      'lowLightMeanLuma',
      'must be between 0 and 1',
    );
    return VideoInputLimits._(
      maxDurationMs: maxDurationMs,
      maxSizeBytes: maxSizeBytes,
      recommendedMinDurationMs: recommendedMinDurationMs,
      recommendedMaxDurationMs: recommendedMaxDurationMs,
      lowLightMeanLuma: lowLightMeanLuma,
    );
  }

  const VideoInputLimits._({
    required this.maxDurationMs,
    required this.maxSizeBytes,
    required this.recommendedMinDurationMs,
    required this.recommendedMaxDurationMs,
    required this.lowLightMeanLuma,
  });

  /// The approved values (ADR-023).
  static const VideoInputLimits defaults = VideoInputLimits._(
    maxDurationMs: 60000,
    maxSizeBytes: 100000000,
    recommendedMinDurationMs: 10000,
    recommendedMaxDurationMs: 30000,
    lowLightMeanLuma: 0.12,
  );

  static void _require(bool ok, num value, String name, String rule) {
    if (!ok) throw ArgumentError.value(value, name, rule);
  }

  final int maxDurationMs;
  final int maxSizeBytes;

  /// Advice only. A clip outside this range is never rejected for it.
  final int recommendedMinDurationMs;
  final int recommendedMaxDurationMs;

  /// Mean luma (0 black .. 1 white) below which a measured brightness warning is raised.
  /// An unbenchmarked heuristic: it warns, it never rejects (see ADR-023).
  final double lowLightMeanLuma;
}
