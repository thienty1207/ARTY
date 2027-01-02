/// Measures the two clips of the trial, one after the other.
library;

import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/reliability.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/application/clip_measurer.dart';
import 'package:arty/features/person_selection/application/pose_trial_providers.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

final analysisTrialProvider =
    NotifierProvider<AnalysisTrialController, AnalysisTrialState>(
      AnalysisTrialController.new,
    );

/// How often the screen learns how far the measuring is. Drawing it for every frame made the
/// measuring a fifth longer on the emulator, which draws with the same processor.
const _tellEvery = Duration(milliseconds: 250);

class AnalysisTrialController extends Notifier<AnalysisTrialState> {
  ClipMeasurer? _measurer;

  /// The run under way. A cancel or a new run makes the answers of the old one stale.
  Object? _run;

  /// The clip whose work is under way, and what stops that work.
  VideoRole? _busy;
  void Function()? _stop;

  @override
  AnalysisTrialState build() {
    _measurer = ref.watch(clipMeasurerProvider);
    if (_measurer != null) {
      final lifecycle = AppLifecycleListener(
        onHide: () => _halt(inBackground: true),
      );
      ref.onDispose(lifecycle.dispose);
    }
    ref.onDispose(() {
      _run = null;
      _busy = null;
      _stop?.call();
    });
    return const AnalysisTrialState();
  }

  /// Gives the clip of [role]; another clip than before starts afresh. The other role keeps
  /// its choices and result.
  void setClip(
    VideoRole role, {
    required String clipId,
    required LocalMediaRef media,
  }) {
    final old = state.clip(role);
    if (old?.clipId == clipId && old?.media.path == media.path) return;
    _drop(role);
    state = state.withClip(role, TrialClip(clipId: clipId, media: media));
  }

  void removeClip(VideoRole role) {
    _drop(role);
    state = state.withClip(role, null);
  }

  /// Follow [choice] from its moment on. Choices of that moment and later are replaced, or with
  /// [replaceAll] every choice. [shown] is the person as the app showed him then.
  void choose(
    VideoRole role,
    SubjectChoice choice, {
    BoxChoice? shown,
    bool replaceAll = false,
  }) {
    final clip = state.clip(role);
    if (clip == null) return;
    _drop(role);
    state = state.withClip(
      role,
      TrialClip(
        clipId: clip.clipId,
        media: clip.media,
        contactPtsMs: clip.contactPtsMs,
        choices: List.unmodifiable([
          for (final c in clip.choices)
            if (!replaceAll && c.timeMs < choice.timeMs) c,
          choice,
        ]),
        shown: List.unmodifiable([
          for (final box in clip.shown)
            if (!replaceAll && box.timeMs < choice.timeMs) box,
          ?shown,
        ]),
      ),
    );
  }

  /// The moment of ball contact as the user marked it, or null.
  void setContactMoment(VideoRole role, int? ptsMs) {
    final clip = state.clip(role);
    if (clip == null || clip.contactPtsMs == ptsMs) return;
    _outdate(role, contactPtsMs: ptsMs);
  }

  void setDominantFoot(DominantFoot? foot) {
    final side = switch (foot) {
      DominantFoot.left => Side.left,
      DominantFoot.right => Side.right,
      null => null,
    };
    if (state.dominantFoot == side) return;
    state = state.withDominantFoot(side);
    final clip = state.personal;
    if (clip != null) {
      _outdate(VideoRole.personal, contactPtsMs: clip.contactPtsMs);
    }
  }

  /// Measures every clip that has a choice and no result, one after the other. A clip that
  /// waits for the user (lost, nobody there) is left as it is.
  Future<void> measure() => _start(VideoRole.values);

  /// Measures the clip of [role] alone, if it has a choice and no result.
  Future<void> measureClip(VideoRole role) => _start([role]);

  /// Stops the work and forgets both clips: the user has left.
  void clear() {
    if (!ref.mounted) return;
    _run = null;
    _busy = null;
    _stop?.call();
    state = const AnalysisTrialState();
  }

  /// Measures the clip up to where the person was lost.
  Future<void> keepMeasuredPart(VideoRole role) async {
    final clip = state.clip(role);
    if (state.isRunning || clip == null || _keptOf(clip.outcome) == null) {
      return;
    }
    _update(role, keepsPart: true);
    await _start([role]);
  }

  void cancel() => _halt(inBackground: false);

  Future<void> _start(List<VideoRole> roles) async {
    final measurer = _measurer;
    if (measurer == null || state.isRunning) return;
    final run = _run = Object();
    state = state.withRun(isRunning: true);
    for (final role in roles) {
      if (run != _run) return;
      try {
        await _measureClip(measurer, role, run);
      } catch (_) {
        // Whatever broke, the clip must not stay busy and the other one is still measured.
        if (_isCurrent(run, role)) _fail(role, 'unknown');
      }
    }
    if (run != _run) return;
    _run = null;
    state = state.withRun(isRunning: false);
  }

  bool _isCurrent(Object run, VideoRole role) => run == _run && _busy == role;

  /// The answer of work that [stop] ends. Work that is done is let go: it holds the poses.
  Future<T> _until<T>(Future<T> answer, {required void Function() stop}) async {
    _stop = stop;
    try {
      return await answer;
    } finally {
      if (identical(_stop, stop)) _stop = null;
    }
  }

