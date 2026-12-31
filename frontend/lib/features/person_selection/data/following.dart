/// The following of one person through an open session: every frame decoded, asked about and
/// kept. In the app it runs in a background isolate.
library;

import 'dart:isolate';
import 'dart:typed_data';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/domain/selection/pictures.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:arty/features/person_selection/application/clip_measurer.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';

/// An opened clip and what to do with it; sent to the worker isolate as is.
class FollowingRequest {
  const FollowingRequest({
    required this.sessionId,
    required this.clip,
    required this.measure,
  });

  final String sessionId;
  final OpenedClip clip;
  final MeasureRequest measure;
}

/// The eyes of the following: the held frame of the native session.
class SessionEyes implements FrameEyes {
  SessionEyes(
    this._api,
    this._sessionId,
    this._size, {
    this.isStopped = _never,
  });

  /// Once true, nothing more is asked of the session.
  final bool Function() isStopped;

  Future<T> _ask<T>(Future<T> Function() call) async {
    if (isStopped()) throw const ClipReadFailure('cancelled');
    final answer = await call();
    if (isStopped()) throw const ClipReadFailure('cancelled');
    return answer;
  }

  final PoseSessionHostApi _api;
  final String _sessionId;
  final PictureSize _size;

  /// A region that is not wholly inside the picture has nobody in it, and is not asked for.
  @override
  Future<List<List<Pose>>> look(List<Region> regions) async {
    final asked = [
      for (final (i, r) in regions.indexed)
        if (r.left >= 0 &&
            r.top >= 0 &&
            r.width > 0 &&
            r.height > 0 &&
            r.left + r.width <= _size.width &&
            r.top + r.height <= _size.height)
          i,
    ];
    final found = List.generate(regions.length, (_) => <Pose>[]);
    if (asked.isEmpty) return found;
    final answers = await _ask(
      () => _api.look(_sessionId, [
        for (final i in asked)
          PixelRegion(
            left: regions[i].left,
            top: regions[i].top,
            width: regions[i].width,
            height: regions[i].height,
          ),
      ]),
    );
    if (answers.length != asked.length) {
      throw StateError('one answer for each region');
    }
    for (final (at, i) in asked.indexed) {
      found[i] = [for (final values in answers[at].poses) Pose(values)];
    }
    return found;
  }

  @override
  Future<Uint8List> colours(Int32List xy) =>
      _ask(() => _api.colours(_sessionId, xy));
}

/// Never throws: every end is an outcome. [isStopped] is asked after each wait.
Future<ClipOutcome> followSession(
  PoseSessionHostApi api,
  FollowingRequest request, {
  required MeasureProgress onProgress,
  bool Function() isStopped = _never,
}) async {
  try {
    return await _follow(api, request, onProgress, isStopped);
  } on MotionInputException catch (error) {
    return ClipFailed(ClipReadFailure(error.code));
  } on Object catch (error) {
    final failure = readFailureOf(error);
    return failure.code == 'cancelled'
        ? const ClipCancelled()
        : ClipFailed(failure);
  }
}

bool _never() => false;

const _otherFrames = ClipFailed(ClipReadFailure('decode_failed'));

/// Follows with the choices as they are. Where one of them meets more than one body, it is asked
/// again with the box of the person the app showed, once, and the clip is followed anew: most
/// often the second body is one that the model made up around a person who is alone.
Future<ClipOutcome> _follow(
  PoseSessionHostApi api,
  FollowingRequest request,
  MeasureProgress onProgress,
  bool Function() isStopped,
) async {
  var choices = request.measure.choices;
  final askedAgain = <int>{};
  var told = 0;
  while (true) {
    BoxChoice? box;
    final outcome = await _followOnce(
      api,
      request,
      choices,
      (done, total) {
        if (done > told) onProgress(told = done, total);
      },
      isStopped,
      settles: (timeMs) => (box = _shownAt(timeMs, choices, request)) != null,
    );
    if (outcome != null) {
      return switch (outcome) {
        // He was shown, so "nobody there" would not be true to the user: it stays what the choice
        // itself met.
        ClipNobody(:final at, reason: SubjectReason.nobodyThere, :final kept)
            when askedAgain.contains(at.timeMs) =>
          ClipNobody(at, SubjectReason.moreThanOneThere, kept),
        _ => outcome,
      };
    }
    askedAgain.add(box!.timeMs);
    choices = [
      for (final choice in choices)
        choice.timeMs == box!.timeMs ? box! : choice,
    ];
  }
}

