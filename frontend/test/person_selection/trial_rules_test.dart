// Independent checks of three rules of the SPEC-003 trial (P18-Q2):
//  R1  without the consent, or with another clip, nothing of the trial is left, and nothing late
//      brings it back;
//  R2  a chosen person who is refused as "more than one there" is asked once more with his box;
//  R3  a loss that no later choice can undo is said at once, and says what a full run would say.
//
// The random cases are seeded: a failure names its seed.
import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:arty/app.dart';
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/application/clip_measurer.dart';
import 'package:arty/features/person_selection/application/pose_trial_providers.dart';
import 'package:arty/features/person_selection/application/trial_flow_controller.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_stopped_screen.dart';
import 'package:arty/features/person_selection/presentation/nobody_screen.dart';
import 'package:arty/features/person_selection/presentation/opening_video_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/presentation/clip_player.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../motion/subject_cases.dart';
import '../support/pump_app.dart';
import '../video_input/video_input_screen_test.dart' show reachConfirm;
import 'pose_api_fake.dart';

// ---- following, without the app ----

MeasureRequest _request(
  List<SubjectChoice> choices, {
  List<BoxChoice> shown = const [],
}) => MeasureRequest(
  path: 'clip.mp4',
  clipId: 'single',
  role: VideoRole.personal,
  choices: choices,
  shown: shown,
);

MeasuringJob _job(
  FakePoseApi api,
  List<SubjectChoice> choices, {
  List<BoxChoice> shown = const [],
  void Function(int, int)? onProgress,
}) => SessionClipMeasurer(
  PoseSessions(api),
  FollowingHere(api),
).measure(_request(choices, shown: shown), onProgress: onProgress);

/// The box of [standing] in the middle.
BoxChoice _boxAt(int timeMs) =>
    BoxChoice(timeMs, left: 0.48, top: 0.35, right: 0.52, bottom: 0.7);

PointChoice _pointAt(int timeMs) => PointChoice(timeMs, x: 0.5, y: 0.45);

/// The times of the frames in milliseconds from the first one, as ClipTimeline counts them.
List<int> _msOf(List<int> timesUs) => [
  for (final us in timesUs)
    (us / 1000 + 0.5).floor() - (timesUs.first / 1000 + 0.5).floor(),
];

/// Uneven frame times, between 8 and 150 ms apart.
List<int> _timesUs(math.Random random, int count) {
  var us = random.nextInt(5000000);
  return [for (var i = 0; i < count; i++) us += 8000 + random.nextInt(142000)];
}

/// A picture with people at places of the whole picture, another set on every frame: a look sees
/// those whom its region holds from head to feet.
class _Stage extends FakePoseApi {
  _Stage({required super.timesUs, required this.people});

  /// For each frame, everybody in it as `(across, lower)` of [standing].
  final List<List<(double, double)>> people;
  int _frame = -1;

  @override
  Future<FollowingStarted> startFollowing(String sessionId, String variant) {
    _frame = -1;
    return super.startFollowing(sessionId, variant);
  }

  @override
  Future<NextFrame?> next(String sessionId) async {
    final frame = await super.next(sessionId);
    if (frame != null) _frame = frame.index;
    return frame;
  }

  @override
  Future<List<SeenPoses>> look(
    String sessionId,
    List<PixelRegion> regions,
  ) async {
    await super.look(sessionId, regions);
    return [
      for (final r in regions)
        SeenPoses(
          poses: [
            for (final (at, lower) in people[_frame])
              if ((at - 0.02) * width >= r.left + 0.05 * r.width &&
                  (at + 0.02) * width <= r.left + 0.95 * r.width &&
                  (0.35 + lower) * height >= r.top + 0.05 * r.height &&
                  (0.7 + lower) * height <= r.top + 0.95 * r.height)
                _within(standing(at: at, lower: lower), r),
          ],
        ),
    ];
  }

