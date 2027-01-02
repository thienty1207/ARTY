// The two clips of one analysis in the trial: measured one after the other, each with its own
// choices and result, and nothing that was cancelled or replaced comes back.
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/application/clip_measurer.dart';
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/reliability.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/application/pose_trial_providers.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../motion/motion_cases.dart';
import '../motion/subject_cases.dart';
import 'person_harness.dart';
import 'pose_api_fake.dart';

const _personal = VideoRole.personal;
const _reference = VideoRole.reference;

LocalMediaRef _media(String path) =>
    LocalMediaRef(path: path, ownedByArty: false);

final _anyone = PointChoice(0, x: 0.5, y: 0.45);

/// The engine's isolate, ended by an error instead of a result.
class _FailedAnalysis implements MotionJob {
  @override
  Future<List<ClipMotion>> get result =>
      Future.error(StateError('motion analysis failed'));

  @override
  Future<void> get exited => Future.value();

  @override
  void cancel() {}
}

/// Work that is counted when it is stopped, done or not.
class _CountedJob extends MeasuringJob {
  _CountedJob(this.stopped);

  final void Function() stopped;

  @override
  void cancel() {
    stopped();
    super.cancel();
  }
}

class _CountedAnalysis implements MotionJob {
  _CountedAnalysis(this._inner, this.stopped);

  final MotionJob _inner;
  final void Function() stopped;

  @override
  Future<List<ClipMotion>> get result => _inner.result;

  @override
  Future<void> get exited => _inner.exited;

  @override
  void cancel() {
    stopped();
    _inner.cancel();
  }
}

class _CountedMeasurer implements ClipMeasurer {
  _CountedMeasurer(this._inner, this.stopped);

  final ClipMeasurer _inner;
  final void Function() stopped;

  @override
  MeasuringJob measure(
    MeasureRequest request, {
    void Function(int done, int total)? onProgress,
  }) {
    final job = _CountedJob(stopped);
    _inner.measure(request, onProgress: onProgress).outcome.then(job.finish);
    return job;
  }
}

/// Says that it followed one frame of [frames] every [every], and is then cancelled.
class _TellingMeasurer implements ClipMeasurer {
  const _TellingMeasurer(this.frames, this.every);

  final int frames;
  final Duration every;

  @override
  MeasuringJob measure(
    MeasureRequest request, {
    void Function(int done, int total)? onProgress,
  }) {
    final job = MeasuringJob();
    unawaited(() async {
      for (var done = 1; done <= frames; done++) {
        onProgress!(done, frames);
        await Future<void>.delayed(every);
      }
      job.finish(const ClipCancelled());
    }());
    return job;
  }
}

(ProviderContainer, AnalysisTrialController) _trial(
  FakePoseApi api, {
  MotionAnalyser? analyser,
}) {
  final container = ProviderContainer(
    overrides: [
      if (analyser != null) motionAnalyserProvider.overrideWithValue(analyser),
      clipMeasurerProvider.overrideWithValue(
        SessionClipMeasurer(PoseSessions(api), FollowingHere(api)),
      ),
    ],
  );
  addTearDown(container.dispose);
  return (container, container.read(analysisTrialProvider.notifier));
}

AnalysisTrialState _state(ProviderContainer container) =>
    container.read(analysisTrialProvider);

void _setBoth(AnalysisTrialController trial, [SubjectChoice? choice]) {
  for (final role in VideoRole.values) {
    trial.setClip(role, clipId: role.name, media: _media('${role.name}.mp4'));
    trial.choose(role, choice ?? _anyone);
  }
}

