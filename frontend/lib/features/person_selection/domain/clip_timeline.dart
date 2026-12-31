/// The real frames of one clip and their times, as the motion engine counts them.
library;

import 'dart:math' as math;

/// One real frame of a clip.
class FrameMoment {
  const FrameMoment({required this.frameIndex, required this.timeMs});

  /// Position in presentation order among all frames the decoder gives, the unusable ones
  /// included: the `index` of the engine's pose frame.
  final int frameIndex;

  /// Milliseconds from the first usable frame: the engine's `pts_ms`.
  final int timeMs;

  @override
  bool operator ==(Object other) =>
      other is FrameMoment &&
      other.frameIndex == frameIndex &&
      other.timeMs == timeMs;

  @override
  int get hashCode => Object.hash(frameIndex, timeMs);

  @override
  String toString() => 'FrameMoment($frameIndex at $timeMs ms)';
}

/// The frames of a clip a moment can be chosen on, in order, with increasing times. Nothing here
/// assumes a frame rate.
class ClipTimeline {
  const ClipTimeline._(this.moments);

  /// [sourceTimesUs] holds the file's own time stamp of every decoded frame, in presentation
  /// order, null where there is none.
  ///
  /// The rule is the engine's: a stamp becomes whole milliseconds (half a millisecond upwards),
  /// time counts from the first stamp there is, and a frame with no stamp, or with a time that
  /// does not come after the last usable one, is left out.
  factory ClipTimeline.fromSourceTimes(Iterable<int?> sourceTimesUs) {
    final moments = <FrameMoment>[];
    int? origin;
    var frameIndex = 0;
    for (final us in sourceTimesUs) {
      if (us != null) {
        final ms = (us / 1000 + 0.5).floor();
        origin ??= ms;
        final time = ms - origin;
        if (time >= 0 && (moments.isEmpty || time > moments.last.timeMs)) {
          moments.add(FrameMoment(frameIndex: frameIndex, timeMs: time));
        }
      }
      frameIndex++;
    }
    return ClipTimeline._(List.unmodifiable(moments));
  }

  static const empty = ClipTimeline._([]);

  final List<FrameMoment> moments;

  int get length => moments.length;
  bool get isEmpty => moments.isEmpty;

  /// The smallest time between neighbouring frames, or null with fewer than two.
  int? get closestGapMs {
    int? closest;
    for (var i = 1; i < moments.length; i++) {
      final gap = moments[i].timeMs - moments[i - 1].timeMs;
      closest = closest == null ? gap : math.min(closest, gap);
    }
    return closest;
  }
}
