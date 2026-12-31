/// [ClipFrameReader] over a native pose session.
library;

import 'package:arty/features/motion/domain/selection/bodies.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/tracks.dart';
import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/widgets.dart';

/// The longer side of a shown picture, in pixels.
const _previewSide = 1280;

/// The people of one picture: the boxes around the landmarks the engine may measure, for those it
/// can follow at all, each of them once.
List<FoundPerson> peopleIn(SeenPoses seen, PictureSize size, int timeMs) {
  double across(double x) => (x / size.width).clamp(0, 1);
  double down(double y) => (y / size.height).clamp(0, 1);
  return [
    for (final body in onceEach([
      for (final values in seen.poses) ?Body.of(Pose(values), timeMs, size),
    ]))
      if (across(body.edges.left) < across(body.edges.right) &&
          down(body.edges.top) < down(body.edges.bottom))
        FoundPerson(
          left: across(body.edges.left),
          top: down(body.edges.top),
          right: across(body.edges.right),
          bottom: down(body.edges.bottom),
        ),
  ];
}

class SessionFrameReader implements ClipFrameReader {
  SessionFrameReader(
    this._sessions,
    this._path, {
    this.variant = kTrialPoseVariant,
  });

  final PoseSessions _sessions;

  /// Never logged: it can name the user.
  final String _path;
  final String variant;

  PoseSession? _session;
  bool _closed = false;
  ClipTimeline _timeline = ClipTimeline.empty;
  List<int> _timesUs = const [];
  PictureSize _size = (width: 0, height: 0);

  /// Pixels of the upright picture, once [open] has answered.
  PictureSize get size => _size;

  @override
  Future<ClipTimeline> open() async {
    if (_closed) throw const ClipReadFailure('cancelled');
    final session = _session = _sessions.start();
    final clip = await session.call((api) => api.open(session.id, _path));
    _size = (width: clip.width, height: clip.height);
    _timesUs = clip.sourceTimesUs;
    return _timeline = ClipTimeline.fromSourceTimes(_timesUs);
  }

  @override
  Future<ShownFrame> frameAt(int index) async {
    final session = _session;
    if (session == null) throw const ClipReadFailure('cancelled');
    final moment = _timeline.moments[index];
    final shown = await session.call(
      (api) =>
          api.showFrame(session.id, moment.frameIndex, _previewSide, variant),
    );
    if (shown.sourceTimeUs != _timesUs[moment.frameIndex]) {
      throw const ClipReadFailure('decode_failed');
    }
    return ShownFrame(
      moment: moment,
      people: peopleIn(shown.seen, _size, moment.timeMs),
      aspectRatio: _size.width / _size.height,
      picture: Image.memory(
        shown.jpeg,
        fit: BoxFit.fill,
        gaplessPlayback: true,
        excludeFromSemantics: true,
      ),
    );
  }

  @override
  Future<void> close() async {
    _closed = true;
    await _session?.close();
  }
}
