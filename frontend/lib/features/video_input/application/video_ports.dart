import 'dart:async';

import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

/// Outcome of opening the system picker.
sealed class PickOutcome {
  const PickOutcome();
}

/// The user chose a file. [media] is where it is now; [ownedByArty] is true only if ARTY wrote it.
class Picked extends PickOutcome {
  const Picked(this.media);
  final LocalMediaRef media;
}

/// The user closed the picker without choosing. Not an error.
class PickCancelled extends PickOutcome {
  const PickCancelled();
}

class PickFailed extends PickOutcome {
  const PickFailed(this.reason);
  final RejectionReason reason;
}

/// Opens the system picker. The only implementation that touches `image_picker`.
abstract interface class VideoPicker {
  /// Opens the picker for one video. Never opens a camera (S002 only imports existing videos).
  Future<PickOutcome> pickVideo(VideoRole role);

  /// Android can kill the activity while the picker is open; the picked file is then recovered
  /// here after the app restarts. `null` when nothing was lost.
  Future<Picked?> recoverLostPick();
}

sealed class ProbeOutcome {
  const ProbeOutcome();
}

/// The owner withdrew the task (clip removed or replaced, session left, probe gave up) before it
/// finished. Nothing was learned and nothing may be shown.
class ProbeCancelled extends ProbeOutcome {
  const ProbeCancelled();
}

class ProbeSucceeded extends ProbeOutcome {
  const ProbeSucceeded(this.metadata, {this.thumbnail});
  final VideoMetadata metadata;
  final ThumbnailRef? thumbnail;
}

/// The file could not be used. Not a thrown error: the reason is data the UI explains.
class ProbeFailed extends ProbeOutcome {
  const ProbeFailed(this.reason);
  final RejectionReason reason;
}

/// Looks inside a picked file. Implementations never put frames or Base64 through a channel.
abstract interface class MediaProbe {
  /// Container, tracks, duration, size, rotation, decoder support and a small thumbnail.
  /// Needs no consent: it reads the file's structure so the user can see what they picked.
  /// [maxSizeBytes] lets the platform refuse an oversized file before it opens it. [cancel] ends the
  /// task as early as the platform allows (before the next frame is read).
  Future<ProbeOutcome> probe(
    LocalMediaRef media, {
    required String clipId,
    int? maxSizeBytes,
    CancelToken? cancel,
  });

  /// Measures brightness from a few frames. This analyses what is in the picture, so the caller
  /// asks only after processing consent. `null` when this platform cannot measure it.
  /// Cancelling [cancel] stops the platform before it reads another frame; the result is then `null`.
  Future<double?> measureBrightness(LocalMediaRef media, {CancelToken? cancel});
}

/// Removes files ARTY is allowed to remove, and only those.
abstract interface class ClipFiles {
  /// Deletes the clip's thumbnail (always ARTY's) and, when ARTY owns it, the media copy.
  /// Never touches the user's own video.
  Future<void> release(VideoClip clip);

  /// Same, for a file that was picked but did not become a clip (cancelled or failed).
  Future<void> releaseMedia(LocalMediaRef media);

  /// Removes ARTY's own thumbnails left behind by an earlier run (a crash or a kill). Looks only in
  /// ARTY's thumbnail folder, only at `thumb_<id>.jpg` regular files, only when older than a few
  /// minutes. Never touches the user's videos or the picker's copies.
  Future<void> sweepStale();

  /// Removes the picker's copies that an earlier run left behind (the app was swiped away, crashed
  /// or was killed). Ask only after [VideoPicker.recoverLostPick] has answered. [held] names every
  /// file this session was handed; [pickerBusy] is true while another one may be on its way. Both
  /// are asked again before each deletion.
  Future<void> sweepStaleCopies({
    required Iterable<String> Function() held,
    required bool Function() pickerBusy,
  });
}

/// How the owner of a task withdraws it. Pure Dart: the same token reaches the platform adapter,
/// which forwards the cancellation to the native worker by task id.
class CancelToken {
  bool _cancelled = false;
  final List<void Function()> _listeners = [];

  bool get isCancelled => _cancelled;

  /// Cancels once. Later calls do nothing, so a token can be cancelled from several places.
  void cancel() {
    if (_cancelled) return;
    _cancelled = true;
    final listeners = List.of(_listeners);
    _listeners.clear();
    for (final listener in listeners) {
      listener();
    }
  }

  /// Runs [listener] when the token is cancelled (at once if it already is).
  void onCancel(void Function() listener) {
    if (_cancelled) {
      listener();
    } else {
      _listeners.add(listener);
    }
  }

  /// Completes with `true` when cancelled. Never completes if the token is not cancelled.
  Future<bool> get whenCancelled {
    final done = Completer<bool>();
    onCancel(() => done.complete(true));
    return done.future;
  }
}