  Float64List _within(Float64List pose, PixelRegion r) {
    for (var i = 0; i < 33; i++) {
      pose[5 * i] = (pose[5 * i] * width - r.left) / r.width;
      pose[5 * i + 1] = (pose[5 * i + 1] * height - r.top) / r.height;
    }
    return pose;
  }
}

/// A body too many on the frame [at] only, as the model reports it of one person who is alone.
class _TooManyAt extends FakePoseApi {
  _TooManyAt(this.at, {required super.timesUs});

  final int at;
  int _frame = -1;

  @override
  Future<NextFrame?> next(String sessionId) async {
    final frame = await super.next(sessionId);
    if (frame != null) _frame = frame.index;
    seenIn = _frame == at ? oneBodyTooMany : null;
    return frame;
  }
}

/// Holds, or fails, the call number [at] of the following (counted over all of its calls).
class _Nth extends FakePoseApi {
  _Nth({this.at = -1, this.fails = false});

  final int at;
  final bool fails;
  final Completer<void> gate = Completer<void>();

  /// The names of the calls of the following, in order.
  final List<String> asked = [];

  Future<void> _count(String name) async {
    asked.add(name);
    if (asked.length - 1 != at) return;
    if (fails) throw PlatformException(code: 'inference_failed');
    await gate.future;
  }

  @override
  Future<FollowingStarted> startFollowing(String id, String variant) async {
    await _count('startFollowing');
    return super.startFollowing(id, variant);
  }

  @override
  Future<NextFrame?> next(String id) async {
    await _count('next');
    return super.next(id);
  }

  @override
  Future<List<SeenPoses>> look(String id, List<PixelRegion> regions) async {
    await _count('look');
    return super.look(id, regions);
  }

  @override
  Future<Uint8List> colours(String id, Int32List xy) async {
    await _count('colours');
    return super.colours(id, xy);
  }
}

/// What a run says, without the list of the choices it was given.
Map<String, Object?> _said(ClipOutcome outcome) {
  Map<String, Object?> followed(FollowedClip? clip) => clip == null
      ? {}
      : {
          'sequence': clip.sequence.toJson(),
          'frames': clip.selection['frames'],
        };
  return switch (outcome) {
    ClipLost(:final at, :final reason, :final kept) => {
      'lost': reason,
      'at': (at.frameIndex, at.timeMs),
      ...followed(kept),
    },
    ClipNobody(:final at, :final reason, :final kept) => {
      'nobody': reason,
      'at': (at.frameIndex, at.timeMs),
      ...followed(kept),
    },
    ClipComplete(followed: final clip) => {'complete': true, ...followed(clip)},
    ClipFailed(:final failure) => {'failed': failure.code},
    ClipCancelled() => {'cancelled': true},
  };
}

// ---- the app ----

final _texts = proposedPersonSelectionTexts(const Locale('en'));

/// One grey pixel, as the picture of every frame.
final _pixel = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNoAAAAggCB'
  'd1aOKwAAAABJRU5ErkJggg==',
);

class _Player extends ClipPlayer {
  _Player(LocalMediaRef media);
  @override
  Future<void> initialize() async => notifyListeners();
  @override
  bool get ready => true;
  @override
  bool get failed => false;
  @override
  bool get playing => false;
  @override
  Duration get position => Duration.zero;
  @override
  Duration get duration => const Duration(seconds: 12);
  @override
  double get aspectRatio => 9 / 16;
  @override
  Future<void> play() async {}
  @override
  Future<void> pause() async {}
  @override
  Future<void> seekTo(Duration position) async {}
  @override
  Widget buildView(BuildContext context) => const SizedBox.expand();
}

class _Analysis implements MotionJob {
  _Analysis(this._motion, this._gate);
  final List<ClipMotion> _motion;
  final Completer<void>? _gate;
  @override
  Future<List<ClipMotion>> get result async {
    await _gate?.future;
    return _motion;
  }

  @override
  Future<void> get exited => Future.value();

