/// What reads one clip for the person selection screens.
library;

import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter/widgets.dart';

/// One frame as shown: picture, moment and people from one answer of the reader, so that a screen
/// can never pair the picture of one frame with the people or the time of another.
class ShownFrame extends FramePeople {
  ShownFrame({
    required super.moment,
    required super.people,
    required this.picture,
    required this.aspectRatio,
  });

  /// What draws this frame, upright (a texture or a small decoded image). No raw frame is held
  /// in the app's state.
  final Widget picture;

  /// Width over height of the upright picture.
  final double aspectRatio;
}

/// Reads one clip. Whoever it is handed to closes it, once; a new clip means a new reader.
abstract interface class ClipFrameReader {
  /// The clip's frames, built with [ClipTimeline.fromSourceTimes] from the stamps of the same
  /// decoder the pose engine is fed by. Empty when no frame has a usable time.
  Future<ClipTimeline> open();

  /// The frame at [index] of the timeline's moments, carrying that very moment. The boxes are in
  /// shares of the upright picture, and the same frame gives the same boxes every time it is
  /// asked for. Answers may come back in any order.
  Future<ShownFrame> frameAt(int index);

  /// Releases the decoder. May be called while [open] or [frameAt] has not answered.
  Future<void> close();
}