/// The box shown for the choice of [timeMs], unless that choice is one already.
BoxChoice? _shownAt(
  int timeMs,
  List<SubjectChoice> choices,
  FollowingRequest request,
) => choices.any((c) => c.timeMs == timeMs && c is! BoxChoice)
    ? request.measure.shown.where((box) => box.timeMs == timeMs).firstOrNull
    : null;

/// Null when a choice met more than one and [settles] has another way to ask for it.
Future<ClipOutcome?> _followOnce(
  PoseSessionHostApi api,
  FollowingRequest request,
  List<SubjectChoice> choices,
  MeasureProgress onProgress,
  bool Function() isStopped, {
  required bool Function(int timeMs) settles,
}) async {
  final FollowingRequest(:sessionId, :clip, :measure) = request;
  final total = clip.sourceTimesUs.length;
  final started = await api.startFollowing(sessionId, measure.variant);
  if (isStopped()) return const ClipCancelled();
  final size = (width: clip.width, height: clip.height);
  final subject = SelectedSubject(
    choices,
    eyes: SessionEyes(api, sessionId, size, isStopped: isStopped),
    size: size,
  );
  final follower = ClipFollower(
    ClipFacts(
      clipId: measure.clipId,
      role: measure.role.name,
      rotationDegrees: clip.rotationDegrees,
      codec: clip.mimeType,
      decoderName: started.decoderName,
      decoderVersion: started.decoderVersion,
      modelId: started.modelId,
      modelVariant: measure.variant,
      modelVersion: started.modelVersion,
      modelSha256: started.modelSha256,
      runtime: started.runtime,
      runtimeVersion: started.runtimeVersion,
      maxPoses: started.maxPoses,
    ),
    subject,
  );
  var done = 0;
  var everFollowed = false;
  while (true) {
    final frame = await api.next(sessionId);
    if (isStopped()) return const ClipCancelled();
    if (frame == null) break;
    // The times the user chose on are those of the list.
    if (!frame.asListed || done >= total) return _otherFrames;
    await follower.add(frame.sourceTimeUs);
    if (isStopped()) return const ClipCancelled();
    final step = subject.trace.lastOrNull;
    if (step != null &&
        step.state == SubjectState.notStarted &&
        step.reason == SubjectReason.moreThanOneThere &&
        settles(step.ptsMs)) {
      return null;
    }
    onProgress(++done, total);
    if (step != null &&
        step.state == SubjectState.lost &&
        choices.last.timeMs <= step.ptsMs) {
      // Only a later choice could find him again, so the rest has no pose of him: the frames are
      // named from the list instead of decoded, and the user is told now.
      for (final timeUs in clip.sourceTimesUs.skip(done)) {
        await follower.add(timeUs);
      }
      return _ending(follower.finish(), subject.trace);
    }
    if (!everFollowed) {
      everFollowed = step?.state == SubjectState.following;
      // With no later choice left, nothing of the rest can be measured.
      if (step != null &&
          step.state == SubjectState.notStarted &&
          choices.last.timeMs <= step.ptsMs) {
        return ClipNobody(
          FrameMoment(frameIndex: frame.index, timeMs: step.ptsMs),
          step.reason!,
          null,
        );
      }
    }
  }
  if (done < total) return _otherFrames;
  return _ending(follower.finish(), subject.trace);
}