  /// Cancels nothing: the answer comes late, as from a worker that had it ready.
  @override
  void cancel() {}
}

class _World {
  final api = FakePoseApi(
    timesUs: [for (var i = 0; i < 100; i++) 1000000 + i * 40000],
  )..picture = _pixel;

  /// The start of an analysis, and its result, wait for these.
  Completer<void>? analyserGate;
  Completer<void>? resultGate;
  int analysed = 0;
  int _files = 0;

  List<Override> get overrides {
    final sessions = PoseSessions(api);
    return [
      videoPickerProvider.overrideWithValue(
        FakeVideoPicker(
          onPick: (role) async => Picked(
            LocalMediaRef(
              path: '/cache/${role.name}_${_files++}.mp4',
              ownedByArty: true,
            ),
          ),
        ),
      ),
      mediaProbeProvider.overrideWithValue(
        FakeMediaProbe(
          onProbe: (media, id) async => ProbeSucceeded(
            syntheticMetadata(),
            thumbnail: const ThumbnailRef(
              width: 90,
              height: 160,
              synthetic: true,
            ),
          ),
          onBrightness: (_) async => 0.5,
        ),
      ),
      clipFilesProvider.overrideWithValue(FakeClipFiles()),
      clipPlayerFactoryProvider.overrideWithValue(_Player.new),
      poseTrialProvider.overrideWithValue(true),
      poseSessionsProvider.overrideWithValue(sessions),
      clipMeasurerProvider.overrideWithValue(
        SessionClipMeasurer(sessions, FollowingHere(api)),
      ),
      motionAnalyserProvider.overrideWithValue((clips) async {
        analysed++;
        await analyserGate?.future;
        return _Analysis([
          for (final clip in clips)
            analyzeClip(
              clip.pose,
              dominantFoot: clip.dominantFoot,
              contactPtsMs: clip.contactPtsMs,
            ),
        ], resultGate);
      }),
    ];
  }

  void expectAllClosed() {
    List<String> ids(String call) =>
        [for (final line in api.calls(call)) line.split(' ').last]..sort();
    expect(ids('close'), ids('open'));
    expect(ids('close').toSet(), hasLength(ids('close').length));
  }

  /// Lets every held call answer now.
  void release() {
    for (final gate in [...api.gates.values, analyserGate, resultGate]) {
      if (gate != null && !gate.isCompleted) gate.complete();
    }
    api.gates.clear();
  }
}

/// Every frame picture that a screen of this test showed.
final _pictures = <ImageProvider>{};

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 40; i++) {
    await tester.pump(const Duration(milliseconds: 50));
    for (final image in tester.widgetList<Image>(find.byType(Image))) {
      if (image.image is MemoryImage) _pictures.add(image.image);
    }
    if (!tester.binding.hasScheduledFrame) break;
  }
}

Future<void> _tap(WidgetTester tester, Finder target) async {
  await tester.ensureVisible(target);
  await tester.pump();
  await tester.tap(target);
  await _settle(tester);
}

Future<void> _enter(WidgetTester tester, _World world) async {
  _pictures.clear();
  await pumpArty(tester, overrides: world.overrides);
  await openVideoInput(tester);
  await reachConfirm(tester);
  await _tap(tester, find.text('Right'));
  await _tap(tester, find.widgetWithText(ChoiceChip, 'Yes'));
  await _tap(tester, find.byType(SwitchListTile));
  await _tap(tester, find.text('Prepare for analysis'));
  await _tap(tester, find.text(_texts.trialEntryAction));
}

Future<void> _person(WidgetTester tester) =>
    _tap(tester, find.text(_texts.followOne));

Future<void> _moment(WidgetTester tester) =>
    _tap(tester, find.text(_texts.thisMoment));

Future<void> _both(WidgetTester tester) async {
  for (var i = 0; i < 2; i++) {
    await _person(tester);
    await _moment(tester);
  }
}

