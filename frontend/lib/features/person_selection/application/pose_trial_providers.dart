/// What the app has of the native pose session. Everything here is null unless the trial is on
/// (ADR-033), so nothing can reach the native side by default.
library;

import 'package:arty/core/pose_trial.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/application/clip_measurer.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
import 'package:arty/features/person_selection/data/session_frame_reader.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final poseTrialProvider = Provider<bool>((ref) => isPoseTrial);

/// One for the app: a new session ends the one before, a reader's too.
final poseSessionsProvider = Provider<PoseSessions?>(
  (ref) =>
      ref.watch(poseTrialProvider) ? PoseSessions(PoseSessionHostApi()) : null,
);

/// A new reader of the clip at a path. Whoever takes it closes it.
typedef ClipFrameReaderFactory = ClipFrameReader Function(String path);

final clipFrameReaderFactoryProvider = Provider<ClipFrameReaderFactory?>((ref) {
  final sessions = ref.watch(poseSessionsProvider);
  return sessions == null ? null : (path) => SessionFrameReader(sessions, path);
});

final clipMeasurerProvider = Provider<ClipMeasurer?>((ref) {
  final sessions = ref.watch(poseSessionsProvider);
  return sessions == null
      ? null
      : SessionClipMeasurer(sessions, FollowingInIsolate());
});

/// Starts the engine on followed clips; a test puts one that fails here.
typedef MotionAnalyser = Future<MotionJob> Function(List<ClipRequest> clips);

final motionAnalyserProvider = Provider<MotionAnalyser>(
  // Values without enough evidence are not shown (ADR-030, allowed for the trial).
  (ref) =>
      (clips) => startMotionAnalysis(clips, reliableOnly: true),
);
