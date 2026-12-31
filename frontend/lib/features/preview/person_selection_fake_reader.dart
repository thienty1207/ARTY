import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/preview/person_selection_figures.dart';

/// A made-up clip of drawn figures behind the reader's port, for the preview and for tests.
class DrawnClipReader implements ClipFrameReader {
  DrawnClipReader({
    required List<int?> sourceTimesUs,
    required this.figures,
    this.kick,
  }) : timeline = ClipTimeline.fromSourceTimes(sourceTimesUs);

  /// [frames] stamps at an even [framesPerSecond]; a real clip need not be even.
  static List<int> evenTimes(int frames, int framesPerSecond) => [
    for (var i = 0; i < frames; i++) i * 1000000 ~/ framesPerSecond,
  ];

  final ClipTimeline timeline;
  final List<DrawnFigure> Function(FrameMoment moment) figures;
  final double? Function(FrameMoment moment)? kick;

  /// The frame at [index] at once: a drawing needs no decoder.
  ShownFrame shownAt(int index) {
    final moment = timeline.moments[index];
    final drawn = figures(moment);
    return ShownFrame(
      moment: moment,
      people: [for (final figure in drawn) figure.box],
      picture: DrawnFrame(figures: drawn, kick: kick?.call(moment)),
      aspectRatio: 3 / 4,
    );
  }

  @override
  Future<ClipTimeline> open() async => timeline;

  @override
  Future<ShownFrame> frameAt(int index) async => shownAt(index);

  @override
  Future<void> close() async {}
}
