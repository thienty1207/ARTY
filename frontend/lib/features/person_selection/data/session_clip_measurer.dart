/// [ClipMeasurer] over the native pose session.
library;

import 'dart:async';

import 'package:arty/features/person_selection/application/clip_measurer.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';

class SessionClipMeasurer implements ClipMeasurer {
  SessionClipMeasurer(this._sessions, this._runner);

  final PoseSessions _sessions;
  final FollowingRunner _runner;

  /// Opens a session of its own, which ends the one before, and closes it with the outcome.
  @override
  MeasuringJob measure(MeasureRequest request, {MeasureProgress? onProgress}) {
    final session = _sessions.start();
    MeasuringJob? following;
    final job = MeasuringJob(
      onCancel: () {
        following?.cancel();
        unawaited(session.close());
      },
    );
    unawaited(() async {
      ClipOutcome outcome;
      try {
        final clip = await session.call(
          (api) => api.open(session.id, request.path),
        );
        if (job.isDone) return;
        following = _runner.start(
          FollowingRequest(sessionId: session.id, clip: clip, measure: request),
          onProgress: (done, total) {
            if (!job.isDone) onProgress?.call(done, total);
          },
        );
        outcome = await following!.outcome;
      } on ClipReadFailure catch (failure) {
        outcome = ClipFailed(failure);
      }
      // Somebody else started a session: whatever the worker was answered, it was stopped.
      if (session.isClosed ||
          outcome is ClipFailed && outcome.failure.code == 'cancelled') {
        outcome = const ClipCancelled();
      }
      await session.close();
      job.finish(outcome);
    }());
    return job;
  }
}
