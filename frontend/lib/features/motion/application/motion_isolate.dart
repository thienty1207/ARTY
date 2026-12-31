/// Run an analysis off the UI thread (native platforms; web has no isolates). The work is a
/// long synchronous computation, so cancelling kills the isolate at once; a result that arrives
/// after [MotionJob.cancel] is never published.
library;

import 'dart:async';
import 'dart:isolate';

import '../domain/motion_result.dart';
import '../domain/pose_sequence.dart';
import '../domain/reliability.dart';
import 'analyze_motion.dart';

/// One clip and the facts its analysis needs; sent to the worker isolate as is.
class ClipRequest {
  const ClipRequest(this.pose, {this.dominantFoot, this.contactPtsMs});

  final PoseSequence pose;
  final Side? dominantFoot;
  final int? contactPtsMs;
}

class MotionJob {
  MotionJob._(this._completer, this._exited);

  final Completer<List<ClipMotion>> _completer;
  final Completer<void> _exited;
  Isolate? _isolate;

  /// The clips' motion in request order, or [MotionCancelled] / the analysis error.
  Future<List<ClipMotion>> get result => _completer.future;

  /// Completes when the worker isolate is gone (finished or killed).
  Future<void> get exited => _exited.future;

  void cancel() {
    if (!_completer.isCompleted) _completer.completeError(MotionCancelled());
    _isolate?.kill(priority: Isolate.immediate);
  }
}

/// Analyses [clips] one after the other in a new isolate.
///
/// Exactly two clips, one personal and one reference, are a session: they pass the same checks
/// as [analyzeSession] before the first is analysed, and a dominant foot given with the reference
/// clip is ignored, because the answer belongs to the user. Any other list is separate clips.
///
/// With [reliableOnly] a value that the rules of `arty.reliability` do not support is unknown,
/// with their reason (ADR-030). A value that stays is not thereby right.
Future<MotionJob> startMotionAnalysis(
  List<ClipRequest> clips, {
  bool reliableOnly = false,
}) async {
  final messages = ReceivePort();
  final exits = ReceivePort();
  final job = MotionJob._(Completer<List<ClipMotion>>(), Completer<void>());
  // A cancelled job's error is delivered to whoever awaits `result`, never unhandled.
  job.result.ignore();
  messages.listen((message) {
    final completer = job._completer;
    if (!completer.isCompleted) {
      switch (message) {
        case List<ClipMotion> results:
          completer.complete(List.unmodifiable(results));
        case MotionInputException error:
          completer.completeError(error);
        default:
          completer.completeError(StateError('motion analysis failed'));
      }
    }
    messages.close();
  });
  exits.listen((_) {
    if (!job._completer.isCompleted) {
      job._completer.completeError(StateError('the analysis isolate stopped'));
    }
    job._exited.complete();
    exits.close();
    messages.close();
  });
  job._isolate = await Isolate.spawn(
    _work,
    (messages.sendPort, List<ClipRequest>.of(clips), reliableOnly),
    onExit: exits.sendPort,
    errorsAreFatal: true,
  );
  if (job._completer.isCompleted) {
    job._isolate?.kill(priority: Isolate.immediate);
  }
  return job;
}

void _work((SendPort, List<ClipRequest>, bool) message) {
  final (port, clips, reliableOnly) = message;
  try {
    final motions = _isSession(clips)
        ? _session(clips)
        : [
            for (final clip in clips)
              analyzeClip(
                clip.pose,
                dominantFoot: clip.dominantFoot,
                contactPtsMs: clip.contactPtsMs,
              ),
          ];
    port.send(
      reliableOnly
          ? [
              for (final (i, motion) in motions.indexed)
                gate(motion, assess(clips[i].pose, motion)),
            ]
          : motions,
    );
  } on MotionInputException catch (error) {
    port.send(error);
  }
}

bool _isSession(List<ClipRequest> clips) {
  final roles = {for (final clip in clips) clip.pose.role};
  return clips.length == 2 &&
      roles.containsAll(const ['personal', 'reference']);
}

List<ClipMotion> _session(List<ClipRequest> clips) {
  // Clips in the wrong order are refused as a role_mismatch, not swapped.
  final [personal, reference] = clips;
  return analyzeSession(
    personal: personal.pose,
    reference: reference.pose,
    dominantFoot: personal.dominantFoot,
    contacts: {for (final clip in clips) clip.pose.clipId: ?clip.contactPtsMs},
  );
}
