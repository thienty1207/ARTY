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

  /// Why the last chosen file could not be used. Cleared by the next pick or by removing.
  /// When [clip] is also set, this is a pick that failed to start (nothing was chosen).
  final RejectionReason? failure;

  /// Brightness is being measured (needs processing consent).
  final bool analyzing;

  bool get busy => activity != SlotActivity.idle || analyzing;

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