List<String> _sessionCalls(FakePoseApi api) => [
  for (final line in api.log)
    if (line.startsWith('open ') || line.startsWith('close '))
      line.split(' ').first,
];

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();

  test(
    'the screen hears of the first frame, of the last, and seldom between',
    () async {
      final container = ProviderContainer(
        overrides: [
          clipMeasurerProvider.overrideWithValue(
            const _TellingMeasurer(60, Duration(milliseconds: 10)),
          ),
        ],
      );
      addTearDown(container.dispose);
      final told = <int>[];
      container.listen(analysisTrialProvider, (_, now) {
        final done = now.clip(_personal)?.progress?.$1;
        if (done != null && (told.isEmpty || told.last != done)) told.add(done);
      });
      final trial = container.read(analysisTrialProvider.notifier)
        ..setClip(_personal, clipId: 'one', media: _media('one.mp4'))
        ..choose(_personal, _anyone);
      final clock = Stopwatch()..start();
      await trial.measure();
      expect((told.first, told.last), (1, 60));
      expect(told, [...told]..sort());
      // Four a second, the first and the last.
      expect(
        told.length,
        lessThanOrEqualTo(clock.elapsed.inMilliseconds ~/ 250 + 2),
      );
    },
  );

  test(
    'both clips are measured one after the other, each on its own',
    () async {
      final api = FakePoseApi();
      final (container, trial) = _trial(api);
      _setBoth(trial);
      trial.setContactMoment(_personal, 80);
      trial.setDominantFoot(DominantFoot.left);
      await trial.measure();

      expect(_sessionCalls(api), ['open', 'close', 'open', 'close']);
      final state = _state(container);
      expect(state.isRunning, isFalse);
      final ClipMeasurement personal = state.result.personal!;
      final ClipMeasurement reference = state.result.reference!;
      expect(personal.sequence.clipId, 'personal');
      expect(reference.sequence.clipId, 'reference');
      expect((personal.contactPtsMs, reference.contactPtsMs), (80, null));
      // The answer about the foot is the user's own.
      expect(
        (personal.dominantFoot, reference.dominantFoot),
        (Side.left, null),
      );
      expect(personal.motion.contact.ptsMs, 80);
      // The foot is recorded and names no leg: somebody standing kicked with neither (ADR-034).
      expect(
        (
          personal.motion.kickingSide.dominantFoot,
          personal.motion.kickingSide.side,
        ),
        (Side.left, null),
      );
      expect(personal.isPartial, isFalse);
      expect(personal.selection['method'], 'subject_select');
      expect(personal.selection['method_version'], 3);
      expect(personal.selection['choices'], hasLength(1));
      expect(personal.selection['frames'], hasLength(4));
      expect(personal.document['contract'], 'arty.pose_motion');
      expect(personal.document['schema_version'], 2);
      expect(state.clip(_personal)!.phase, TrialPhase.done);
    },
  );

  test('work that is done is let go: what stops it holds the poses', () async {
    for (final gone in [null, 1]) {
      var stops = 0;
      final api = FakePoseApi(timesUs: [for (var i = 0; i < 30; i++) i * 40000])
        ..goneFrom = gone;
      final container = ProviderContainer(
        overrides: [
          motionAnalyserProvider.overrideWithValue(
            (requests) async => _CountedAnalysis(
              await startMotionAnalysis(requests),
              () => stops++,
            ),
          ),
          clipMeasurerProvider.overrideWithValue(
            _CountedMeasurer(
              SessionClipMeasurer(PoseSessions(api), FollowingHere(api)),
              () => stops++,
            ),
          ),
        ],
      );
      addTearDown(container.dispose);
      final trial = container.read(analysisTrialProvider.notifier);
      _setBoth(trial);
      await trial.measure();
      expect(
        _state(container).clip(_reference)!.phase,
        gone == null ? TrialPhase.done : TrialPhase.lost,
      );
      trial.clear();
      expect(stops, 0, reason: 'nobody seen from frame $gone on');
    }
  });

  testWidgets(
    'a right-footed kick of a user who named the left foot reaches the '
    'screen as the right leg and its knee',
    (tester) async {
      // The shared synthetic kick: a right leg, struck at 1600 ms, its knee then at 145 degrees
      // (175 - 105 + 100 * 0.75).
      final kick = casesOf(
        loadMotionCases(),
        'cases',
      ).singleWhere((c) => c['name'] == 'foot_left_kick_right');
      final pose = kick['pose']! as Map<String, Object?>;
      final frames = casesOf(pose, 'frames');
      final poses = [
        for (final frame in frames)
          Float64List.fromList([
            for (final landmark in frame['landmarks']! as List<Object?>)
              for (final value in landmark! as List<Object?>)
                (value as num?)?.toDouble() ?? double.nan,
          ]),
      ];
      final api = FakePoseApi(
        width: pose['display_width']! as int,
        height: pose['display_height']! as int,
        timesUs: [for (final f in frames) (f['pts_ms']! as int) * 1000],
        poses: [poses.first],
      );
      api.seenIn = (_) => [poses[api.calls('next').length - 1]];
      final (container, trial) = _trial(api);
      // Where the hips are in the first frame.
      final first = poses.first;
      trial.setClip(_personal, clipId: 'kick', media: _media('kick.mp4'));
      trial.choose(
        _personal,
        PointChoice(
          0,
          x: (first[5 * 23] + first[5 * 24]) / 2,
          y: (first[5 * 23 + 1] + first[5 * 24 + 1]) / 2,
        ),
      );
      trial.setContactMoment(_personal, kick['contact_pts_ms']! as int);
      trial.setDominantFoot(DominantFoot.left);
      await tester.runAsync(trial.measure);

      await pumpPersonScreen(
        tester,
        TrialResultScreen(
          texts: proposedPersonSelectionTexts(const Locale('en')),
          summary: summariseTrial(_state(container).result),
          onChooseAgain: (_) {},
          onDone: () {},
        ),
        size: const Size(390, 2400),
      );
      expect(find.text('Kicking leg: right'), findsOneWidget);
      expect(
        find.text(
          'You chose left as your dominant foot. In this video ARTY sees the '
          'right leg kicking.',
        ),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: find.byWidgetPredicate(
            (w) =>
                w is Semantics &&
                w.properties.label == 'Knee of the kicking leg',
          ),
          matching: find.text('145°'),
        ),
        findsOneWidget,
      );
    },
  );

  test('a value that the evidence does not support is not given', () async {
    const name = 'one_person_walks';
    final api = FakePoseApi.recorded(name);
    final (container, trial) = _trial(api);
    final scene = loadSubjectCases().singleWhere((c) => c['name'] == name);
    final mark = api.timesUs[api.timesUs.length ~/ 2] ~/ 1000;
    trial.setClip(_personal, clipId: 'a', media: _media('a.mp4'));
    for (final choice in objects(scene['choices']).map(choiceOf)) {
      trial.choose(_personal, choice);
    }
    trial.setContactMoment(_personal, mark);
    trial.setDominantFoot(DominantFoot.left);
    await trial.measure();
    final personal = _state(container).result.personal!;
    final all = analyzeClip(
      personal.sequence,
      dominantFoot: Side.left,
      contactPtsMs: mark,
    );
    final kept = jsonEncode(gate(all, assess(personal.sequence, all)).toJson());
    expect(
      kept,
      isNot(jsonEncode(all.toJson())),
      reason: 'something to refuse',
    );
    expect(jsonEncode(personal.motion.toJson()), kept);
    expect(personal.reliabilityRules, reliabilityRulesVersion);
  });

  test(
    'another contact or foot measures again without following again',
    () async {
      final api = FakePoseApi();
      final (container, trial) = _trial(api);
      _setBoth(trial);
      await trial.measure();
      final asked = api.log.length;
      trial.setContactMoment(_personal, 40);
      expect(_state(container).result.personal, isNull);
      expect(_state(container).result.reference, isNotNull);
      await trial.measure();
      expect(_state(container).result.personal!.motion.contact.ptsMs, 40);
      expect(api.log, hasLength(asked));
    },
  );

  test('replacing one clip keeps the choice and result of the other', () async {
    final (container, trial) = _trial(FakePoseApi());
    _setBoth(trial);
    await trial.measure();
    final kept = _state(container).result.reference;
    trial.setClip(_personal, clipId: 'new', media: _media('new.mp4'));
    final state = _state(container);
    expect(state.clip(_personal)!.choices, isEmpty);
    expect(state.result.personal, isNull);
    expect(state.clip(_reference)!.choices, hasLength(1));
    expect(state.result.reference, same(kept));
    // The same clip given again changes nothing.
    trial.setClip(
      _reference,
      clipId: 'reference',
      media: _media('reference.mp4'),
    );
    expect(_state(container).result.reference, same(kept));
  });

  test(
    'a loss waits for the user: chosen again, he is measured to the end',
    () async {
      const name = 'chosen_again_after_a_meeting';
      final [first, second] = [
        for (final data in objects(
          loadSubjectCases().singleWhere((c) => c['name'] == name)['choices'],
        ))
          choiceOf(data),
      ];
      final api = FakePoseApi.recorded(name);
      final (container, trial) = _trial(api);
      _setBoth(trial, first);
      await trial.measure();
      // Both were measured: a loss in one does not stop the other.
      for (final role in VideoRole.values) {
        final clip = _state(container).clip(role)!;
        expect(clip.phase, TrialPhase.lost);
        expect((clip.outcome! as ClipLost).at.timeMs, 733);
        expect(clip.measurement, isNull);
      }

      trial.choose(_personal, second);
      await trial.measure();
      final personal = _state(container).result.personal!;
      expect(personal.isPartial, isFalse);
      expect(personal.selection['choices'], hasLength(2));
      expect(_state(container).clip(_reference)!.phase, TrialPhase.lost);

      await trial.keepMeasuredPart(_reference);
      final reference = _state(container).result.reference!;
      expect(reference.isPartial, isTrue);
      expect(reference.selection['choices'], hasLength(1));
      expect(reference.sequence.frames, hasLength(48));
      expect(reference.sequence.frames.last.status, FrameStatus.noPose);
    },
  );

  test('a choice made earlier than before forgets the later ones', () {
    final (container, trial) = _trial(FakePoseApi());
    trial.setClip(_personal, clipId: 'a', media: _media('a.mp4'));
    for (final ms in [0, 80, 120, 40]) {
      trial.choose(_personal, PointChoice(ms, x: 0.5, y: 0.45));
    }
    expect(
      [for (final c in _state(container).clip(_personal)!.choices) c.timeMs],
      [0, 40],
    );
  });

  for (final (name, broken) in <(String, MotionAnalyser)>[
    ('cannot start', (_) async => throw Exception('no isolate')),
    ('ends in an error', (_) async => _FailedAnalysis()),
  ]) {
    test('an analysis that $name fails its clip and the run goes on', () async {
      final api = FakePoseApi();
      var asked = 0;
      final (container, trial) = _trial(
        api,
        // The first clip only.
        analyser: (clips) =>
            asked++ == 0 ? broken(clips) : startMotionAnalysis(clips),
      );
      _setBoth(trial);
      await trial.measure();

      final state = _state(container);
      expect(state.isRunning, isFalse);
      expect(state.clip(_personal)!.phase, TrialPhase.failed);
      final outcome = state.clip(_personal)!.outcome! as ClipFailed;
      expect(outcome.failure.code, 'unknown');
      expect(state.result.personal, isNull);
      expect(state.clip(_reference)!.phase, TrialPhase.done);

      await trial.measure();
      expect(_state(container).clip(_personal)!.phase, TrialPhase.done);
    });
  }

  test('a failure is told as it came, and can be tried again', () async {
    final api = FakePoseApi()
      ..failures['open'] = PlatformException(
        code: 'file_missing',
        details: 'permission',
      );
    final (container, trial) = _trial(api);
    _setBoth(trial);
    await trial.measure();
    final clip = _state(container).clip(_personal)!;
    expect(clip.phase, TrialPhase.failed);
    expect(
      unreadableReasonFor((clip.outcome! as ClipFailed).failure),
      UnreadableReason.noPermission,
    );
    api.failures.clear();
    await trial.measure();
    expect(_state(container).result.personal, isNotNull);
    expect(_state(container).result.reference, isNotNull);
  });

  test('cancel keeps the choices, and a late answer changes nothing', () async {
    final api = FakePoseApi()..gates['look'] = Completer<void>();
    final (container, trial) = _trial(api);
    _setBoth(trial);
    final run = trial.measure();
    await pumpEventQueue();
    expect(_state(container).clip(_personal)!.phase, TrialPhase.measuring);
    trial.cancel();
    final after = _state(container);
    expect(after.isRunning, isFalse);
    expect(after.stoppedInBackground, isFalse);
    expect(after.clip(_personal)!.phase, TrialPhase.cancelled);
    expect(after.clip(_personal)!.choices, hasLength(1));
    expect(after.clip(_reference)!.phase, TrialPhase.ready);
    api.gates['look']!.complete();
    await run;
    await pumpEventQueue();
    expect(_state(container), same(after));
    expect(_sessionCalls(api), ['open', 'close']);
  });

  test('cancel while the engine runs leaves no result', () async {
    final api = FakePoseApi();
    final (container, trial) = _trial(api);
    _setBoth(trial);
    final sub = container.listen(analysisTrialProvider, (_, state) {
      if (state.clip(_personal)!.phase == TrialPhase.analysing) trial.cancel();
    });
    await trial.measure();
    sub.close();
    await pumpEventQueue();
    expect(_state(container).clip(_personal)!.phase, TrialPhase.cancelled);
    expect(_state(container).result.personal, isNull);
  });

  test(
    'replacing the clip being measured goes on with the other one',
    () async {
      final gate = Completer<void>();
      final api = FakePoseApi()..gates['look'] = gate;
      final (container, trial) = _trial(api);
      _setBoth(trial);
      final run = trial.measure();
      await pumpEventQueue();
      api.gates.remove('look');
      trial.setClip(_personal, clipId: 'new', media: _media('new.mp4'));
      gate.complete();
      await run;
      final state = _state(container);
      expect(state.result.personal, isNull);
      expect(state.clip(_personal)!.phase, TrialPhase.ready);
      expect(state.result.reference, isNotNull);
    },
  );

  test('the app in the background stops the measuring and says so', () async {
    final api = FakePoseApi()..gates['look'] = Completer<void>();
    final (container, trial) = _trial(api);
    _setBoth(trial);
    final run = trial.measure();
    await pumpEventQueue();
    binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    expect(_state(container).isRunning, isTrue);
    binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    final state = _state(container);
    expect(state.isRunning, isFalse);
    expect(state.stoppedInBackground, isTrue);
    expect(state.clip(_personal)!.choices, hasLength(1));
    binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    api.gates.remove('look')!.complete();
    await run;
    await trial.measure();
    expect(_state(container).stoppedInBackground, isFalse);
    expect(_state(container).result.personal, isNotNull);
  });

  test('a disposed trial closes its session and hears nothing more', () async {
    final api = FakePoseApi()..gates['look'] = Completer<void>();
    final (container, trial) = _trial(api);
    _setBoth(trial);
    final run = trial.measure();
    await pumpEventQueue();
    container.dispose();
    api.gates['look']!.complete();
    await run;
    await pumpEventQueue();
    expect(_sessionCalls(api), ['open', 'close']);
  });

  test('with the flag off nothing reaches the native side', () async {
    final container = ProviderContainer();
    addTearDown(container.dispose);
    expect(container.read(poseTrialProvider), isFalse);
    expect(container.read(clipMeasurerProvider), isNull);
    expect(container.read(clipFrameReaderFactoryProvider), isNull);
    final trial = container.read(analysisTrialProvider.notifier);
    _setBoth(trial);
    await trial.measure();
    final state = _state(container);
    expect(state.isRunning, isFalse);
    expect(state.clip(_personal)!.phase, TrialPhase.ready);
  });

  test('with the flag on the app has a reader and a measurer', () {
    final container = ProviderContainer(
      overrides: [poseTrialProvider.overrideWithValue(true)],
    );
    addTearDown(container.dispose);
    expect(container.read(clipMeasurerProvider), isNotNull);
    expect(container.read(clipFrameReaderFactoryProvider), isNotNull);
  });
}
