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
  Future<ProbeOutcome> probe(LocalMediaRef media, {required String clipId});

  /// Measures brightness from a few frames. This analyses what is in the picture, so the caller
  /// asks only after processing consent. `null` when this platform cannot measure it.
  Future<double?> measureBrightness(LocalMediaRef media);
}

/// Removes files ARTY is allowed to remove, and only those.
abstract interface class ClipFiles {
  /// Deletes the clip's thumbnail (always ARTY's) and, when ARTY owns it, the media copy.
  /// Never touches the user's own video.
  Future<void> release(VideoClip clip);

  /// Same, for a file that was picked but did not become a clip (cancelled or failed).
  Future<void> releaseMedia(LocalMediaRef media);
}
