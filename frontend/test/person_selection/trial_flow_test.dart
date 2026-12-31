// The trial from the two prepared videos to the result (SPEC-003, ADR-033), through the app
// itself: the real video input, router and screens, over the fake native session.
import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:arty/app.dart';
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/application/pose_trial_providers.dart';
import 'package:arty/features/person_selection/application/trial_flow_controller.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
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
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/presentation/clip_player.dart';
import 'package:arty/features/video_input/presentation/video_input_screen.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../video_input/video_input_screen_test.dart'
    show reachConfirm, tapContinue;
import 'pose_api_fake.dart';

const _personal = VideoRole.personal;
const _reference = VideoRole.reference;
const _trialPath = '/analysis/trial';

final _texts = proposedPersonSelectionTexts(const Locale('en'));
final _entry = find.text(_texts.trialEntryAction);

/// One grey pixel, as the picture of every frame.
final _pixel = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNoAAAAggCB'
  'd1aOKwAAAABJRU5ErkJggg==',
);

class _StandInPlayer extends ClipPlayer {
  _StandInPlayer(LocalMediaRef media);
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

class _Analysed implements MotionJob {
  _Analysed(this._motion);
  final List<ClipMotion> _motion;
  @override
  Future<List<ClipMotion>> get result => Future.value(_motion);
  @override
  Future<void> get exited => Future.value();
  @override
  void cancel() {}
}

class _World {
  _World({this.trial = true, this.lost});

  final bool trial;

  /// A pick Android hands back after it had killed the activity.
  final Picked? lost;

  /// The next pick cannot be read.
  bool pickFails = false;

  /// Four seconds at 25 frames a second.
  final api = FakePoseApi(
    timesUs: [for (var i = 0; i < 100; i++) 1000000 + i * 40000],
  )..picture = _pixel;
  int _files = 0;