  Future<void> _measureClip(
    ClipMeasurer measurer,
    VideoRole role,
    Object run,
  ) async {
    final clip = state.clip(role);
    if (clip == null || clip.choices.isEmpty || clip.measurement != null) {
      return;
    }
    _busy = role;
    var outcome = clip.outcome;
    if (outcome == null || outcome is ClipFailed || outcome is ClipCancelled) {
      _update(role, phase: TrialPhase.measuring, clearFollowing: true);
      if (!_isCurrent(run, role)) return;
      final sinceTold = Stopwatch();
      final job = measurer.measure(
        MeasureRequest(
          path: clip.media.path,
          clipId: clip.clipId,
          role: role,
          choices: clip.choices,
          shown: clip.shown,
        ),
        onProgress: (done, total) {
          if (!_isCurrent(run, role)) return;
          // Each change draws the measuring screen, which takes time from the measuring itself.
          final wait = sinceTold.isRunning && sinceTold.elapsed < _tellEvery;
          if (wait && done < total) return;
          sinceTold
            ..reset()
            ..start();
          _update(role, progress: (done, total));
        },
      );
      outcome = await _until(job.outcome, stop: job.cancel);
      if (!_isCurrent(run, role)) return;
      _update(role, outcome: outcome);
    }
    final keepsPart = state.clip(role)!.keepsPart;
    final followed = outcome is ClipComplete
        ? outcome.followed
        : (keepsPart ? _keptOf(outcome) : null);
    if (followed != null) {
      await _analyse(role, run, followed, isPartial: outcome is! ClipComplete);
    } else {
      _update(
        role,
        phase: switch (outcome) {
          ClipLost() => TrialPhase.lost,
          ClipNobody() => TrialPhase.nobody,
          ClipCancelled() => TrialPhase.cancelled,
          _ => TrialPhase.failed,
        },
      );
    }
  }

  Future<void> _analyse(
    VideoRole role,
    Object run,
    FollowedClip followed, {
    required bool isPartial,
  }) async {
    _update(role, phase: TrialPhase.analysing);
    if (!_isCurrent(run, role)) return;
    final contact = state.clip(role)!.contactPtsMs;
    final foot = role == VideoRole.personal ? state.dominantFoot : null;
    final job = await ref.read(motionAnalyserProvider)([
      ClipRequest(followed.sequence, dominantFoot: foot, contactPtsMs: contact),
    ]);
    if (!_isCurrent(run, role)) return job.cancel();
    try {
      final [motion] = await _until(job.result, stop: job.cancel);
      if (!_isCurrent(run, role)) return;
      _update(
        role,
        phase: TrialPhase.done,
        measurement: ClipMeasurement(
          role: role,
          sequence: followed.sequence,
          motion: motion,
          selection: followed.selection,
          contactPtsMs: contact,
          dominantFoot: foot,
          isPartial: isPartial,
          reliabilityRules: reliabilityRulesVersion,
        ),
      );
    } on MotionCancelled {
      return;
    } on MotionInputException catch (error) {
      if (!_isCurrent(run, role)) return;
      _fail(role, error.code);
    }
  }

  void _fail(VideoRole role, String code) => _update(
    role,
    phase: TrialPhase.failed,
    outcome: ClipFailed(ClipReadFailure(code)),
  );

  void _halt({required bool inBackground}) {
    if (!state.isRunning) return;
    final role = _busy;
    _run = null;
    _busy = null;
    _stop?.call();
    if (role != null) {
      final phase = state.clip(role)?.phase;
      if (phase == TrialPhase.measuring || phase == TrialPhase.analysing) {
        _update(role, phase: TrialPhase.cancelled);
      }
    }
    state = state.withRun(isRunning: false, stoppedInBackground: inBackground);
  }

  /// Stops the work on [role], so that its late answer changes nothing. A run goes on with
  /// the next clip.
  void _drop(VideoRole role) {
    if (_busy != role) return;
    _busy = null;
    _stop?.call();
  }

  /// The contact or foot changed: the followed frames stay, the result does not.
  void _outdate(VideoRole role, {required int? contactPtsMs}) {
    final clip = state.clip(role)!;
    if (clip.phase == TrialPhase.analysing) _drop(role);
    final outdated =
        clip.phase == TrialPhase.done || clip.phase == TrialPhase.analysing;
    state = state.withClip(
      role,
      TrialClip(
        clipId: clip.clipId,
        media: clip.media,
        choices: clip.choices,
        shown: clip.shown,
        contactPtsMs: contactPtsMs,
        phase: outdated ? TrialPhase.ready : clip.phase,
        progress: clip.progress,
        outcome: clip.outcome,
        keepsPart: clip.keepsPart,
      ),
    );
  }

  void _update(
    VideoRole role, {
    TrialPhase? phase,
    (int, int)? progress,
    ClipOutcome? outcome,
    bool? keepsPart,
    ClipMeasurement? measurement,
    bool clearFollowing = false,
  }) {
    final clip = state.clip(role)!;
    state = state.withClip(
      role,
      TrialClip(
        clipId: clip.clipId,
        media: clip.media,
        choices: clip.choices,
        shown: clip.shown,
        contactPtsMs: clip.contactPtsMs,
        phase: phase ?? clip.phase,
        progress: clearFollowing ? null : progress ?? clip.progress,
        outcome: clearFollowing ? null : outcome ?? clip.outcome,
        keepsPart: keepsPart ?? clip.keepsPart,
        measurement: measurement ?? clip.measurement,
      ),
    );
  }
}

FollowedClip? _keptOf(ClipOutcome? outcome) => switch (outcome) {
  ClipLost(:final kept) => kept,
  ClipNobody(:final kept) => kept,
  _ => null,
};