/// What the last frames say: whether he is still there, and if not, since when.
ClipOutcome _ending(FollowedClip followed, List<SubjectStep> trace) {
  if (trace.isEmpty) return const ClipFailed(ClipReadFailure('no_frames'));
  final end = trace.last;
  if (end.state != SubjectState.lost &&
      end.state != SubjectState.notStarted &&
      end.state != SubjectState.beforeSelection) {
    return ClipComplete(followed);
  }
  var first = trace.length - 1;
  while (first > 0 && trace[first - 1].state == end.state) {
    first--;
  }
  final since = trace[first].ptsMs;
  final at = FrameMoment(
    frameIndex: followed.sequence.frames
        .firstWhere((frame) => frame.ptsMs == since)
        .index,
    timeMs: since,
  );
  if (end.state == SubjectState.lost) {
    return ClipLost(
      at,
      end.reason == SubjectReason.notSeen
          ? LostReason.hidden
          : LostReason.alike,
      followed,
    );
  }
  // A choice later than the last frame is one of a time that the clip does not have.
  return ClipNobody(
    at,
    end.state == SubjectState.beforeSelection
        ? SubjectReason.noFrameAtThatTime
        : end.reason!,
    trace.any((step) => step.state == SubjectState.following) ? followed : null,
  );
}

/// Runs a following.
abstract interface class FollowingRunner {
  MeasuringJob start(
    FollowingRequest request, {
    required MeasureProgress onProgress,
  });
}

/// On the isolate of the caller.
class FollowingHere implements FollowingRunner {
  FollowingHere(this._api);

  final PoseSessionHostApi _api;

  @override
  MeasuringJob start(
    FollowingRequest request, {
    required MeasureProgress onProgress,
  }) {
    final job = MeasuringJob();
    followSession(
      _api,
      request,
      onProgress: (done, total) {
        if (!job.isDone) onProgress(done, total);
      },
      isStopped: () => job.isDone,
    ).then(job.finish);
    return job;
  }
}

/// Makes the bridge inside the worker; it has to be sendable to it.
typedef PoseApiConnector = PoseSessionHostApi Function(RootIsolateToken? token);

PoseSessionHostApi _platformApi(RootIsolateToken? token) {
  BackgroundIsolateBinaryMessenger.ensureInitialized(token!);
  return PoseSessionHostApi();
}

/// In an isolate of its own, so that no frame's work is done on the UI thread. A cancelled job
/// kills it: what it had asked for is answered to nobody, and the session is closed by its owner.
class FollowingInIsolate implements FollowingRunner {
  FollowingInIsolate({this.connect = _platformApi});

  final PoseApiConnector connect;

  @override
  MeasuringJob start(
    FollowingRequest request, {
    required MeasureProgress onProgress,
  }) {
    final messages = ReceivePort();
    Isolate? worker;
    final job = MeasuringJob(
      onCancel: () {
        messages.close();
        worker?.kill(priority: Isolate.immediate);
      },
    );
    void end(ClipOutcome outcome) {
      messages.close();
      job.finish(outcome);
    }

    const died = ClipFailed(ClipReadFailure('unknown'));
    messages.listen((message) {
      switch (message) {
        case (int done, int total):
          if (!job.isDone) onProgress(done, total);
        case ClipOutcome outcome:
          end(outcome);
        default:
          // The exit, or an error that ends in one.
          end(died);
      }
    });
    // Everything on one port: the outcome arrives before the notice of the exit.
    Isolate.spawn(
      _work,
      (messages.sendPort, request, connect, RootIsolateToken.instance),
      onExit: messages.sendPort,
      errorsAreFatal: true,
    ).then((isolate) {
      worker = isolate;
      if (job.isDone) isolate.kill(priority: Isolate.immediate);
    }, onError: (Object _) => end(died));
    return job;
  }
}

Future<void> _work(
  (SendPort, FollowingRequest, PoseApiConnector, RootIsolateToken?) message,
) async {
  final (port, request, connect, token) = message;
  final outcome = await followSession(
    connect(token),
    request,
    onProgress: (done, total) => port.send((done, total)),
  );
  // The channel to the platform would keep the isolate alive.
  Isolate.exit(port, outcome);
}
