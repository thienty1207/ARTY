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

/// S002 session owner. Everything that can change a clip goes through here, so there is one
/// place that orders asynchronous results.
///
/// Rules this class keeps:
///  * Each slot has a generation. A result that comes back for an older generation (the clip was
///    replaced or removed while it was being read) is thrown away and its files are released.
///  * A slot with a picker open or a file being read ignores further picks (double tap).
///  * Every task that reaches the platform (reading a file, measuring brightness) carries its own
///    [CancelToken]. Removing or replacing a clip, withdrawing consent, a timeout and leaving the
///    screen cancel the token, and the adapter forwards that to the native worker, which stops
///    before it reads another frame. A result for a cancelled task is never used.
///  * Processing consent belongs to the pair of clips on screen. Adding, removing or replacing a
///    clip withdraws it. Brightness is measured only with that consent and the rights
///    acknowledgement; withdrawing consent cancels running measurements and discards finished
///    ones.
///  * A new video that cannot be read never removes the usable clip already in the slot. The
///    slot keeps the reason until the user tries again or keeps the old clip, and nothing is
///    prepared in between.
///  * Only files inside ARTY's temporary directory are ever deleted (see [ClipFiles]), and a file
///    that another held clip still points at is not deleted.
///  * Copies that an earlier run left are swept once the picker has said what it kept for this
///    one ([recoverLostPick]); a file this session was handed is never one of them.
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
  late final Duration _backstop;

  final Map<VideoRole, int> _generation = {
    VideoRole.personal: 0,
    VideoRole.reference: 0,
  };
  bool _alive = true;

  /// The task running for each slot, so that it can be cancelled by whoever replaces its reason
  /// to exist. At most one of each kind per slot.
  final Map<VideoRole, CancelToken> _probeTokens = {};
  final Map<VideoRole, CancelToken> _lumaTokens = {};
  final Map<VideoRole, String> _lumaClipIds = {};

  /// Clips currently held, so that the session can clean up after the notifier is gone.
  final Map<VideoRole, VideoClip> _held = {};

  /// Every file the picker has handed to this session.
  final Set<String> _handed = {};

  @override
  VideoInputState build() {
    _picker = ref.read(videoPickerProvider);
    _probe = ref.read(mediaProbeProvider);
    _files = ref.read(clipFilesProvider);
    _limits = ref.read(videoInputLimitsProvider);
    _newId = ref.read(idGeneratorProvider);
    _now = ref.read(clockProvider);
    _backstop = ref.read(probeBackstopProvider);
    _alive = true;
    ref.onDispose(() {
      _alive = false;
      for (final token in [..._probeTokens.values, ..._lumaTokens.values]) {
        token.cancel();
      }
      _probeTokens.clear();
      _lumaTokens.clear();
      final clips = List.of(_held.values);
      _held.clear();
      final deleted = <String>{};
      for (final clip in clips) {
        final media = clip.media;
        unawaited(_files.release(clip.copyWith(clearMedia: true)));
        if (media != null && deleted.add(media.path)) {
          unawaited(_files.releaseMedia(media));
        }
      }
    });
    // Leftovers of an earlier run (a crash or a kill between the probe and the cleanup).
    unawaited(_files.sweepStale());
    return _derive(
      VideoInputState(session: VideoInputSession(sessionId: _newId())),
    );
  }

  int _bump(VideoRole role) => _generation[role] = _generation[role]! + 1;

  // ---- reading ----

  /// The limits this session judges by, fixed when it started.
  VideoInputLimits get limits => _limits;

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
    final earlierFailure = state.slot(role).failure;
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
    if (outcome is Picked) _handed.add(outcome.media.path);
    if (!_alive || _generation[role] != generation) {
      if (outcome is Picked) await _releaseMedia(outcome.media);
      return;
    }
    switch (outcome) {
      case PickCancelled():
        // Cancelling changes nothing, including an earlier failure the user has not answered.
        _updateSlot(
          role,
          (s) =>
              s.copyWith(activity: SlotActivity.idle, failure: earlierFailure),
        );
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
  /// any more, so the file waits in the first empty slot, marked as unconfirmed, until the user
  /// says which video it is and confirms the rights ([confirmRecovered]).
  Future<void> recoverLostPick() async {
    if (!_alive) return;
    Picked? picked;
    try {
      picked = await _picker.recoverLostPick();
    } on Object {
      picked = null; // the file is gone: not an error for the user
    }
    if (picked != null) _handed.add(picked.media.path);
    // Only now: until the picker has answered, a copy of an earlier run may be the lost pick.
    unawaited(_sweepCopies());
    if (picked == null) return;
    VideoRole? target;
    if (_alive) {
      for (final role in VideoRole.values) {
        final slot = state.slot(role);
        if (slot.clip == null && slot.activity == SlotActivity.idle) {
          target = role;
          break;
        }
      }
    }
    if (!_alive || target == null) {
      await _releaseMedia(picked.media);
      return;
    }
    final generation = _bump(target);
    _updateSlot(
      target,
      (s) => s.copyWith(activity: SlotActivity.probing, clearFailure: true),
    );
    await _admit(target, generation, picked.media, null);
  }

  Future<void> _sweepCopies() => _files.sweepStaleCopies(
    held: () => _handed,
    // A session that has ended knows nothing about the files of the one after it.
    pickerBusy: () =>
        !_alive ||
        VideoRole.values.any(
          (role) => state.slot(role).activity == SlotActivity.picking,
        ),
  );

  /// The user said which video a recovered pick is, and confirmed the rights for it. It moves
  /// to that slot when that slot is free.
  Future<void> confirmRecovered(VideoRole from, VideoRole to) async {
    if (!_alive) return;
    final clip = _held[from];
    if (clip == null || !clip.roleUnconfirmed) return;
    if (to != from) {
      final target = state.slot(to);
      if (target.clip != null || target.changing) return;
      _bump(from);
      _bump(to);
      _dropClip(from);
      _setSlot(from, const SlotState());
      // The message of an earlier attempt on the empty target is not about this video; left in
      // place it would look like a failed replacement of it.
      _setSlot(to, const SlotState());
    }
    final confirmed = clip.copyWith(
      role: to,
      roleUnconfirmed: false,
      rightsAcknowledgedAt: _now(),
    );
    _replaceClip(to, confirmed);
    unawaited(_measureBrightness(to, confirmed));
  }

  Future<void> _admit(
    VideoRole role,
    int generation,
    LocalMediaRef media,
    DateTime? rightsAt,
  ) async {
    // The picker already knows the size: a file that is empty or over the limit is refused here,
    // before anything is opened, decoded or thumbnailed.
    final early = rejectBySizeBeforeProbe(media.sizeBytes, _limits);
    if (early != null) {
      await _failSlot(role, generation, media, early);
      return;
    }

    final clipId = _newId();
    final token = CancelToken();
    _probeTokens[role]?.cancel();
    _probeTokens[role] = token;
    final outcome = await _probeSafely(media, clipId, token);
    if (identical(_probeTokens[role], token)) _probeTokens.remove(role);
    final stale = !_alive || _generation[role] != generation;
    switch (outcome) {
      case ProbeCancelled():
        // Cancelled but still current means the controller gave up on this file.
        if (!stale && _held[role] != null) {
          await _failSlot(role, generation, media, RejectionReason.unreadable);
          break;
        }
        await _releaseMedia(media);
        if (!stale) {
          // Show the slot as free again rather than leave it "reading" forever.
          _updateSlot(role, (s) => s.copyWith(activity: SlotActivity.idle));
        }
      case ProbeFailed(:final reason):
        await _failSlot(role, generation, media, reason);
      case ProbeSucceeded(:final metadata, :final thumbnail):
        final validation = validateVideo(metadata, _limits);
        final clip = VideoClip(
          id: clipId,
          role: role,
          metadata: metadata,
          validation: validation,
          thumbnail: thumbnail,
          // A clip that failed validation cannot go any further, so its copy of the video is not
          // kept: only what the screen needs to explain the result.
          media: validation.accepted ? media : null,
          rightsAcknowledgedAt: rightsAt,
          roleUnconfirmed: rightsAt == null,
        );
        if (stale) {
          // Once each: a usable clip holds its copy of the video, so releasing the clip releases
          // it; a refused one never held it.
          await _releaseClip(clip);
          if (clip.media == null) await _releaseMedia(media);
          return;
        }
        final previous = _held[role];
        _lumaTokens.remove(role)?.cancel();
        _putClip(role, clip, clearAngle: true);
        _setSlot(role, SlotState(clip: clip));
        if (!validation.accepted) await _releaseMedia(media);
        if (previous != null) await _releaseClip(previous);
    }
  }

  /// The chosen file cannot be used and no clip results from it. A clip already in the slot
  /// stays, with its answers and files; only the reason is added.
  Future<void> _failSlot(
    VideoRole role,
    int generation,
    LocalMediaRef media,
    RejectionReason reason,
  ) async {
    await _releaseMedia(media);
    if (!_alive || _generation[role] != generation) return;
    _updateSlot(
      role,
      (s) => s.copyWith(activity: SlotActivity.idle, failure: reason),
    );
  }

  Future<ProbeOutcome> _probeSafely(
    LocalMediaRef media,
    String clipId,
    CancelToken token,
  ) async {
    try {
      final probing = _probe
          .probe(
            media,
            clipId: clipId,
            maxSizeBytes: _limits.maxSizeBytes,
            cancel: token,
          )
          .timeout(_backstop);
      final cancelled = token.whenCancelled.then<ProbeOutcome>(
        (_) => const ProbeCancelled(),
      );
      return await Future.any<ProbeOutcome>([probing, cancelled]);
    } on TimeoutException {
      token.cancel(); // the native worker must not keep reading a file we gave up on
      return const ProbeFailed(RejectionReason.timedOut);
    } on Object {
      token.cancel();
      return const ProbeFailed(RejectionReason.unreadable);
    }
  }

  /// Removes a clip, cancels what is running for it and releases its files.
  Future<void> remove(VideoRole role) async {
    if (!_alive) return;
    _bump(role);
    _probeTokens.remove(role)?.cancel();
    _lumaTokens.remove(role)?.cancel();
    final old = _held[role];
    _dropClip(role);
    _setSlot(role, const SlotState());
    if (old != null) await _releaseClip(old);
  }

  // ---- decisions ----

  void acknowledgeRights(VideoRole role) {
    if (!_alive) return;
    final clip = state.session.clipFor(role);
    // A recovered pick needs its role first ([confirmRecovered]).
    if (clip == null || clip.roleUnconfirmed) return;
    final confirmed = clip.copyWith(rightsAcknowledgedAt: _now());
    _replaceClip(role, confirmed);
    unawaited(_measureBrightness(role, confirmed));
  }

  void setAnswer(VideoRole role, Question question, Answer answer) {
    if (!_alive) return;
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
    if (!_alive) return;
    if (granted) {
      if (state.session.processingConsentAt != null) return; // already given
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
    _withdrawConsent();
  }

  /// Running work is cancelled at the platform, what it produced is erased, and consent and the
  /// manifest go.
  void _withdrawConsent() {
    for (final token in _lumaTokens.values) {
      token.cancel();
    }
    _lumaTokens.clear();
    _lumaClipIds.clear();
    for (final entry in _held.entries.toList()) {
      if (entry.value.measuredMeanLuma != null) {
        _held[entry.key] = entry.value.copyWith(clearMeasuredMeanLuma: true);
      }
    }
    _update((s) {
      var session = s.session.copyWith(clearProcessingConsent: true);
      for (final entry in _held.entries) {
        session = session.withClip(entry.key, entry.value);
      }
      return s.copyWith(
        session: session,
        personal: s.personal.copyWith(
          clip: _held[VideoRole.personal],
          analyzing: false,
        ),
        reference: s.reference.copyWith(
          clip: _held[VideoRole.reference],
          analyzing: false,
        ),
      );
    });
  }

  void dismissFailure(VideoRole role) =>
      _updateSlot(role, (s) => s.copyWith(clearFailure: true));

  /// The main action. Says which of three things the session amounts to:
  ///  * [SessionReady]: the manifest is ready for the next step;
  ///  * [SessionRejected]: both clips are known and one failed validation; the manifest carries
  ///    the reasons and nothing may be started from it;
  ///  * [SessionIncomplete]: something is missing; the state lists what.
  /// Nothing leaves the device in any case.
  SessionAssessment prepare() {
    // After the screen is gone there is nothing to prepare, and no state may be written.
    if (!_alive) return const SessionIncomplete([]);
    final assessment = assessSession(
      state.session,
      _limits,
      now: _now(),
      checksRunning: state.checksRunning,
      clipsChanging: state.clipsChanging,
      unresolvedReplacements: state.unresolvedReplacements,
    );
    switch (assessment) {
      case SessionIncomplete():
        state = state.copyWith(showBlockers: true);
      case SessionReady(:final manifest):
        state = state.copyWith(manifest: manifest, showBlockers: false);
      case SessionRejected(:final manifest):
        // A result, not a way forward: keep the list of what is wrong on screen.
        state = state.copyWith(manifest: manifest, showBlockers: true);
    }
    return assessment;
  }

  // ---- brightness ----

  Future<void> _measureBrightness(VideoRole role, VideoClip clip) async {
    final media = clip.media;
    if (!_alive ||
        state.session.processingConsentAt == null ||
        clip.rightsAcknowledgedAt == null ||
        clip.rejected ||
        media == null ||
        clip.measuredMeanLuma != null) {
      return;
    }
    final running = _lumaTokens[role];
    if (running != null &&
        !running.isCancelled &&
        _lumaClipIds[role] == clip.id) {
      return; // this clip is already being measured
    }
    running?.cancel();
    final token = CancelToken();
    _lumaTokens[role] = token;
    _lumaClipIds[role] = clip.id;
    _updateSlot(role, (s) => s.copyWith(analyzing: true), keepManifest: true);

    double? luma;
    // True when OUR backstop, not consent withdrawal or a replaced clip, cancelled the task: the
    // clip is still current, so its "measuring" state must be cleared and the clip stays usable
    // without a brightness (unknown, never 0).
    var timedOut = false;
    try {
      luma = await Future.any<double?>([
        _probe.measureBrightness(media, cancel: token).timeout(_backstop),
        token.whenCancelled.then<double?>((_) => null),
      ]);
    } on TimeoutException {
      timedOut = true;
      token.cancel();
      luma = null;
    } on Object {
      luma = null;
    }
    // Only a real share of full scale is a measurement; anything else stays unknown.
    if (luma != null && !(luma >= 0 && luma <= 1)) luma = null;
    if (identical(_lumaTokens[role], token)) {
      _lumaTokens.remove(role);
      _lumaClipIds.remove(role);
    }
    final current = _alive ? state.session.clipFor(role) : null;
    if ((token.isCancelled && !timedOut) ||
        current == null ||
        current.id != clip.id) {
      return; // consent withdrawn, clip replaced or removed, or the screen is gone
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

  // ---- files ----

  /// Does a clip we still hold point at the file at [path]?
  bool _stillHeld(String path) =>
      _held.values.any((clip) => clip.media?.path == path);

  /// Deletes the copy ARTY made, unless another held clip still points at it.
  Future<void> _releaseMedia(LocalMediaRef media) async {
    if (_stillHeld(media.path)) return;
    await _files.releaseMedia(media);
  }

  /// Releases a clip's thumbnail and, unless something else still uses it, its video copy.
  Future<void> _releaseClip(VideoClip clip) async {
    await _files.release(clip.copyWith(clearMedia: true));
    final media = clip.media;
    if (media != null) await _releaseMedia(media);
  }

  // ---- state plumbing: where `state` is written (and [prepare], which only sets the manifest) ----

  VideoInputState _derive(VideoInputState s) => _withRejection(
    s.copyWith(
      blockers: s.session.readiness(
        _limits,
        checksRunning: s.checksRunning,
        unresolvedReplacements: s.unresolvedReplacements,
      ),
    ),
  );

  /// The one place that decides whether the session holds a pair-level `rejected` manifest.
  ///
  /// A pair is refused as soon as both clips are known and one failed validation, nothing is
  /// still being picked or read and no failed replacement waits for a decision (the same
  /// [assessSession] rules as [prepare]). That does not depend on the user reaching Confirm (a
  /// refused clip makes Confirm unreachable), so the result is derived from the facts here, in
  /// the one place every change passes through, and never from `build()` of a widget.
  ///
  ///  * It is only ever `rejected`. `ready` stays the result of the user's final action
  ///    ([prepare]); this never produces one.
  ///  * One clip, a file that could not be read (no clip exists) or two accepted clips give no
  ///    manifest.
  ///  * An existing rejected manifest is kept while the facts hold and only a slot's activity
  ///    flag changed (such a change goes through [_update] with `keepManifest`). Any change to a
  ///    clip or to the session withdraws it first and it is built again from the new facts, so it
  ///    never describes something that is no longer true (a later brightness result, for example,
  ///    gives a new manifest that carries it).
  VideoInputState _withRejection(VideoInputState s) {
    final current = s.manifest;
    final assessment = assessSession(
      s.session,
      _limits,
      now: _now(),
      clipsChanging: s.clipsChanging,
      unresolvedReplacements: s.unresolvedReplacements,
    );
    if (assessment is! SessionRejected) {
      return current?.status == ManifestStatus.rejected
          ? s.copyWith(clearManifest: true)
          : s;
    }
    if (current?.status == ManifestStatus.rejected) return s;
    return s.copyWith(manifest: assessment.manifest);
  }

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
  /// This is the one place a clip's identity changes, so it is where consent for the earlier
  /// pair ends.
  void _putClip(VideoRole role, VideoClip? clip, {bool clearAngle = false}) {
    if (_held[role]?.id != clip?.id) _withdrawConsent();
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