Future<void> _lifecycle(
  WidgetTester tester,
  List<AppLifecycleState> states,
) async {
  for (final state in states) {
    tester.binding.handleAppLifecycleStateChanged(state);
  }
  await _settle(tester);
}

Future<void> _hide(WidgetTester tester) => _lifecycle(tester, [
  AppLifecycleState.inactive,
  AppLifecycleState.hidden,
  AppLifecycleState.paused,
]);

Future<void> _show(WidgetTester tester) => _lifecycle(tester, [
  AppLifecycleState.hidden,
  AppLifecycleState.inactive,
  AppLifecycleState.resumed,
]);

/// A step of the trial: how to get there, and what shows that it was reached.
class _Step {
  const _Step(this.name, this.reach, this.screen);

  final String name;
  final Future<void> Function(WidgetTester, _World) reach;
  final Type screen;
}

const _backgroundChoosing = 'your contact, with the app in the background';

final _steps = <_Step>[
  _Step('choosing your person', (t, w) async {}, ChoosePersonScreen),
  _Step('your contact', (t, w) => _person(t), ContactMomentScreen),
  _Step('choosing the reference person', (t, w) async {
    await _person(t);
    await _moment(t);
  }, ChoosePersonScreen),
  _Step('the reference contact', (t, w) async {
    await _person(t);
    await _moment(t);
    await _person(t);
  }, ContactMomentScreen),
  _Step('a reader whose picture is late', (t, w) async {
    w.api.gates['showFrame'] = Completer<void>();
    await _person(t);
    await _moment(t);
  }, OpeningVideoScreen),
  for (final call in ['open', 'startFollowing', 'next', 'look'])
    _Step('measuring, $call not answered', (t, w) async {
      await _person(t);
      await _moment(t);
      await _person(t);
      // Set only now: the readers of the choosing screens open sessions too.
      w.api.gates[call] = Completer<void>();
      await _moment(t);
    }, MeasuringScreen),
  _Step('the analysis not started', (t, w) async {
    w.analyserGate = Completer<void>();
    await _both(t);
  }, MeasuringScreen),
  _Step('the analysis not answered', (t, w) async {
    w.resultGate = Completer<void>();
    await _both(t);
  }, MeasuringScreen),
  _Step('lost', (t, w) async {
    w.api.goneFrom = 10;
    await _both(t);
  }, LostTrackScreen),
  _Step('choosing again after a loss', (t, w) async {
    w.api.goneFrom = 10;
    await _both(t);
    await _tap(t, find.text(_texts.chooseAgain));
  }, ChoosePersonScreen),
  _Step('the measured part being analysed', (t, w) async {
    w.api.goneFrom = 10;
    await _both(t);
    w.resultGate = Completer<void>();
    await _tap(t, find.text(_texts.useMeasured));
  }, MeasuringScreen),
  _Step('nobody there', (t, w) async {
    w.api.goneFrom = 0;
    await _both(t);
  }, NobodyScreen),
  _Step('unreadable', (t, w) async {
    w.api.badPaths.add('/cache/personal_0.mp4');
    await _both(t);
  }, UnreadableVideoScreen),
  _Step('stopped in the background', (t, w) async {
    w.api.gates['next'] = Completer<void>();
    await _both(t);
    await _hide(t);
    await _show(t);
  }, MeasuringStoppedScreen),
  _Step('the result', (t, w) => _both(t), TrialResultScreen),
  _Step(_backgroundChoosing, (t, w) async {
    await _person(t);
    await _hide(t);
  }, ContactMomentScreen),
];

void _expectNothingLeft(ProviderContainer container) {
  final trial = container.read(analysisTrialProvider);
  expect(trial.personal, isNull);
  expect(trial.reference, isNull);
  expect(trial.isRunning, isFalse);
  expect(trial.stoppedInBackground, isFalse);
  expect(trial.dominantFoot, isNull);
  final flow = container.read(trialFlowProvider);
  expect(flow.step, TrialStep.person);
  expect(flow.role, VideoRole.personal);
  expect(flow.rechoosing, isFalse);
  expect(flow.answers, isEmpty);
  expect(flow.running, isEmpty);
}

