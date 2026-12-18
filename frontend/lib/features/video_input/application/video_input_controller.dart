import 'dart:async';

import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// The guided questions asked about each clip.
enum Question { singlePerson, fullBody, lighting }

/// How long reading a file may take before it counts as a failure. A backstop above the
/// adapters' own timeouts, so the UI can never wait forever.
const Duration kProbeBackstop = Duration(seconds: 45);

/// S002 session owner. Everything that can change a clip goes through here, so there is one
/// place that orders asynchronous results.
///
/// Rules this class keeps:
///  * Each slot has a generation. A result that comes back for an older generation (the clip was
///    replaced or removed while it was being read) is thrown away and its files are released.
///  * A slot with a picker open or a file being read ignores further picks (double tap).
///  * Brightness is measured only while processing consent is given; withdrawing consent
///    discards running and finished measurements.
///  * Only files inside ARTY's temporary directory are ever deleted (see [ClipFiles]).
///  * The state is auto-disposed with the screen: leaving ends the session and cleans up.
final videoInputControllerProvider =
    NotifierProvider.autoDispose<VideoInputController, VideoInputState>(
      VideoInputController.new,
    );

class VideoInputController extends Notifier<VideoInputState> {
  late final VideoPicker _picker;
  late final MediaProbe _probe;
  late final ClipFiles _files;
  late final VideoInputLimits _limits;
  late final IdGenerator _newId;
  late final Clock _now;

  final Map<VideoRole, int> _generation = {
    VideoRole.personal: 0,
    VideoRole.reference: 0,
  };
  int _consentEpoch = 0;
  bool _alive = true;

  /// Clips currently held, so that the session can clean up after the notifier is gone.
  final Map<VideoRole, VideoClip> _held = {};

  @override
  VideoInputState build() {
    _picker = ref.read(videoPickerProvider);
    _probe = ref.read(mediaProbeProvider);
    _files = ref.read(clipFilesProvider);
    _limits = ref.read(videoInputLimitsProvider);
    _newId = ref.read(idGeneratorProvider);
    _now = ref.read(clockProvider);
    _alive = true;
    ref.onDispose(() {
      _alive = false;
      for (final clip in _held.values) {
        unawaited(_files.release(clip));
      }
      _held.clear();
    });
    return _derive(
      VideoInputState(session: VideoInputSession(sessionId: _newId())),
    );
  }

  int _bump(VideoRole role) => _generation[role] = _generation[role]! + 1;

  // ---- reading ----

  /// Where the file of a clip is, for the next step in the same session. `null` when unknown.
  LocalMediaRef? mediaFor(String clipId) {
    for (final role in VideoRole.values) {
      final clip = state.session.clipFor(role);
      if (clip != null && clip.id == clipId) return clip.media;
    }
    return null;
  }

  // ---- choosing clips ----

  /// Opens the system picker for [role]. The caller must have shown the rights acknowledgement
  /// and pass `true` only if the user gave it for this clip.
  Future<void> pick(VideoRole role, {required bool rightsAcknowledged}) async {
    if (!rightsAcknowledged || !_alive) return;
    if (state.slot(role).activity != SlotActivity.idle) return;
    final generation = _bump(role);
    final rightsAt = _now();
    _updateSlot(
      role,
      (s) => s.copyWith(activity: SlotActivity.picking, clearFailure: true),
    );

    PickOutcome outcome;
    try {
      outcome = await _picker.pickVideo(role);
    } on Object {
      // Never show raw exception text: it may carry a path.
      outcome = const PickFailed(RejectionReason.accessDenied);
    }
    if (!_alive || _generation[role] != generation) {
      if (outcome is Picked) await _files.releaseMedia(outcome.media);
      return;
    }
    switch (outcome) {
      case PickCancelled():
        _updateSlot(role, (s) => s.copyWith(activity: SlotActivity.idle));
      case PickFailed(:final reason):
        _updateSlot(
          role,
          (s) => s.copyWith(activity: SlotActivity.idle, failure: reason),
        );
      case Picked(:final media):
        _updateSlot(role, (s) => s.copyWith(activity: SlotActivity.probing));
        await _admit(role, generation, media, rightsAt);
    }
  }

