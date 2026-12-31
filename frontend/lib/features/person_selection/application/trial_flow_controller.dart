/// Where the user is in the trial, what was answered on the way, and what waits for him
/// (SPEC-003, ADR-033). Order: your video (person, contact), the reference video (person,
/// contact), measuring both, what needs the user, the result.
library;

import 'dart:async';

import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum TrialStep {
  person,
  contact,

  /// Measuring, what waits for the user, or the result.
  outcome,
}

/// The chosen person as he was on the frame he was chosen on.
class PersonStill {
  const PersonStill({
    required this.picture,
    required this.box,
    required this.aspectRatio,
  });

  final Widget picture;
  final FoundPerson box;

  /// Width over height of [picture].
  final double aspectRatio;
}

/// What the user answered about one video, beyond what the trial keeps.
class RoleAnswers {
  const RoleAnswers({this.person, this.still, this.contactAnswered = false});

  /// His first choice, as it was on the frame.
  final PersonAnchor? person;
  final PersonStill? still;

  /// He marked the contact, or said he can't tell.
  final bool contactAnswered;
}

class TrialFlowState {
  const TrialFlowState({
    this.step = TrialStep.person,
    this.role = VideoRole.personal,
    this.rechoosing = false,
    this.answers = const {},
    this.running = const {},
  });

  final TrialStep step;

  /// The video of [step], unless it is the outcome.
  final VideoRole role;

  /// The person of one video is chosen again, from the outcome and back to it.
  final bool rechoosing;
  final Map<VideoRole, RoleAnswers> answers;

  /// The videos of the run under way.
  final Set<VideoRole> running;

  RoleAnswers answersOf(VideoRole role) => answers[role] ?? const RoleAnswers();

  TrialFlowState copyWith({
    TrialStep? step,
    VideoRole? role,
    bool? rechoosing,
    Map<VideoRole, RoleAnswers>? answers,
    Set<VideoRole>? running,
  }) => TrialFlowState(
    step: step ?? this.step,
    role: role ?? this.role,
    rechoosing: rechoosing ?? this.rechoosing,
    answers: answers ?? this.answers,
    running: running ?? this.running,
  );
}

/// What the outcome step shows.
sealed class TrialOutcome {
  const TrialOutcome();
}

final class TrialMeasuring extends TrialOutcome {
  const TrialMeasuring();
}

/// Not measured to the end, and nothing is under way.
final class TrialStopped extends TrialOutcome {
  const TrialStopped();
}

final class TrialLost extends TrialOutcome {
  const TrialLost(this.role, this.at, this.reason, this.total);

  final VideoRole role;
  final Duration at;
  final LostReason reason;
  final Duration total;
}

final class TrialNobody extends TrialOutcome {
  const TrialNobody(this.role, this.at, this.measured, this.total);

  final VideoRole role;
  final Duration at;

  /// What an earlier choice measured of [total]; both null when nothing was.
  final Duration? measured;
  final Duration? total;
}

final class TrialUnreadable extends TrialOutcome {
  const TrialUnreadable(this.role, this.reason);

  final VideoRole role;
  final UnreadableReason reason;
}

final class TrialFinished extends TrialOutcome {
  const TrialFinished(this.result);

  final AnalysisTrialResult result;
}

/// One thing at a time: when both videos wait for the user, yours first.
TrialOutcome trialOutcomeOf(AnalysisTrialState trial) {
  if (trial.isRunning) return const TrialMeasuring();
  if (trial.stoppedInBackground) return const TrialStopped();
  for (final role in VideoRole.values) {
    final clip = trial.clip(role);
    switch ((clip?.phase, clip?.outcome)) {
      case (TrialPhase.done, _):
        continue;
      case (TrialPhase.lost, ClipLost(:final at, :final reason, :final kept)):
        return TrialLost(
          role,
          Duration(milliseconds: at.timeMs),
          reason,
          Duration(milliseconds: kept.sequence.durationMs),
        );
      case (TrialPhase.nobody, ClipNobody(:final at, :final kept)):
        final moment = Duration(milliseconds: at.timeMs);
        return TrialNobody(
          role,
          moment,
          kept == null ? null : moment,
          kept == null
              ? null
              : Duration(milliseconds: kept.sequence.durationMs),
        );
      case (TrialPhase.failed, ClipFailed(:final failure)):
        return TrialUnreadable(
          role,
          unreadableReasonFor(failure) ?? UnreadableReason.other,
        );
      default:
        return const TrialStopped();
    }
  }
  return TrialFinished(trial.result);
}