void _expectNoScreenOfTheTrial() {
  for (final screen in [for (final step in _steps) step.screen]) {
    expect(find.byType(screen), findsNothing, reason: '$screen');
  }
}

void main() {
  group('R1: without the consent nothing of the trial is left', () {
    for (final step in _steps) {
      testWidgets('withdrawn at: ${step.name}', (tester) async {
        final world = _World();
        await _enter(tester, world);
        await step.reach(tester, world);
        // In the background no frame is drawn: the screen is the one that was left.
        expect(find.byType(step.screen), findsOneWidget);
        final container = ProviderScope.containerOf(
          tester.element(find.byType(ArtyApp)),
        );
        expect(container.read(analysisTrialProvider).personal, isNotNull);

        container
            .read(videoInputControllerProvider.notifier)
            .setProcessingConsent(false);
        await _settle(tester);
        if (step.name == _backgroundChoosing) await _show(tester);
        _expectNothingLeft(container);
        _expectNoScreenOfTheTrial();

        // Whatever was held answers now.
        world.release();
        await _settle(tester);
        _expectNothingLeft(container);
        _expectNoScreenOfTheTrial();
        world.expectAllClosed();
        for (final picture in _pictures) {
          expect(
            PaintingBinding.instance.imageCache.containsKey(picture),
            isFalse,
            reason: 'a frame of the trial is still cached',
          );
        }

        // A new consent: from the beginning, and through to a result.
        world.api
          ..goneFrom = null
          ..badPaths.clear();
        world
          ..analyserGate = null
          ..resultGate = null;
        await _tap(tester, find.byType(SwitchListTile));
        await _tap(tester, find.text('Prepare for analysis'));
        _expectNothingLeft(container);
        await _tap(tester, find.text(_texts.trialEntryAction));
        final fresh = container.read(analysisTrialProvider);
        for (final role in VideoRole.values) {
          expect(fresh.clip(role)!.choices, isEmpty);
          expect(fresh.clip(role)!.shown, isEmpty);
          expect(fresh.clip(role)!.contactPtsMs, isNull);
          expect(fresh.clip(role)!.outcome, isNull);
          expect(fresh.clip(role)!.measurement, isNull);
        }
        expect(find.byType(ChoosePersonScreen), findsOneWidget);
        await _both(tester);
        expect(find.byType(TrialResultScreen), findsOneWidget);
      });
    }

    for (final role in VideoRole.values) {
      testWidgets('the ${role.name} clip is replaced while measuring', (
        tester,
      ) async {
        final world = _World()..resultGate = Completer<void>();
        await _enter(tester, world);
        await _both(tester);
        final container = ProviderScope.containerOf(
          tester.element(find.byType(ArtyApp)),
        );
        final input = container.read(videoInputControllerProvider.notifier);
        await input.pick(role, rightsAcknowledged: true);
        await _settle(tester);
        _expectNothingLeft(container);
        _expectNoScreenOfTheTrial();
        world.release();
        await _settle(tester);
        _expectNothingLeft(container);
        world.expectAllClosed();
      });
    }

    testWidgets('withdrawn and given again in one go, under the trial screen', (
      tester,
    ) async {
      final world = _World();
      await _enter(tester, world);
      await _person(tester);
      final container = ProviderScope.containerOf(
        tester.element(find.byType(ArtyApp)),
      );
      container.read(videoInputControllerProvider.notifier)
        ..setProcessingConsent(false)
        ..setProcessingConsent(true);
      await _settle(tester);
      _expectNothingLeft(container);
      _expectNoScreenOfTheTrial();
      world.expectAllClosed();
    });
  });

  group('R2: asked once more with the box that was shown', () {
    test('at any frame of clips with uneven times: once, from the start, and '
        'the progress only grows', () async {
      for (var seed = 0; seed < 150; seed++) {
        final random = math.Random(seed);
        final times = _timesUs(random, 2 + random.nextInt(14));
        final ms = _msOf(times);
        final k = random.nextInt(times.length);
        final api = _TooManyAt(k, timesUs: times);
        final progress = <int>[];
        final outcome = await _job(
          api,
          [_pointAt(ms[k])],
          shown: [_boxAt(ms[k])],
          onProgress: (done, total) {
            expect(total, times.length);
            progress.add(done);
          },
        ).outcome;
        final reason = 'seed $seed, frame $k of ${times.length}';
        final followed = (outcome as ClipComplete).followed;
        expect(api.calls('startFollowing'), hasLength(2), reason: reason);
        expect(api.calls('open'), hasLength(1), reason: reason);
        expect(api.calls('close'), hasLength(1), reason: reason);
        expect(progress, [
          for (var i = 1; i <= times.length; i++) i,
        ], reason: reason);
        expect(followed.sequence.frames.map((f) => f.status.name), [
          for (var i = 0; i < times.length; i++) i < k ? 'noPose' : 'pose',
        ], reason: reason);
        expect(followed.sequence.frames.map((f) => f.ptsMs), ms);
      }
    });

    test('not for a later or a different reason', () async {
      final times = [for (var i = 0; i < 40; i++) 1000000 + i * 40000];
      Future<(ClipOutcome, int)> run(
        FakePoseApi api, {
        List<SubjectChoice>? choices,
      }) async {
        final outcome = await _job(
          api,
          choices ?? [_pointAt(0)],
          shown: [_boxAt(0), _boxAt(20)],
        ).outcome;
        return (outcome, api.calls('startFollowing').length);
      }

      // Lost after he was followed.
      var (outcome, runs) = await run(
        FakePoseApi(timesUs: times)..goneFrom = 5,
      );
      expect(outcome, isA<ClipLost>());
      expect(runs, 1);

      // A second body comes to him while he is followed.
      final two = FakePoseApi(timesUs: times);
      two.seenIn = (_) => [
        standing(),
        if (two.calls('next').length > 5) standing(lower: 0.04),
      ];
      (outcome, runs) = await run(two);
      expect(
        ((outcome as ClipLost).kept.selection['frames']! as List)
            .cast<Map<String, Object?>>()
            .map((frame) => frame['reason']),
        contains(SubjectReason.moreThanOneThere.wireName),
      );
      expect(runs, 1);

      // Nobody at the choice.
      (outcome, runs) = await run(FakePoseApi(timesUs: times)..goneFrom = 0);
      expect((outcome as ClipNobody).reason, SubjectReason.nobodyThere);
      expect(runs, 1);

      // A time that no frame has.
      (outcome, runs) = await run(
        FakePoseApi(timesUs: times)..seenIn = oneBodyTooMany,
        choices: [_pointAt(20)],
      );
      expect((outcome as ClipNobody).reason, SubjectReason.noFrameAtThatTime);
      expect(runs, 1);

      // Asked again, followed, and lost later: not asked a third time.
      (outcome, runs) = await run(
        FakePoseApi(timesUs: times)
          ..seenIn = oneBodyTooMany
          ..goneFrom = 5,
      );
      expect(outcome, isA<ClipLost>());
      expect(runs, 2);
    });

    test(
      'a shown box of another time, or a choice that is a box, is not used',
      () async {
        for (final (choice, shown) in <(SubjectChoice, List<BoxChoice>)>[
          (_pointAt(0), const []),
          (_pointAt(0), [_boxAt(40)]),
          (
            BoxChoice(0, left: 0.4, top: 0.3, right: 0.6, bottom: 0.9),
            [_boxAt(0)],
          ),
        ]) {
          final api = FakePoseApi(poses: [standing(), standing(lower: 0.08)]);
          final outcome = await _job(api, [choice], shown: shown).outcome;
          expect(
            (outcome as ClipNobody).reason,
            SubjectReason.moreThanOneThere,
          );
          expect(api.calls('startFollowing'), hasLength(1));
        }
      },
    );

    // Bounded by the choices of the user: each may be asked once more, none a third time.
    test('never more than once for each choice', () async {
      final api = FakePoseApi()..seenIn = oneBodyTooMany;
      await _job(
        api,
        [_pointAt(0), _pointAt(80)],
        shown: [_boxAt(0), _boxAt(80)],
      ).outcome;
      expect(api.calls('startFollowing'), hasLength(1 + 2));
    });

    test('cancel or failure at every call of the second try ends so, and '
        'closes the session once', () async {
      final plain = _Nth()..seenIn = oneBodyTooMany;
      await _job(plain, [_pointAt(0)], shown: [_boxAt(0)]).outcome;
      final second = plain.asked.lastIndexOf('startFollowing');
      expect(second, greaterThan(0));
      expect(plain.asked.length - second, greaterThan(8));

      for (var at = second; at < plain.asked.length; at++) {
        final reason = 'call $at, ${plain.asked[at]}';
        final api = _Nth(at: at)..seenIn = oneBodyTooMany;
        final progress = <int>[];
        final job = _job(
          api,
          [_pointAt(0)],
          shown: [_boxAt(0)],
          onProgress: (done, _) => progress.add(done),
        );
        await pumpEventQueue();
        expect(api.asked, hasLength(at + 1), reason: reason);
        final told = [...progress];
        job.cancel();
        expect(await job.outcome, isA<ClipCancelled>(), reason: reason);
        api.gate.complete();
        await pumpEventQueue();
        expect(api.asked, hasLength(at + 1), reason: reason);
        expect(progress, told, reason: reason);
        expect(api.calls('close'), hasLength(1), reason: reason);

        final failing = _Nth(at: at, fails: true)..seenIn = oneBodyTooMany;
        final outcome = await _job(
          failing,
          [_pointAt(0)],
          shown: [_boxAt(0)],
        ).outcome;
        expect(outcome, isA<ClipFailed>(), reason: reason);
        expect(failing.calls('close'), hasLength(1), reason: reason);
      }
    });

    test('whatever the user chooses again, every point choice keeps the box '
        'shown with it', () {
      final container = ProviderContainer(
        overrides: [clipMeasurerProvider.overrideWithValue(null)],
      );
      addTearDown(container.dispose);
      final trial = container.read(analysisTrialProvider.notifier);
      for (var seed = 0; seed < 100; seed++) {
        final random = math.Random(seed);
        trial.clear();
        trial.setClip(
          VideoRole.personal,
          clipId: 'a',
          media: LocalMediaRef(path: 'a.mp4', ownedByArty: true),
        );
        for (var step = 0; step < 12; step++) {
          final time = 40 * random.nextInt(8);
          trial.choose(
            VideoRole.personal,
            _pointAt(time),
            shown: _boxAt(time),
            replaceAll: random.nextInt(4) == 0,
          );
          if (random.nextInt(3) == 0) {
            trial.setContactMoment(VideoRole.personal, 40);
          }
          final clip = container.read(analysisTrialProvider).personal!;
          final chosen = [for (final c in clip.choices) c.timeMs];
          expect(chosen, chosen.toSet().toList()..sort(), reason: 'seed $seed');
          expect(
            [for (final box in clip.shown) box.timeMs],
            chosen,
            reason: 'seed $seed',
          );
        }
      }
    });
  });

  group('R3: an early end says what a full run would say', () {
    /// A choice after the last frame: it forces the decoding of every frame and changes nothing.
    final beyond = _pointAt(3600000);

    test('on made clips with people who leave, hide and come back', () async {
      var lost = 0, early = 0, reasons = <LostReason>{};
      for (var seed = 0; seed < 600; seed++) {
        final random = math.Random(seed);
        final count = 8 + random.nextInt(50);
        final times = _timesUs(random, count);
        // He walks and is missed now and then, somebody else walks about.
        var him = 0.5, other = 0.2 + random.nextDouble() * 0.6;
        final missed = random.nextDouble() * 0.9;
        final company = random.nextBool();
        var away = 0;
        final people = [
          for (var i = 0; i < count; i++)
            () {
              him += (random.nextDouble() - 0.5) * 0.03;
              other += (random.nextDouble() - 0.5) * 0.12;
              other = other.clamp(0.05, 0.95);
              if (away > 0) {
                away--;
              } else if (i > 0 && random.nextDouble() < missed * 0.2) {
                away = random.nextInt(20);
              }
              return [if (away == 0) (him, 0.0), if (company) (other, 0.0)];
            }(),
        ];
        _Stage stage() => _Stage(timesUs: times, people: people);
        final short = stage(), full = stage();
        final choices = [_pointAt(0)];
        final said = await _job(short, choices).outcome;
        final whole = await _job(full, [...choices, beyond]).outcome;
        final reason = 'seed $seed';
        expect(_said(said), _said(whole), reason: reason);
        if (said is ClipLost) {
          lost++;
          reasons.add(said.reason);
          expect(said.kept.sequence.frames, hasLength(count), reason: reason);
          expect(full.calls('next'), hasLength(count + 1), reason: reason);
          if (short.calls('next').length < count) early++;
        }
      }
      // Not vacuous: many clips are lost, both ways, and end early.
      expect(lost, greaterThan(100));
      expect(early, greaterThan(100));
      expect(reasons, LostReason.values.toSet());
    });

    test('on the recorded cases', () async {
      var lost = 0, early = 0;
      for (final scene in loadSubjectCases()) {
        // One case is about frame times alone and has nothing to look at.
        if (!objects(scene['frames']).first.containsKey('pts_ms')) continue;
        final name = scene['name']! as String;
        final all = objects(scene['choices']).map(choiceOf).toList();
        final short = FakePoseApi.recorded(name);
        final full = FakePoseApi.recorded(name);
        final said = await _job(short, [all.first]).outcome;
        final whole = await _job(full, [all.first, beyond]).outcome;
        // A recording answers the looks of its own run only.
        if (said is ClipFailed) continue;
        expect(_said(said), _said(whole), reason: name);
        if (said is ClipLost) {
          lost++;
          if (short.calls('next').length < short.timesUs.length) early++;
        }
      }
      expect(lost, greaterThan(0), reason: 'no recorded case is lost');
      expect(early, greaterThan(0), reason: 'no recorded case ends early');
    });

    test('a later choice at any frame is reached, and before the loss or after '
        'it the clip is decoded to where it is needed', () async {
      const count = 40;
      final times = [for (var i = 0; i < count; i++) 1000000 + i * 40000];
      // Gone from frame 5 to 24, lost at frame 17 (more than 500 ms after frame 4).
      final people = [
        for (var i = 0; i < count; i++) [if (i < 5 || i >= 25) (0.5, 0.0)],
      ];
      for (var k = 5; k < count; k++) {
        final api = _Stage(timesUs: times, people: people);
        final outcome = await _job(api, [
          _pointAt(0),
          _pointAt(40 * k),
        ]).outcome;
        expect(
          api.calls('next').length,
          greaterThan(k),
          reason: 'choice at frame $k was not decoded',
        );
        if (k >= 25) {
          final frames = (outcome as ClipComplete).followed.sequence.frames;
          expect(
            frames.skip(k).map((f) => f.status.name),
            everyElement('pose'),
            reason: 'choice at frame $k',
          );
        } else {
          expect(outcome, isA<ClipNobody>(), reason: 'choice at frame $k');
          expect((outcome as ClipNobody).at.timeMs, 40 * k);
        }
      }
    });
  });
}