  /// A pick that Android handed back after it had killed the activity. The role is not known
  /// any more, so the file goes to the first empty slot, and the user must confirm the rights.
  Future<void> recoverLostPick() async {
    if (!_alive) return;
    Picked? picked;
    try {
      picked = await _picker.recoverLostPick();
    } on Object {
      return; // nothing to recover, or the file is gone: not an error for the user
    }
    if (picked == null) return;
    VideoRole? target;
    for (final role in VideoRole.values) {
      final slot = state.slot(role);
      if (slot.clip == null && slot.activity == SlotActivity.idle) {
        target = role;
        break;
      }
    }
    if (!_alive || target == null) {
      await _files.releaseMedia(picked.media);
      return;
    }
    final generation = _bump(target);
    _updateSlot(
      target,
      (s) => s.copyWith(activity: SlotActivity.probing, clearFailure: true),
    );
    await _admit(target, generation, picked.media, null);
  }

  Future<void> _admit(
    VideoRole role,
    int generation,
    LocalMediaRef media,
    DateTime? rightsAt,
  ) async {
    final clipId = _newId();
    final outcome = await _probeSafely(media, clipId);
    final stale = !_alive || _generation[role] != generation;
    switch (outcome) {
      case ProbeFailed(:final reason):
        await _files.releaseMedia(media);
        if (stale) return;
        // The replacement could not be used and the old clip is no longer shown, so its files go.
        final previous = _held[role];
        _dropClip(role);
        _setSlot(role, SlotState(failure: reason));
        if (previous != null) await _files.release(previous);
      case ProbeSucceeded(:final metadata, :final thumbnail):
        final clip = VideoClip(
          id: clipId,
          role: role,
          metadata: metadata,
          validation: validateVideo(metadata, _limits),
          thumbnail: thumbnail,
          media: media,
          rightsAcknowledgedAt: rightsAt,
        );
        if (stale) {
          await _files.release(clip);
          return;
        }
        final previous = _held[role];
        _putClip(role, clip, clearAngle: true);
        _setSlot(role, SlotState(clip: clip));
        if (previous != null) await _releaseReplaced(previous, media);
        unawaited(_measureBrightness(role, clip));
    }
  }

  Future<ProbeOutcome> _probeSafely(LocalMediaRef media, String clipId) async {
    try {
      return await _probe.probe(media, clipId: clipId).timeout(kProbeBackstop);
    } on TimeoutException {
      return const ProbeFailed(RejectionReason.timedOut);
    } on Object {
      return const ProbeFailed(RejectionReason.unreadable);
    }
  }

  /// Releases the clip that was replaced. If the user picked the very same file again, only its
  /// thumbnail goes: the media file is now the new clip's.
  Future<void> _releaseReplaced(VideoClip old, LocalMediaRef newMedia) =>
      _files.release(
        old.media?.path == newMedia.path ? old.copyWith(clearMedia: true) : old,
      );

  /// Removes a clip, cancels what is running for it and releases its files.
  Future<void> remove(VideoRole role) async {
    if (!_alive) return;
    _bump(role);
    final old = _held[role];
    _dropClip(role);
    _setSlot(role, const SlotState());
    if (old != null) await _files.release(old);
  }

  // ---- decisions ----

  void acknowledgeRights(VideoRole role) {
    final clip = state.session.clipFor(role);
    if (clip == null) return;
    _replaceClip(role, clip.copyWith(rightsAcknowledgedAt: _now()));
  }

  void setAnswer(VideoRole role, Question question, Answer answer) {
    final clip = state.session.clipFor(role);
    if (clip == null) return;
    final answers = switch (question) {
      Question.singlePerson => clip.answers.copyWith(singlePerson: answer),
      Question.fullBody => clip.answers.copyWith(fullBody: answer),
      Question.lighting => clip.answers.copyWith(lighting: answer),
    };
    _replaceClip(role, clip.copyWith(answers: answers));
  }

  void setAngleSimilar(Answer answer) => _update(
    (s) => s.copyWith(session: s.session.copyWith(angleSimilar: answer)),
  );

  void setDominantFoot(DominantFoot foot) => _update(
    (s) => s.copyWith(session: s.session.copyWith(dominantFoot: foot)),
  );