/// Where the reader of a video is to stand, and what is already answered there.
class ReaderSeed {
  const ReaderSeed({
    this.openAtMs,
    this.moveToMs,
    this.choice = const PersonChoice(),
    this.cantTell = false,
  });

  /// The frame a new reader starts on; null for the first one.
  final int? openAtMs;

  /// The frame an open reader goes to; null to stay where it is.
  final int? moveToMs;
  final PersonChoice choice;
  final bool cantTell;
}

/// Disposed when the video input and the trial are both left, and the trial with it.
final trialFlowProvider =
    NotifierProvider.autoDispose<TrialFlowController, TrialFlowState>(
      TrialFlowController.new,
    );

class TrialFlowController extends Notifier<TrialFlowState> {
  late AnalysisTrialController _trial;

  @override
  TrialFlowState build() {
    final trial = _trial = ref.read(analysisTrialProvider.notifier);
    // Later, because a provider may not change another while it is disposed.
    ref.onDispose(() => scheduleMicrotask(trial.clear));
    return const TrialFlowState();
  }

  AnalysisTrialState get _measured => ref.read(analysisTrialProvider);

  /// The consent is gone: the work stops, and the choices, stills, poses and results of both
  /// videos are forgotten.
  void forget() {
    _trial.clear();
    state = const TrialFlowState();
  }

  /// The two videos as the video input holds them now. The same two go on where they were;
  /// another file for one of them starts that one again.
  void takeClips(
    Map<VideoRole, (String, LocalMediaRef)> clips, {
    required DominantFoot? foot,
  }) {
    final answers = {...state.answers};
    VideoRole? changed;
    for (final role in VideoRole.values) {
      final (id, media) = clips[role]!;
      final old = _measured.clip(role);
      _trial.setClip(role, clipId: id, media: media);
      if (old?.clipId != id || old?.media.path != media.path) {
        answers.remove(role);
        changed ??= role;
      }
    }
    _trial.setDominantFoot(foot);
    if (changed != null) {
      state = TrialFlowState(role: changed, answers: answers);
    } else if (state.step == TrialStep.outcome) {
      // Another foot puts a result out of date. A video that could not be read waits for him.
      _run([
        for (final role in VideoRole.values)
          if (_measured.clip(role)!.phase != TrialPhase.failed) role,
      ]);
    }
  }

  void confirmPerson(
    PersonAnchor anchor, {
    required Widget picture,
    required double aspectRatio,
  }) {
    if (state.step != TrialStep.person) return;
    final role = state.role;
    final clip = _measured.clip(role)!;
    final old = state.answersOf(role);
    final waits =
        clip.phase == TrialPhase.lost || clip.phase == TrialPhase.nobody;
    final box = anchor.box;
    final choice = PointChoice(
      anchor.moment.timeMs,
      x: (box.left + box.right) / 2,
      y: (box.top + box.bottom) / 2,
    );
    final shown = BoxChoice(
      choice.timeMs,
      left: box.left,
      top: box.top,
      right: box.right,
      bottom: box.bottom,
    );
    var first = old.person;
    if (state.rechoosing && waits) {
      // Another choice from that moment on; what came before stays.
      if (first == null || choice.timeMs <= first.moment.timeMs) first = anchor;
      _trial.choose(role, choice, shown: shown);
    } else if (clip.choices.isEmpty ||
        first?.moment != anchor.moment ||
        first?.box != anchor.box) {
      first = anchor;
      _trial.choose(role, choice, shown: shown, replaceAll: true);
    }
    final answers = {
      ...state.answers,
      role: RoleAnswers(
        person: first,
        still: PersonStill(
          picture: picture,
          box: box,
          aspectRatio: aspectRatio,
        ),
        contactAnswered: old.contactAnswered,
      ),
    };
    if (state.rechoosing) {
      state = state.copyWith(
        step: TrialStep.outcome,
        rechoosing: false,
        answers: answers,
      );
      _run([role]);
    } else {
      state = state.copyWith(step: TrialStep.contact, answers: answers);
    }
  }

