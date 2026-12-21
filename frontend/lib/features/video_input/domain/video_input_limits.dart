/// Per-clip limits for SPEC-002 (Owner-approved for S002 in ADR-023, derived from ADR-011).
///
/// Units are explicit: bytes and milliseconds. 100 MB is 100 000 000 bytes and 60 s is 60 000 ms.
/// Both maxima are inclusive. Each clip is judged alone: the limit is never a total for two
/// clips. Change a value here (or override [videoInputLimitsProvider]); no widget holds a number.
class VideoInputLimits {
  const VideoInputLimits({
    this.maxDurationMs = 60000,
    this.maxSizeBytes = 100000000,
    this.recommendedMinDurationMs = 10000,
    this.recommendedMaxDurationMs = 30000,
    this.lowLightMeanLuma = 0.12,
  }) : assert(maxDurationMs > 0),
       assert(maxSizeBytes > 0),
       assert(recommendedMinDurationMs >= 0),
       assert(recommendedMaxDurationMs >= recommendedMinDurationMs),
       assert(lowLightMeanLuma >= 0 && lowLightMeanLuma <= 1);

  final int maxDurationMs;
  final int maxSizeBytes;

  /// Advice only. A clip outside this range is never rejected for it.
  final int recommendedMinDurationMs;
  final int recommendedMaxDurationMs;

  /// Mean luma (0 black .. 1 white) below which a measured brightness warning is raised.
  /// An unbenchmarked heuristic: it warns, it never rejects (see ADR-023).
  final double lowLightMeanLuma;
}
