/// What measures one clip, and the job it gives back.
library;

import 'dart:async';

import 'package:arty/features/person_selection/domain/clip_measurement.dart';

/// Frames done of the frames the file lists.
typedef MeasureProgress = void Function(int done, int total);

/// One measuring under way. The first answer counts: what comes after it changes nothing.
class MeasuringJob {
  MeasuringJob({this.onCancel});

  /// Releases what the job holds.
  final void Function()? onCancel;
  final _done = Completer<ClipOutcome>();

  Future<ClipOutcome> get outcome => _done.future;
  bool get isDone => _done.isCompleted;

  void finish(ClipOutcome outcome) {
    if (!isDone) _done.complete(outcome);
  }

  /// The outcome is [ClipCancelled] at once.
  void cancel() {
    if (isDone) return;
    finish(const ClipCancelled());
    onCancel?.call();
  }
}

abstract interface class ClipMeasurer {
  MeasuringJob measure(MeasureRequest request, {MeasureProgress? onProgress});
}