  /// The contact of the video on screen; null when the user can't tell.
  void confirmContact(int? ptsMs) {
    if (state.step != TrialStep.contact) return;
    final role = state.role;
    _trial.setContactMoment(role, ptsMs);
    final old = state.answersOf(role);
    final answers = {
      ...state.answers,
      role: RoleAnswers(
        person: old.person,
        still: old.still,
        contactAnswered: true,
      ),
    };
    for (final next in VideoRole.values) {
      if (answers[next]?.contactAnswered ?? false) continue;
      state = state.copyWith(
        step: TrialStep.person,
        role: next,
        answers: answers,
      );
      return;
    }
    state = state.copyWith(step: TrialStep.outcome, answers: answers);
    _run(VideoRole.values);
  }

  /// One step back. False from the first step: the trial is to be left.
  bool back() {
    if (state.rechoosing) {
      state = state.copyWith(step: TrialStep.outcome, rechoosing: false);
      return true;
    }
    switch (state.step) {
      case TrialStep.person:
        if (state.role == VideoRole.personal) return false;
        state = state.copyWith(
          step: TrialStep.contact,
          role: VideoRole.personal,
        );
      case TrialStep.contact:
        state = state.copyWith(step: TrialStep.person);
      case TrialStep.outcome:
        cancel();
    }
    return true;
  }

  /// Stops the measuring and returns to the choices, which are kept.
  void cancel() {
    _trial.cancel();
    state = state.copyWith(step: TrialStep.contact, role: VideoRole.reference);
  }

  void measureAgain() => _run(VideoRole.values);

  void retry(VideoRole role) => _run([role]);

  void useMeasured(VideoRole role) {
    state = state.copyWith(running: {role});
    unawaited(_trial.keepMeasuredPart(role));
  }

  void chooseAgain(VideoRole role) => state = state.copyWith(
    step: TrialStep.person,
    role: role,
    rechoosing: true,
  );

  /// Measures those of [roles] that have a choice, no result and nothing to ask the user.
  void _run(List<VideoRole> roles) {
    final needing = [
      for (final role in roles)
        if (_measured.clip(role) case final clip?
            when clip.choices.isNotEmpty &&
                clip.measurement == null &&
                clip.phase != TrialPhase.lost &&
                clip.phase != TrialPhase.nobody)
          role,
    ];
    if (needing.isEmpty) return;
    state = state.copyWith(running: needing.toSet());
    unawaited(
      needing.length == 1
          ? _trial.measureClip(needing.single)
          : _trial.measure(),
    );
  }

  /// The video whose frames the screen shows, or null when it shows none.
  VideoRole? get readerRole => switch (state.step) {
    TrialStep.person || TrialStep.contact => state.role,
    TrialStep.outcome => switch (trialOutcomeOf(_measured)) {
      TrialLost(:final role) => role,
      _ => null,
    },
  };

  ReaderSeed get readerSeed {
    final answers = state.answersOf(state.role);
    final person = answers.person;
    final clip = _measured.clip(state.role);
    switch (state.step) {
      case TrialStep.outcome:
        final outcome = trialOutcomeOf(_measured);
        final at = outcome is TrialLost ? outcome.at.inMilliseconds : null;
        return ReaderSeed(openAtMs: at, moveToMs: at);
      case TrialStep.person:
        final waitsAt = switch ((clip?.phase, clip?.outcome)) {
          (TrialPhase.lost, ClipLost(:final at)) => at.timeMs,
          (TrialPhase.nobody, ClipNobody(:final at)) => at.timeMs,
          _ => null,
        };
        final at = waitsAt ?? person?.moment.timeMs;
        return ReaderSeed(
          openAtMs: at,
          moveToMs: at,
          choice: PersonChoice(anchor: waitsAt == null ? person : null),
        );
      case TrialStep.contact:
        final marked = clip?.contactPtsMs;
        return ReaderSeed(
          openAtMs: marked ?? person?.moment.timeMs,
          moveToMs: marked,
          choice: PersonChoice(anchor: person),
          cantTell: answers.contactAnswered && marked == null,
        );
    }
  }
}