  /// Grants or withdraws permission for ARTY to analyse the clips on this device.
  void setProcessingConsent(bool granted) {
    _consentEpoch++;
    if (granted) {
      _update(
        (s) => s.copyWith(
          session: s.session.copyWith(processingConsentAt: _now()),
        ),
      );
      for (final role in VideoRole.values) {
        final clip = state.session.clipFor(role);
        if (clip != null) unawaited(_measureBrightness(role, clip));
      }
      return;
    }
    // Withdrawn: running work is orphaned by the new epoch, and what it already produced goes.
    for (final role in VideoRole.values) {
      final clip = state.session.clipFor(role);
      if (clip != null) {
        _putClip(role, clip.copyWith(clearMeasuredMeanLuma: true));
      }
    }
    _update(
      (s) => s.copyWith(
        session: s.session.copyWith(clearProcessingConsent: true),
        personal: s.personal.copyWith(
          clip: _held[VideoRole.personal],
          analyzing: false,
        ),
        reference: s.reference.copyWith(
          clip: _held[VideoRole.reference],
          analyzing: false,
        ),
      ),
    );
  }

  void dismissFailure(VideoRole role) =>
      _updateSlot(role, (s) => s.copyWith(clearFailure: true));

  /// The main action. Returns the manifest when everything is in order; otherwise returns
  /// `null` and the state lists what is missing. Nothing leaves the device either way.
  VideoManifest? prepare() {
    if (state.blockers.isNotEmpty) {
      state = state.copyWith(showBlockers: true);
      return null;
    }
    final manifest = VideoManifest.build(state.session, _limits, now: _now());
    if (manifest == null) {
      state = state.copyWith(showBlockers: true);
      return null;
    }
    state = state.copyWith(manifest: manifest, showBlockers: false);
    return manifest;
  }

  // ---- brightness ----

  Future<void> _measureBrightness(VideoRole role, VideoClip clip) async {
    final media = clip.media;
    if (state.session.processingConsentAt == null ||
        clip.rejected ||
        media == null ||
        clip.measuredMeanLuma != null) {
      return;
    }
    final epoch = _consentEpoch;
    _updateSlot(role, (s) => s.copyWith(analyzing: true), keepManifest: true);
    double? luma;
    try {
      luma = await _probe.measureBrightness(media).timeout(kProbeBackstop);
    } on Object {
      luma = null;
    }
    final current = _alive ? state.session.clipFor(role) : null;
    if (current == null || current.id != clip.id || epoch != _consentEpoch) {
      return; // consent changed or the clip was replaced: this result is not wanted
    }
    _putClip(
      role,
      luma == null ? current : current.copyWith(measuredMeanLuma: luma),
    );
    _update(
      (s) => s.copyWith(
        personal: role == VideoRole.personal
            ? s.personal.copyWith(clip: _held[role], analyzing: false)
            : null,
        reference: role == VideoRole.reference
            ? s.reference.copyWith(clip: _held[role], analyzing: false)
            : null,
      ),
    );
  }

  // ---- state plumbing: the only places that write `state` ----

  VideoInputState _derive(VideoInputState s) => s.copyWith(
    blockers: s.session.readiness(_limits, checksRunning: s.checksRunning),
  );

  /// Applies a change and withdraws the manifest, because it no longer describes the session.
  void _update(
    VideoInputState Function(VideoInputState) change, {
    bool keepManifest = false,
  }) {
    if (!_alive) return;
    var next = change(state);
    if (!keepManifest) next = next.copyWith(clearManifest: true);
    state = _derive(next);
  }

  void _updateSlot(
    VideoRole role,
    SlotState Function(SlotState) change, {
    bool keepManifest = false,
  }) => _update(
    (s) => role == VideoRole.personal
        ? s.copyWith(personal: change(s.personal))
        : s.copyWith(reference: change(s.reference)),
    keepManifest: keepManifest,
  );

  void _setSlot(VideoRole role, SlotState slot) =>
      _updateSlot(role, (_) => slot);

  /// Records the clip in the session and in [_held]. Passing `null` empties the slot's clip.
  void _putClip(VideoRole role, VideoClip? clip, {bool clearAngle = false}) {
    if (clip == null) {
      _held.remove(role);
    } else {
      _held[role] = clip;
    }
    _update(
      (s) => s.copyWith(
        session: clearAngle
            ? s.session.withClip(role, clip).copyWith(clearAngle: true)
            : s.session.withClip(role, clip),
      ),
    );
  }

  void _dropClip(VideoRole role) => _putClip(role, null, clearAngle: true);

  void _replaceClip(VideoRole role, VideoClip clip) {
    _putClip(role, clip);
    _updateSlot(role, (s) => s.copyWith(clip: clip));
  }
}