  List<Override> get overrides {
    final sessions = PoseSessions(api);
    return [
      videoPickerProvider.overrideWithValue(
        FakeVideoPicker(
          lost: lost,
          onPick: (role) async => pickFails
              ? const PickFailed(RejectionReason.accessDenied)
              : Picked(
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
      clipPlayerFactoryProvider.overrideWithValue(_StandInPlayer.new),
      poseTrialProvider.overrideWithValue(trial),
      poseSessionsProvider.overrideWithValue(sessions),
      clipMeasurerProvider.overrideWithValue(
        SessionClipMeasurer(sessions, FollowingHere(api)),
      ),
      motionAnalyserProvider.overrideWithValue(
        (clips) async => _Analysed([
          for (final clip in clips)
            analyzeClip(
              clip.pose,
              dominantFoot: clip.dominantFoot,
              contactPtsMs: clip.contactPtsMs,
            ),
        ]),
      ),
    ];
  }

  /// Every session that was opened has been closed, and none twice.
  void expectAllClosed() {
    List<String> ids(String call) =>
        [for (final line in api.calls(call)) line.split(' ').last]..sort();
    expect(ids('close'), ids('open'));
    expect(ids('close').toSet(), hasLength(ids('close').length));
  }

  int get openSessions => api.calls('open').length - api.calls('close').length;
}

Future<void> _tap(WidgetTester tester, Finder target) async {
  await tester.ensureVisible(target);
  await tester.pump();
  await tester.tap(target);
  await _settle(tester);
}

/// Lets everything finish; a screen with a running indicator never settles.
Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 40; i++) {
    await tester.pump(const Duration(milliseconds: 50));
    if (!tester.binding.hasScheduledFrame) break;
  }
}

/// From Home through the video input to its panel "ready".
Future<void> _reachReady(WidgetTester tester, _World world) async {
  await pumpArty(tester, overrides: world.overrides);
  await openVideoInput(tester);
  await reachConfirm(tester);
  await _tap(tester, find.text('Right'));
  await _tap(tester, find.widgetWithText(ChoiceChip, 'Yes'));
  await _tap(tester, find.byType(SwitchListTile));
  await _tap(tester, find.text('Prepare for analysis'));
  expect(find.text('Videos ready'), findsOneWidget);
}

Future<void> _enter(WidgetTester tester, _World world) async {
  await _reachReady(tester, world);
  await _tap(tester, _entry);
}

T _screen<T extends Widget>(WidgetTester tester) {
  expect(find.byType(T), findsOneWidget);
  return tester.widget<T>(find.byType(T));
}

void _expectChoose(WidgetTester tester, VideoRole role) =>
    expect(_screen<ChoosePersonScreen>(tester).role, role);

void _expectContact(WidgetTester tester, VideoRole role) =>
    expect(_screen<ContactMomentScreen>(tester).role, role);

/// The one tap that chooses a person who is alone.
Future<void> _person(WidgetTester tester) =>
    _tap(tester, find.text(_texts.followOne));

Future<void> _moment(WidgetTester tester) =>
    _tap(tester, find.text(_texts.thisMoment));

/// Choose the person and the moment of both videos.
Future<void> _bothVideos(WidgetTester tester) async {
  for (final role in VideoRole.values) {
    _expectChoose(tester, role);
    await _person(tester);
    _expectContact(tester, role);
    await _moment(tester);
  }
}

Future<void> _back(WidgetTester tester) async {
  await tester.binding.handlePopRoute();
  await _settle(tester);
}

Future<void> _hide(WidgetTester tester) async {
  for (final state in [
    AppLifecycleState.inactive,
    AppLifecycleState.hidden,
    AppLifecycleState.paused,
  ]) {
    tester.binding.handleAppLifecycleStateChanged(state);
  }
  await _settle(tester);
}

Future<void> _resume(WidgetTester tester) async {
  for (final state in [
    AppLifecycleState.hidden,
    AppLifecycleState.inactive,
    AppLifecycleState.resumed,
  ]) {
    tester.binding.handleAppLifecycleStateChanged(state);
  }
  await _settle(tester);
}

ProviderContainer _container(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(ArtyApp)));

/// Nothing of either video is left in the trial: no choice, answer, still or result.
void _expectForgotten(ProviderContainer container) {
  final trial = container.read(analysisTrialProvider);
  expect(trial.personal, isNull);
  expect(trial.reference, isNull);
  expect(trial.isRunning, isFalse);
  expect(container.read(trialFlowProvider).answers, isEmpty);
}

/// Back from the result to the video input.
Future<void> _done(WidgetTester tester) async {
  await _tap(tester, find.text(_texts.done));
  expect(find.text('Videos ready'), findsOneWidget);
}

void main() {
  testWidgets('two videos go all the way to the result, one tap for a person '
      'who is alone', (tester) async {
    final world = _World();
    await _enter(tester, world);
    await _bothVideos(tester);
    final summary = _screen<TrialResultScreen>(tester).summary;
    expect(summary.personal, isNotNull);
    expect(summary.reference, isNotNull);
    final trial = _container(tester).read(analysisTrialProvider);
    // The foot is the one answered in the video input.
    expect(trial.dominantFoot?.name, DominantFoot.right.name);
    expect(world.openSessions, 0, reason: 'no reader behind the result');
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets(
    'a body that the model makes up beside one person who is alone does '
    'not send the user back',
    (tester) async {
      final world = _World();
      world.api.seenIn = oneBodyTooMany;
      await _enter(tester, world);
      await _bothVideos(tester);
      final summary = _screen<TrialResultScreen>(tester).summary;
      expect(summary.personal, isNotNull);
      expect(summary.reference, isNotNull);
      await _done(tester);
      world.expectAllClosed();
    },
  );

  testWidgets('opened again it goes on where it was', (tester) async {
    final world = _World();
    await _enter(tester, world);
    await _person(tester);
    _expectContact(tester, _personal);
    // Contact, then person, then out.
    await _back(tester);
    _expectChoose(tester, _personal);
    await _back(tester);
    expect(find.text('Videos ready'), findsOneWidget);
    world.expectAllClosed();
    await _tap(tester, _entry);
    _expectChoose(tester, _personal);
    await _bothVideos(tester);
    await _done(tester);
    final sessions = world.api.calls('open').length;
    await _tap(tester, _entry);
    _screen<TrialResultScreen>(tester);
    expect(world.api.calls('open'), hasLength(sessions));
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('lost in both videos: each is chosen again at that moment and '
      'measured alone', (tester) async {
    final world = _World();
    await _enter(tester, world);
    world.api.goneFrom = 20;
    await _bothVideos(tester);
    final lost = _screen<LostTrackScreen>(tester);
    expect(lost.role, _personal);
    expect(lost.total, const Duration(milliseconds: 3960));
    expect(lost.position, greaterThan(Duration.zero));

    await _tap(tester, find.text(_texts.chooseAgain));
    _expectChoose(tester, _personal);
    final choose = _screen<ChoosePersonScreen>(tester);
    expect(
      choose.shown.moment.timeMs,
      lost.position.inMilliseconds,
      reason: 'at the moment of the loss',
    );
    world.api.goneFrom = null;
    final followed = world.api.calls('startFollowing').length;
    await _person(tester);
    expect(world.api.calls('startFollowing'), hasLength(followed + 1));
    expect(_screen<LostTrackScreen>(tester).role, _reference);

    await _tap(tester, find.text(_texts.chooseAgain));
    _expectChoose(tester, _reference);
    await _person(tester);
    final summary = _screen<TrialResultScreen>(tester).summary;
    expect(summary.personal!.isPartial, isFalse);
    expect(summary.reference!.isPartial, isFalse);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('lost: the measured part can be kept', (tester) async {
    final world = _World();
    await _enter(tester, world);
    world.api.goneFrom = 20;
    await _bothVideos(tester);
    for (final role in VideoRole.values) {
      expect(_screen<LostTrackScreen>(tester).role, role);
      await _tap(tester, find.text(_texts.useMeasured));
    }
    final summary = _screen<TrialResultScreen>(tester).summary;
    expect(summary.personal!.isPartial, isTrue);
    expect(summary.reference!.isPartial, isTrue);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('nobody found: he is chosen again at that moment', (
    tester,
  ) async {
    final world = _World();
    await _enter(tester, world);
    world.api.goneFrom = 0;
    await _bothVideos(tester);
    final nobody = _screen<NobodyScreen>(tester);
    expect(nobody.role, _personal);
    expect(nobody.onUseMeasured, isNull);
    world.api.goneFrom = null;
    await _tap(tester, find.text(_texts.chooseAgain));
    _expectChoose(tester, _personal);
    await _person(tester);
    expect(_screen<NobodyScreen>(tester).role, _reference);
    await _tap(tester, find.text(_texts.chooseAgain));
    await _person(tester);
    _screen<TrialResultScreen>(tester);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('unreadable: after trying again it is measured', (tester) async {
    final world = _World();
    await _enter(tester, world);
    world.api.badPaths.add('/cache/personal_0.mp4');
    await _bothVideos(tester);
    expect(_screen<UnreadableVideoScreen>(tester).role, _personal);
    // Left and opened again it goes on where it was: it does not try by itself.
    final opened = world.api.calls('open').length;
    await _tap(tester, find.text(_texts.replaceVideo));
    await _tap(tester, _entry);
    expect(_screen<UnreadableVideoScreen>(tester).role, _personal);
    expect(world.api.calls('open'), hasLength(opened));
    world.api.badPaths.clear();
    await _tap(tester, find.text(_texts.retry));
    _screen<TrialResultScreen>(tester);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('a video that cannot be opened for choosing can be tried again', (
    tester,
  ) async {
    final world = _World();
    world.api.failures['open'] = PlatformException(code: 'decode_failed');
    await _enter(tester, world);
    expect(_screen<UnreadableVideoScreen>(tester).role, _personal);
    world.api.failures.clear();
    await _tap(tester, find.text(_texts.retry));
    _expectChoose(tester, _personal);
    await _back(tester);
    expect(find.text('Videos ready'), findsOneWidget);
    world.expectAllClosed();
  });

  testWidgets('unreadable: replaced in the video input, which withdraws the '
      'consent, and nothing of the other video is kept', (tester) async {
    final world = _World();
    await _enter(tester, world);
    world.api.badPaths.add('/cache/personal_0.mp4');
    await _bothVideos(tester);
    final container = _container(tester);
    final measured = container.read(analysisTrialProvider).result.reference;
    expect(measured, isNotNull);
    await _tap(tester, find.text(_texts.replaceVideo));
    expect(find.text('Videos ready'), findsOneWidget);
    world.expectAllClosed();

    final input = container.read(videoInputControllerProvider.notifier);
    await input.remove(_personal);
    await _settle(tester);
    _expectForgotten(container);
    await input.pick(_personal, rightsAcknowledged: true);
    await _settle(tester);
    for (final question in Question.values) {
      input.setAnswer(_personal, question, Answer.yes);
    }
    input.setAngleSimilar(Answer.yes);
    await _settle(tester);
    await tapContinue(tester);
    await tapContinue(tester);
    input.setProcessingConsent(true);
    await _settle(tester);
    await _tap(tester, find.text('Prepare for analysis'));
    expect(find.text('Videos ready'), findsOneWidget);

    await _tap(tester, _entry);
    await _bothVideos(tester);
    final summary = _screen<TrialResultScreen>(tester).summary;
    expect(summary.personal, isNotNull);
    expect(
      container.read(analysisTrialProvider).result.reference,
      isNot(same(measured)),
    );
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('unticking the consent forgets what was measured at once, and '
      'a new consent starts from the beginning', (tester) async {
    final world = _World();
    await _enter(tester, world);
    await _bothVideos(tester);
    final container = _container(tester);
    await _done(tester);
    expect(container.read(analysisTrialProvider).result.personal, isNotNull);

    await _tap(tester, find.byType(SwitchListTile));
    _expectForgotten(container);

    await _tap(tester, find.byType(SwitchListTile));
    await _tap(tester, find.text('Prepare for analysis'));
    await _tap(tester, _entry);
    await _bothVideos(tester);
    expect(find.byType(TrialResultScreen), findsOneWidget);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('consent withdrawn while measuring stops the work, closes what '
      'is open and leaves the trial', (tester) async {
    final world = _World();
    await _enter(tester, world);
    final gate = world.api.gates['next'] = Completer<void>();
    await _bothVideos(tester);
    expect(find.byType(MeasuringScreen), findsOneWidget);
    final container = _container(tester);

    container
        .read(videoInputControllerProvider.notifier)
        .setProcessingConsent(false);
    await _settle(tester);
    _expectForgotten(container);
    expect(find.byType(MeasuringScreen), findsNothing);
    expect(find.byType(SwitchListTile), findsOneWidget);

    world.api.gates.remove('next');
    gate.complete();
    await _settle(tester);
    _expectForgotten(container);
    world.expectAllClosed();
  });

  testWidgets('consent withdrawn while the finished trial still slides away '
      'leaves the video input open', (tester) async {
    final world = _World();
    await _enter(tester, world);
    await _bothVideos(tester);
    final container = _container(tester);
    await tester.tap(find.text(_texts.done));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.byType(TrialResultScreen), findsOneWidget);
    container
        .read(videoInputControllerProvider.notifier)
        .setProcessingConsent(false);
    await _settle(tester);
    _expectForgotten(container);
    expect(find.byType(TrialResultScreen), findsNothing);
    expect(find.byType(SwitchListTile), findsOneWidget);
    world.expectAllClosed();
  });

  testWidgets('the still of a chosen person holds his head', (tester) async {
    final world = _World();
    await _enter(tester, world);
    world.api.gates['next'] = Completer<void>();
    await _bothVideos(tester);
    final container = _container(tester);
    for (final role in VideoRole.values) {
      final box = container.read(trialFlowProvider).answersOf(role).still!.box;
      final image = find
          .descendant(
            of: find.byType(MeasuringScreen),
            matching: find.byType(Image),
          )
          .at(role.index);
      final whole = tester.getRect(image);
      final window = tester.getRect(
        find.ancestor(of: image, matching: find.byType(ClipRect)).first,
      );
      // Where the window starts, in heights of the picture: above the eyes by an eighth of
      // the box, or at the top of the picture.
      expect(
        (window.top - whole.top) / whole.height,
        lessThanOrEqualTo(
          math.max(0, box.top - (box.bottom - box.top) / 8) + 0.001,
        ),
      );
    }
  });

  testWidgets('cancel while measuring returns to the choices, and it can be '
      'measured again', (tester) async {
    final world = _World();
    await _enter(tester, world);
    final gate = world.api.gates['next'] = Completer<void>();
    await _bothVideos(tester);
    final measuring = _screen<MeasuringScreen>(tester);
    expect(measuring.own!.still, isNotNull);
    expect(measuring.reference!.still, isNotNull);
    await _tap(tester, find.text(_texts.cancel));
    _expectContact(tester, _reference);
    world.api.gates.remove('next');
    gate.complete();
    await _settle(tester);
    _expectContact(tester, _reference);
    await _moment(tester);
    _screen<TrialResultScreen>(tester);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('in the background while choosing, the reader is closed; back '
      'on screen the same frame is there', (tester) async {
    final world = _World();
    await _enter(tester, world);
    _screen<ChoosePersonScreen>(tester).onFrameChanged(7);
    await _settle(tester);
    expect(world.openSessions, 1);
    await _hide(tester);
    expect(world.openSessions, 0);
    await _resume(tester);
    expect(world.openSessions, 1);
    expect(_screen<ChoosePersonScreen>(tester).selected, 7);
    await _person(tester);
    await _hide(tester);
    expect(world.openSessions, 0);
    await _resume(tester);
    _expectContact(tester, _personal);
    await _back(tester);
    await _back(tester);
    world.expectAllClosed();
  });

  testWidgets('in the background while measuring, it stops and can be measured '
      'again', (tester) async {
    final world = _World();
    await _enter(tester, world);
    final gate = world.api.gates['next'] = Completer<void>();
    await _bothVideos(tester);
    _screen<MeasuringScreen>(tester);
    await _hide(tester);
    world.api.gates.remove('next');
    gate.complete();
    await _resume(tester);
    _screen<MeasuringStoppedScreen>(tester);
    await _tap(tester, find.text(_texts.measureAgain));
    _screen<TrialResultScreen>(tester);
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('back goes one step at a time, from the result out to the video '
      'input', (tester) async {
    final world = _World();
    await _enter(tester, world);
    await _bothVideos(tester);
    _screen<TrialResultScreen>(tester);
    await _back(tester);
    _expectContact(tester, _reference);
    await _back(tester);
    _expectChoose(tester, _reference);
    await _back(tester);
    _expectContact(tester, _personal);
    await tester.tap(find.byType(BackButton));
    await _settle(tester);
    _expectChoose(tester, _personal);
    await _back(tester);
    expect(find.text('Videos ready'), findsOneWidget);
    world.expectAllClosed();
  });

  testWidgets('back from choosing again returns to what asked for it', (
    tester,
  ) async {
    final world = _World();
    await _enter(tester, world);
    await _bothVideos(tester);
    final before = _container(tester).read(analysisTrialProvider).result;
    _screen<TrialResultScreen>(tester).onChooseAgain(_reference);
    await _settle(tester);
    _expectChoose(tester, _reference);
    await _back(tester);
    _screen<TrialResultScreen>(tester);
    // The same person confirmed again changes nothing and measures nothing.
    _screen<TrialResultScreen>(tester).onChooseAgain(_reference);
    await _settle(tester);
    final followed = world.api.calls('startFollowing').length;
    await _person(tester);
    _screen<TrialResultScreen>(tester);
    expect(world.api.calls('startFollowing'), hasLength(followed));
    expect(
      _container(tester).read(analysisTrialProvider).result.reference,
      same(before.reference),
    );
    await _done(tester);
    world.expectAllClosed();
  });

  testWidgets('an answer that comes after its step was left changes nothing', (
    tester,
  ) async {
    final world = _World();
    await _reachReady(tester, world);
    final gate = world.api.gates['showFrame'] = Completer<void>();
    await _tap(tester, _entry);
    _screen<OpeningVideoScreen>(tester);
    await _back(tester);
    expect(find.text('Videos ready'), findsOneWidget);
    world.api.gates.remove('showFrame');
    gate.complete();
    await _settle(tester);
    expect(find.text('Videos ready'), findsOneWidget);
    expect(find.byType(ChoosePersonScreen), findsNothing);
    world.expectAllClosed();
  });

  testWidgets('leaving the video input clears the trial', (tester) async {
    final world = _World();
    await _enter(tester, world);
    await _bothVideos(tester);
    final container = _container(tester);
    await _done(tester);
    // Step by step out of the video input.
    while (find
        .byKey(const ValueKey('analyze-compare-idol'))
        .evaluate()
        .isEmpty) {
      await _back(tester);
    }
    final trial = container.read(analysisTrialProvider);
    expect(trial.personal, isNull);
    expect(trial.reference, isNull);
    expect(trial.dominantFoot, isNull);
    world.expectAllClosed();
  });

  testWidgets('a frame that has left the screen is not kept in the image '
      'cache', (tester) async {
    final world = _World();
    await _enter(tester, world);
    final cache = PaintingBinding.instance.imageCache;
    ImageProvider shown() => tester
        .widget<Image>(
          find.descendant(
            of: find.byType(ChoosePersonScreen),
            matching: find.byType(Image),
          ),
        )
        .image;
    final first = shown();
    expect(cache.containsKey(first), isTrue);
    _screen<ChoosePersonScreen>(tester).onFrameChanged(7);
    await _settle(tester);
    final second = shown();
    expect(second, isNot(first));
    expect(cache.containsKey(first), isFalse);
    // The stills of the chosen people, shown while measuring, leave with that screen.
    final gate = world.api.gates['next'] = Completer<void>();
    await _bothVideos(tester);
    final stills = [
      for (final image in tester.widgetList<Image>(
        find.descendant(
          of: find.byType(MeasuringScreen),
          matching: find.byType(Image),
        ),
      ))
        image.image,
    ];
    expect(stills, hasLength(2));
    await _tap(tester, find.text(_texts.cancel));
    world.api.gates.remove('next');
    gate.complete();
    await _settle(tester);
    for (final still in stills) {
      expect(cache.containsKey(still), isFalse);
    }
    final last = tester
        .widget<Image>(
          find.descendant(
            of: find.byType(ContactMomentScreen),
            matching: find.byType(Image),
          ),
        )
        .image;
    expect(cache.containsKey(second), isFalse);
    for (var i = 0; i < 4; i++) {
      await _back(tester);
    }
    expect(find.text('Videos ready'), findsOneWidget);
    expect(cache.containsKey(last), isFalse);
    world.expectAllClosed();
  });

  testWidgets('without the flag there is no button, no route and no session', (
    tester,
  ) async {
    final world = _World(trial: false);
    await _reachReady(tester, world);
    expect(_entry, findsNothing);
    expect(find.text(_texts.trialEntryNote), findsNothing);
    // The panel reads as it did before there was a trial.
    expect(find.textContaining('Analysis is not available'), findsOneWidget);
    tester.element(find.text('Videos ready')).go(_trialPath);
    await _settle(tester);
    expect(find.text('Page not found'), findsOneWidget);
    expect(world.api.log, isEmpty);
  });

  for (final (locale, note, ready) in [
    (
      const Locale('en'),
      'This is a trial. ARTY finds the points of the body in both videos on '
          'this phone. Nothing is sent. ARTY forgets them when you leave the '
          'videos.',
      'Both clips are checked and prepared on this phone. Nothing was '
          'uploaded.',
    ),
    (
      const Locale('vi'),
      'Đây là bản thử. ARTY tìm các điểm trên cơ thể trong cả hai video ngay '
          'trên điện thoại này. Không có gì được gửi đi. ARTY quên các điểm '
          'này khi bạn rời phần video.',
      'Cả hai clip đã được kiểm tra và chuẩn bị trên điện thoại này. Không có '
          'gì được tải lên.',
    ),
  ]) {
    testWidgets('the ready panel says what the trial does and does not say '
        'that there is no analysis, $locale', (tester) async {
      final world = _World();
      await _reachReady(tester, world);
      tester.platformDispatcher.localesTestValue = [locale];
      addTearDown(tester.platformDispatcher.clearLocalesTestValue);
      await _settle(tester);
      expect(find.text(note), findsOneWidget);
      expect(find.text(ready), findsOneWidget);
      expect(find.textContaining('Analysis is not available'), findsNothing);
      expect(find.textContaining('chưa có bước phân tích'), findsNothing);
    });
  }

  testWidgets('the address of the trial without two videos leads to the video '
      'input', (tester) async {
    final world = _World();
    await pumpArty(tester, overrides: world.overrides);
    tester.element(find.byType(Scaffold).first).go(_trialPath);
    await _settle(tester);
    expect(find.text('Choose video'), findsWidgets);
    expect(world.api.log, isEmpty);
  });

  /// The trial's route asked for by its address, with two videos behind it that are not
  /// prepared: nothing is opened and nothing is taken.
  Future<void> expectRefused(WidgetTester tester, _World world) async {
    final container = _container(tester);
    final input = container.read(videoInputControllerProvider);
    expect(input.personal.clip?.media, isNotNull);
    expect(input.reference.clip?.media, isNotNull);
    tester.element(find.byType(Scaffold).first).go(_trialPath);
    await _settle(tester);
    expect(world.api.log, isEmpty);
    expect(find.byType(ChoosePersonScreen), findsNothing);
    expect(find.byType(OpeningVideoScreen), findsNothing);
    expect(find.byType(VideoInputScreen), findsOneWidget);
    _expectForgotten(container);
  }

  for (final (lacking, undo)
      in <
        (
          String,
          Future<void> Function(WidgetTester, _World, VideoInputController),
        )
      >[
        (
          'the consent',
          (tester, world, input) async {
            input.setProcessingConsent(false);
          },
        ),
        (
          'the preparing',
          (tester, world, input) async {
            input.setDominantFoot(DominantFoot.left);
          },
        ),
        (
          'the choice about a replacement that failed',
          (tester, world, input) async {
            world.pickFails = true;
            await input.pick(_personal, rightsAcknowledged: true);
          },
        ),
      ]) {
    testWidgets('the address of the trial without $lacking opens no session', (
      tester,
    ) async {
      final world = _World();
      await _reachReady(tester, world);
      final input = _container(tester)
          .read(videoInputControllerProvider.notifier);
      await undo(tester, world, input);
      await _settle(tester);
      await expectRefused(tester, world);
    });
  }

  testWidgets('the address of the trial with a video whose role and rights are '
      'not confirmed opens no session', (tester) async {
    final world = _World(
      lost: const Picked(
        LocalMediaRef(path: '/cache/lost.mp4', ownedByArty: true),
      ),
    );
    await pumpArty(tester, overrides: world.overrides);
    await openVideoInput(tester);
    await _settle(tester);
    final input = _container(tester)
        .read(videoInputControllerProvider.notifier);
    await input.pick(_reference, rightsAcknowledged: true);
    input.setProcessingConsent(true);
    await _settle(tester);
    await expectRefused(tester, world);
  });

  for (final (size, scale, locale) in [
    (const Size(320, 568), 1.0, const Locale('en')),
    (const Size(320, 568), 2.0, const Locale('vi')),
    (const Size(390, 844), 1.0, const Locale('vi')),
    (const Size(390, 844), 2.0, const Locale('en')),
    (const Size(844, 390), 2.0, const Locale('vi')),
    (const Size(820, 1180), 1.0, const Locale('en')),
  ]) {
    testWidgets('every step fits at ${size.width.toInt()}x'
        '${size.height.toInt()}, text $scale, $locale', (tester) async {
      final world = _World();
      final texts = proposedPersonSelectionTexts(locale);
      await _reachReady(tester, world);
      tester.view.physicalSize = size * 3;
      tester.platformDispatcher.textScaleFactorTestValue = scale;
      tester.platformDispatcher.localesTestValue = [locale];
      await _settle(tester);
      Future<void> tapText(String text) => _tap(tester, find.text(text));
      Future<void> choose() async {
        await tapText(texts.followOne);
      }

      world.api.goneFrom = 20;
      await tapText(texts.trialEntryAction);
      final gate = world.api.gates['next'] = Completer<void>();
      for (var i = 0; i < 2; i++) {
        await choose();
        await tapText(texts.thisMoment);
      }
      _screen<MeasuringScreen>(tester);
      await _hide(tester);
      world.api.gates.remove('next');
      gate.complete();
      await _resume(tester);
      _screen<MeasuringStoppedScreen>(tester);
      await tapText(texts.measureAgain);
      _screen<LostTrackScreen>(tester);
      world.api.goneFrom = 0;
      await tapText(texts.useMeasured);
      _screen<LostTrackScreen>(tester);
      await tapText(texts.chooseAgain);
      await choose();
      _screen<NobodyScreen>(tester);
      world.api.goneFrom = null;
      world.api.badPaths.add('/cache/reference_1.mp4');
      await tapText(texts.chooseAgain);
      await choose();
      _screen<UnreadableVideoScreen>(tester);
      world.api.badPaths.clear();
      await tapText(texts.retry);
      _screen<TrialResultScreen>(tester);
      expect(tester.takeException(), isNull);
      await tapText(texts.done);
      world.expectAllClosed();
    });
  }
}
