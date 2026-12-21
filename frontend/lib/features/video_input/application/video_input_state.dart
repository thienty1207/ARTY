import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

/// What a slot is doing right now. Only the UI cares; the manifest has no such thing.
enum SlotActivity {
  /// Nothing running.
  idle,

  /// The system picker is open.
  picking,

  /// Reading the chosen file (structure, thumbnail).
  probing,
}

/// One input slot: the clip it holds (if any), what it is doing, and the last thing that went
/// wrong while choosing for it.
class SlotState {
  const SlotState({
    this.clip,
    this.activity = SlotActivity.idle,
    this.failure,
    this.analyzing = false,
  });

  final VideoClip? clip;
  final SlotActivity activity;

  /// Why the last attempt to choose a video did not give a clip. Cleared by a new result, by
  /// removing, or by the user deciding to keep the current clip. Cancelling a later picker
  /// leaves it as it was.
  final RejectionReason? failure;

  /// Brightness is being measured (needs processing consent).
  final bool analyzing;

  bool get busy => activity != SlotActivity.idle || analyzing;

  /// A picker is open or a file is being read: the clip of this slot may be about to change.
  bool get changing => activity != SlotActivity.idle;

  /// A new video could not be used and a usable previous one is still here. Nothing may be
  /// prepared until the user tries again or says to keep the previous one.
  bool get unresolvedReplacement =>
      clip != null && !clip!.rejected && failure != null && !changing;

  SlotState copyWith({
    VideoClip? clip,
    bool clearClip = false,
    SlotActivity? activity,
    RejectionReason? failure,
    bool clearFailure = false,
    bool? analyzing,
  }) => SlotState(
    clip: clearClip ? null : (clip ?? this.clip),
    activity: activity ?? this.activity,
    failure: clearFailure ? null : (failure ?? this.failure),
    analyzing: analyzing ?? this.analyzing,
  );
}

class VideoInputState {
  const VideoInputState({
    required this.session,
    this.personal = const SlotState(),
    this.reference = const SlotState(),
    this.manifest,
    this.blockers = const [],
    this.showBlockers = false,
  });

  final VideoInputSession session;
  final SlotState personal;
  final SlotState reference;

  /// Set when the user has prepared the clips and everything was in order. Any later edit
  /// clears it, so a manifest never outlives the facts it describes.
  final VideoManifest? manifest;

  /// What still stops `ready`, recomputed on every change.
  final List<ReadinessBlocker> blockers;

  /// True after the user pressed the main action while something was missing.
  final bool showBlockers;

  SlotState slot(VideoRole role) =>
      role == VideoRole.personal ? personal : reference;

  bool get checksRunning => personal.busy || reference.busy;

  bool get clipsChanging => personal.changing || reference.changing;

  Set<VideoRole> get unresolvedReplacements => {
    for (final role in VideoRole.values)
      if (slot(role).unresolvedReplacement) role,
  };

  bool get isReady => blockers.isEmpty;

  VideoInputState copyWith({
    VideoInputSession? session,
    SlotState? personal,
    SlotState? reference,
    VideoManifest? manifest,
    bool clearManifest = false,
    List<ReadinessBlocker>? blockers,
    bool? showBlockers,
  }) => VideoInputState(
    session: session ?? this.session,
    personal: personal ?? this.personal,
    reference: reference ?? this.reference,
    manifest: clearManifest ? null : (manifest ?? this.manifest),
    blockers: blockers ?? this.blockers,
    showBlockers: showBlockers ?? this.showBlockers,
  );
}
