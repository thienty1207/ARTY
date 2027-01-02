/// SPEC-003 / ADR-033: the trial's whole way through the real app on Android, with real videos and
/// the real model. Faked: only the system picker.
///
/// Debug APK with `-Party.poseTrial=true` and `--dart-define=ARTY_POSE_TRIAL=true`, run by
/// `tests/e2e/pose_trial_android.py function`, which copies the rendered clips (no real person, so
/// pictures may be taken) and brings the app to the background when this test asks for it.
///
/// `pose_trial_android.py pair` runs the case of that name alone, from a profile APK: how long the
/// user waits for two videos.
library;

import 'package:arty/core/pose_trial.dart';
import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/application/person_selection_controller.dart';
import 'package:arty/features/person_selection/application/trial_flow_controller.dart';
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_stopped_screen.dart';
import 'package:arty/features/person_selection/presentation/nobody_screen.dart';
import 'package:arty/features/person_selection/presentation/trial_flow_screen.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pose_trial_support.dart';

const _own = 'rendered_run_a.mp4';
const _idol = 'rendered_run_b.mp4';
const _far = 'rendered_run_far.mp4';

/// The one model the trial follows with (`kTrialPoseVariant`), as the registry names it.
const _variant = 'full';

late TrialInput input;
final _cases = <String, Object?>{};

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  setUpAll(() async => input = await TrialInput.load());

  /// A case is in the report as passed only when its whole body ran to the end.
  void trialCase(
    String name,
    Future<Map<String, Object?>> Function(
      WidgetTester tester,
      Future<void> Function(String) shot,
    )
    body,
  ) {
    testWidgets(name, timeout: const Timeout(Duration(minutes: 90)), (
      tester,
    ) async {
      final asked = input.config['cases'] as List?;
      final pair = name.startsWith('pair:');
      if (asked == null ? pair : !asked.contains(name.split(':').first)) {
        return markTestSkipped('not one of the cases asked for');
      }
      expect(isPoseTrial, isTrue, reason: 'APK built without the trial');
      expect(
        pair ? kProfileMode : kDebugMode,
        isTrue,
        reason: 'the wrong build for this case',
      );
      var surface = false;
      Future<void> shot(String picture) async {
        // Once per test: the binding gives the surface back when the test ends.
        if (!surface) {
          await binding.convertFlutterSurfaceToImage();
          surface = true;
        }
        await tester.pump(const Duration(milliseconds: 300));
        await binding.takeScreenshot('p18-${name.split(':').first}-$picture');
      }

      final clock = Stopwatch()..start();
      final facts = await body(tester, shot);
      _cases[name.split(':').first] = {
        'passed': true,
        'seconds': clock.elapsed.inSeconds,
        ...facts,
      };
      input.write({
        'test': pair ? 'pair' : 'function',
        'build_mode': kDebugMode ? 'debug' : 'profile',
        'device': input.config['device'],
        'app_commit': const String.fromEnvironment('ARTY_COMMIT'),
        'subset': input.config['subset'],
        'cases': _cases,
      });
    });
  }

  Map<String, Object?> sessions(CountingApi api) => {
    'sessions_opened': api.opened.length,
    'sessions_closed': api.closed.length,
  };

  /// Home to the choose step of the trial.
  Future<(CountingApi, RolePicker)> toTrial(
    WidgetTester tester, {
    String own = _own,
    String idol = _idol,
  }) async {
    final (api, picker) = await launchApp(tester);
    await addVideos(
      tester,
      picker,
      personal: input.clip(own),
      reference: input.clip(idol),
    );
    await driveToReady(tester);
    await openTrial(tester);
    return (api, picker);
  }

  AnalysisTrialState trialOf(WidgetTester tester) =>
      containerOf(tester).read(analysisTrialProvider);

  // First, and before any picture: a surface turned into an image may not survive a real pause.
  trialCase('pause: the app leaves the screen while measuring', (
    tester,
    shot,
  ) async {
    final seen = <AppLifecycleState>[];
    final listener = AppLifecycleListener(onStateChange: seen.add);
    addTearDown(listener.dispose);
    final (api, _) = await toTrial(tester);
    await answerBoth(tester);
    await pumpUntil(
      tester,
      () => (trialOf(tester).personal?.progress?.$1 ?? 0) > 0,
      'a first measured frame',
      limit: measureLimit,
    );
    // The runner reads this, presses Home and brings the app back. No frame is drawn while the
    // app is away, so nothing is pumped until it is back.
    // ignore: avoid_print
    print('ARTY_TRIAL_PAUSE ${DateTime.now().microsecondsSinceEpoch}');
    final end = DateTime.now().add(const Duration(minutes: 3));
    while (!(seen.contains(AppLifecycleState.hidden) &&
        seen.last == AppLifecycleState.resumed)) {
      if (DateTime.now().isAfter(end)) {
        fail('the app was not hidden and resumed; states seen: $seen');
      }
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
    await pumpUntil(
      tester,
      () => shows(find.byType(MeasuringStoppedScreen)),
      'the stopped screen after resume',
    );
    expect(trialOf(tester).isRunning, isFalse);
    await expectNoSessionLeft(tester, api);
    await shot('stopped');
    await tap(tester, find.text(texts.measureAgain));
    final outcome = await waitForOutcome(tester);
    expect(outcome, isA<TrialFinished>(), reason: textsOnScreen());
    _expectFrames(outcome as TrialFinished, _own, _idol);
    await expectNoSessionLeft(tester, api);
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    return {
      ...sessions(api),
      'states': [for (final s in seen) s.name],
    };
  });

  trialCase('main: from Home to the result', (tester, shot) async {
    final (api, picker) = await launchApp(tester);
    await shot('home');
    await addVideos(
      tester,
      picker,
      personal: input.clip(_own),
      reference: input.clip(_idol),
    );
    await shot('videos-added');
    await driveToReady(tester);
    await tester.ensureVisible(find.byType(TrialEntry));
    await shot('ready-with-entry');
    await openTrial(tester);
    await pumpUntil(tester, () {
      if (!shows(chooseScreen(VideoRole.personal))) return false;
      final reading = containerOf(tester)
          .read(personSelectionControllerProvider);
      return !reading.loading && reading.shown != null;
    }, 'the first frame of the first choose step');
    // The probe of "no session left" can tell an open session: a reader is open now.
    expect(await nativeHolds(api.opened.last), isTrue);
    await answerBoth(tester, shot: shot);
    await pumpUntil(
      tester,
      () => shows(find.byType(MeasuringScreen)),
      'measuring',
    );
    await shot('measuring');
    final outcome = await waitForOutcome(tester);
    expect(outcome, isA<TrialFinished>(), reason: textsOnScreen());
    await pumpUntil(
      tester,
      () => shows(find.byType(TrialResultScreen)),
      'the result screen',
    );
    await shot('result-light');
    final result = (outcome as TrialFinished).result;
    _expectFrames(outcome, _own, _idol);

    final shown = <String, Object?>{};
    for (final (role, name, measured) in [
      (VideoRole.personal, _own, result.personal!),
      (VideoRole.reference, _idol, result.reference!),
    ]) {
      final model = measured.sequence.toJson()['model']! as Map;
      expect(model['variant'], _variant);
      final expected = (input.config['models'] as Map)[_variant] as Map;
      expect(model['model_id'], expected['model_id']);
      expect(model['version'], expected['version']);
      expect(model['sha256'], expected['sha256']);
      shown[role.name] = await _expectHonestCard(
        tester,
        role,
        input.framesOf(name),
      );
      // The screen names the model.
      final card = _card(role);
      // The user's mark is at 0.00 s, on somebody running, and the reference has none: no leg, no
      // angle, and the reason of each.
      Finder onCard(Finder finder) =>
          find.descendant(of: card, matching: finder);
      expect(onCard(find.text(texts.kickingLegUnknown)), findsOneWidget);
      expect(onCard(find.textContaining('°')), findsNothing);
      expect(
        (shown[role.name]! as Map<String, String>)['angles'],
        role == VideoRole.reference
            ? texts.notMeasuredBecause(MissingReason.notMarked)
            : isNot(texts.notMeasuredBecause(MissingReason.notMarked)),
      );
      await tap(
        tester,
        find.descendant(of: card, matching: find.text(texts.details)),
      );
      expect(
        find.descendant(
          of: card,
          matching: find.text(
            texts.poseModel(
              '${expected['model_id']} $_variant ${expected['version']}',
            ),
          ),
        ),
        findsOneWidget,
      );
      await tester.ensureVisible(card);
      await shot('result-${role.name}-details');
    }
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
    // The colours change over several frames, those of the buttons after those of the page.
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    await shot('result-dark');
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.light;
    await tester.pump(const Duration(milliseconds: 800));

    await expectNoSessionLeft(tester, api);
    await tap(tester, find.widgetWithText(FilledButton, texts.done));
    await pumpUntil(
      tester,
      () => !shows(find.byType(TrialFlowScreen)),
      'the trial left',
    );
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    return {...sessions(api), 'screen': shown};
  });

  // No picture: it would be taken while the clock runs.
  trialCase('pair: from the last answer to the result of two videos', (
    tester,
    _,
  ) async {
    final [own, idol] = (input.config['pair'] as List).cast<String>();
    final (api, _) = await toTrial(tester, own: own, idol: idol);
    // From the tap itself: the steps of [answerBoth] wait a little after each one.
    final waited = Stopwatch();
    final listening = containerOf(tester)
        .listen(analysisTrialProvider, (_, now) {
          if (now.isRunning) waited.start();
        });
    await answerBoth(tester);
    listening.close();
    final drawn = await drawAsAsked(
      tester,
      () => trialOutcomeOf(trialOf(tester)) is! TrialMeasuring,
      'the measuring of two videos',
    );
    while (!shows(find.byType(TrialResultScreen)) &&
        tester.binding.hasScheduledFrame) {
      await tester.pump();
    }
    waited.stop();
    final outcome = await waitForOutcome(tester);
    expect(outcome, isA<TrialFinished>(), reason: textsOnScreen());
    expect(shows(find.byType(TrialResultScreen)), isTrue);
    _expectFrames(outcome as TrialFinished, own, idol);
    await expectNoSessionLeft(tester, api);
    return {
      ...sessions(api),
      'personal': own,
      'reference': idol,
      'answer_to_result_ms': waited.elapsedMilliseconds,
      'frames_drawn_while_measuring': drawn,
    };
  });

  trialCase('back: one step back at each step', (tester, shot) async {
    final (api, _) = await toTrial(tester);
    const personal = VideoRole.personal;
    const reference = VideoRole.reference;
    expect(await choosePerson(tester, personal), isTrue);
    await pumpUntil(tester, () => shows(contactScreen(personal)), 'contact');
    await systemBack(tester);
    await pumpUntil(tester, () => shows(chooseScreen(personal)), 'choose');
    // From the first step Back leaves the trial; entering again starts where it was.
    await systemBack(tester);
    await pumpUntil(
      tester,
      () => !shows(find.byType(TrialFlowScreen)),
      'the trial left',
    );
    await expectNoSessionLeft(tester, api);
    await openTrial(tester);
    expect(await choosePerson(tester, personal), isTrue);
    await markContact(tester, personal);
    await pumpUntil(tester, () => shows(chooseScreen(reference)), 'idol');
    await systemBack(tester);
    await pumpUntil(tester, () => shows(contactScreen(personal)), 'back');
    await markContact(tester, personal);
    expect(await choosePerson(tester, reference), isTrue);
    await pumpUntil(tester, () => shows(contactScreen(reference)), 'contact');
    await systemBack(tester);
    expect(await choosePerson(tester, reference), isTrue);
    await markContact(tester, reference);
    await pumpUntil(tester, () => shows(find.byType(MeasuringScreen)), 'run');
    await systemBack(tester);
    await pumpUntil(
      tester,
      () => shows(contactScreen(reference)),
      'back from measuring',
    );
    expect(trialOf(tester).isRunning, isFalse);
    expect(trialOf(tester).personal!.measurement, isNull);
    await shot('back-from-measuring');
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    return sessions(api);
  });

  trialCase('cancel: cancel while measuring, then measure again', (
    tester,
    shot,
  ) async {
    final (api, _) = await toTrial(tester);
    await answerBoth(tester);
    await pumpUntil(
      tester,
      () => (trialOf(tester).personal?.progress?.$1 ?? 0) > 0,
      'a first measured frame',
      limit: measureLimit,
    );
    // While measuring, the newest session is the measuring's own: the choose step closed its.
    final measuring = api.opened.last;
    final clock = Stopwatch()..start();
    await tap(tester, find.widgetWithText(OutlinedButton, texts.cancel));
    await pumpUntil(
      tester,
      () => api.closed.contains(measuring),
      'the measuring session closed',
    );
    final toClosed = clock.elapsedMilliseconds;
    expect(await nativeHolds(measuring), isFalse);
    expect(trialOf(tester).isRunning, isFalse);
    expect(trialOf(tester).personal!.measurement, isNull);
    await shot('after-cancel');
    await markContact(tester, VideoRole.reference, cantTell: true);
    final outcome = await waitForOutcome(tester);
    expect(outcome, isA<TrialFinished>(), reason: textsOnScreen());
    _expectFrames(outcome as TrialFinished, _own, _idol);
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    return {...sessions(api), 'cancel_to_closed_ms_about': toClosed};
  });

  // SPEC-002 (consent row): replacing a clip withdraws the consent and erases what was measured,
  // of both videos.
  trialCase('unreadable: replacing one video keeps only the other video', (
    tester,
    shot,
  ) async {
    final damaged = input.clip('work_reference.mp4');
    input.clip(_idol).copySync(damaged.path);
    final (api, picker) = await launchApp(tester);
    await addVideos(
      tester,
      picker,
      personal: input.clip(_own),
      reference: damaged,
    );
    await driveToReady(tester);
    await openTrial(tester);
    await answerBoth(tester);
    // Measuring has started with the personal video; the other is cut short before its turn.
    final bytes = damaged.readAsBytesSync();
    damaged.writeAsBytesSync(bytes.sublist(0, 4096), flush: true);
    final first = await waitForOutcome(tester);
    expect(first, isA<TrialUnreadable>(), reason: textsOnScreen());
    expect((first as TrialUnreadable).role, VideoRole.reference);
    expect(trialOf(tester).personal!.phase, TrialPhase.done);
    await pumpUntil(
      tester,
      () => shows(find.byType(UnreadableVideoScreen)),
      'the unreadable screen',
    );
    await shot('unreadable');
    await expectNoSessionLeft(tester, api);

    final kept = inputOf(tester).slot(VideoRole.personal).clip!;
    final replaced = inputOf(tester).slot(VideoRole.reference).clip!.id;
    picker.files[VideoRole.reference] = input.clip(_idol);
    await tap(tester, find.text(texts.replaceVideo));
    await pumpUntil(
      tester,
      () => !shows(find.byType(TrialFlowScreen)),
      'back at the video input',
    );
    if (!shows(find.byIcon(Icons.swap_horiz))) await systemBack(tester);
    await tap(tester, find.byIcon(Icons.swap_horiz).last);
    await acknowledgeRights(tester);
    await pumpUntil(tester, () {
      final slot = inputOf(tester).slot(VideoRole.reference);
      return slot.clip != null && slot.clip!.id != replaced && !slot.busy;
    }, 'the new video');

    // The other VIDEO stays: its file, rights and answers.
    final still = inputOf(tester).slot(VideoRole.personal).clip!;
    expect(still.id, kept.id);
    expect(still.media!.path, kept.media!.path);
    expect(still.rightsAcknowledgedAt, kept.rightsAcknowledgedAt);
    expect(still.answers.complete, isTrue);

    // Its choice of person and its result do not. Collected, so that the rest still runs.
    final broken = <String>[..._leftOfTrial(tester, 'after the replacement')];
    final opens = api.opensOf(input.clip(_own));
    expect(await driveToReady(tester), 1, reason: 'a new consent');
    await shot('ready-again');
    await openTrial(tester);
    await pumpUntil(
      tester,
      () =>
          shows(find.byType(ChoosePersonScreen)) ||
          shows(find.byType(TrialResultScreen)),
      'the trial after the replacement',
    );
    await shot('after-replacement');
    if (shows(chooseScreen(VideoRole.personal))) {
      await answerBoth(tester);
    } else {
      broken.add('the trial did not ask for the person of the personal video');
    }
    final second = await waitForOutcome(tester);
    expect(second, isA<TrialFinished>(), reason: textsOnScreen());
    _expectFrames(second as TrialFinished, _own, _idol);
    if (api.opensOf(input.clip(_own)) == opens) {
      broken.add('the personal video was not read or measured again');
    }
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    expect(broken, isEmpty, reason: 'SPEC-002, consent bound to the pair');
    return sessions(api);
  });

  // SPEC-002, the same row.
  trialCase('consent: unticking it leaves nothing of the trial', (
    tester,
    shot,
  ) async {
    final (api, _) = await toTrial(tester);
    await answerBoth(tester);
    expect(await waitForOutcome(tester), isA<TrialFinished>());
    await tap(tester, find.widgetWithText(FilledButton, texts.done));
    await pumpUntil(
      tester,
      () => !shows(find.byType(TrialFlowScreen)),
      'the video input',
    );
    final consent = find.byType(SwitchListTile);
    await tap(tester, consent);
    expect(tester.widget<SwitchListTile>(consent).value, isFalse);
    expect(find.byType(TrialEntry), findsNothing);
    await shot('consent-off');
    final broken = <String>[..._leftOfTrial(tester, 'with no consent')];
    await driveToReady(tester);
    await openTrial(tester);
    await pumpUntil(
      tester,
      () =>
          shows(find.byType(ChoosePersonScreen)) ||
          shows(find.byType(TrialResultScreen)),
      'the trial after consenting again',
    );
    await shot('consent-again');
    if (!shows(chooseScreen(VideoRole.personal))) {
      broken.add('after consenting again the trial starts with old data');
    }
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    expect(broken, isEmpty, reason: 'SPEC-002, consent bound to the pair');
    return sessions(api);
  });

  trialCase('far: the far runner ends in an honest state', (
    tester,
    shot,
  ) async {
    final (api, _) = await toTrial(tester, own: _far);
    String state;
    if (!await choosePerson(tester, VideoRole.personal, shot: shot)) {
      // Nobody to choose: no way on, and a tap says that nobody was found.
      final button = find.widgetWithText(FilledButton, texts.follow);
      expect(tester.widget<FilledButton>(button).onPressed, isNull);
      await tap(tester, find.byKey(const Key('person-frame')));
      expect(find.text(texts.nobodyHint), findsOneWidget);
      await shot('nobody-to-choose');
      state = 'nobody_at_the_choose_step';
    } else {
      await markContact(tester, VideoRole.personal, shot: shot);
      expect(await choosePerson(tester, VideoRole.reference), isTrue);
      await markContact(tester, VideoRole.reference, cantTell: true);
      final outcome = await waitForOutcome(tester);
      await shot('end');
      switch (outcome) {
        case TrialFinished():
          state = 'finished';
          _expectFrames(outcome, _far, _idol);
          await _expectHonestCard(
            tester,
            VideoRole.personal,
            input.framesOf(_far),
          );
        case TrialLost(:final role):
          state = 'lost_${role.name}';
          expect(find.byType(LostTrackScreen), findsOneWidget);
          await tap(tester, find.text(texts.useMeasured));
          final partial = await waitForOutcome(tester);
          expect(partial, isA<TrialFinished>(), reason: textsOnScreen());
          final measured = (partial as TrialFinished).result;
          expect(
            (role == VideoRole.personal
                    ? measured.personal
                    : measured.reference)!
                .isPartial,
            isTrue,
          );
          expect(find.text(texts.partlyMeasured), findsOneWidget);
          await shot('partly');
        case TrialNobody(:final role):
          state = 'nobody_${role.name}';
          expect(find.byType(NobodyScreen), findsOneWidget);
        case TrialUnreadable(:final role, :final reason):
          state = 'unreadable_${role.name}_${reason.name}';
          expect(find.byType(UnreadableVideoScreen), findsOneWidget);
        case TrialMeasuring() || TrialStopped():
          fail('not an end: ${textsOnScreen()}');
      }
    }
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    return {...sessions(api), 'ended': state};
  });

  trialCase('twice: two analyses without a restart', (tester, shot) async {
    final (api, picker) = await toTrial(tester);
    await answerBoth(tester);
    final first = await waitForOutcome(tester);
    expect(first, isA<TrialFinished>(), reason: textsOnScreen());
    _expectFrames(first as TrialFinished, _own, _idol);
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    // The other way round, so that a result left over from the first run would be seen.
    await addVideos(
      tester,
      picker,
      personal: input.clip(_idol),
      reference: input.clip(_own),
    );
    await driveToReady(tester);
    await openTrial(tester);
    await answerBoth(tester);
    final second = await waitForOutcome(tester);
    expect(second, isA<TrialFinished>(), reason: textsOnScreen());
    _expectFrames(second as TrialFinished, _idol, _own);
    expect(second.result.personal, isNot(same(first.result.personal)));
    await leaveFlow(tester);
    await expectNoSessionLeft(tester, api);
    return sessions(api);
  });
}

/// What the trial still holds of choices, still pictures and results.
List<String> _leftOfTrial(WidgetTester tester, String when) {
  final trial = containerOf(tester).read(analysisTrialProvider);
  final flow = containerOf(tester).read(trialFlowProvider);
  return [
    for (final role in VideoRole.values) ...[
      if (trial.clip(role)?.choices.isNotEmpty ?? false)
        '$when: the choice of the ${role.name} video is still there',
      if (trial.clip(role)?.measurement != null)
        '$when: the result of the ${role.name} video is still there',
      if (flow.answersOf(role).still != null)
        '$when: the still of the ${role.name} person is still there',
    ],
  ];
}

void _expectFrames(TrialFinished finished, String own, String idol) {
  expect(
    finished.result.personal!.sequence.frames,
    hasLength(input.framesOf(own)),
  );
  expect(
    finished.result.reference!.sequence.frames,
    hasLength(input.framesOf(idol)),
  );
}

Finder _card(VideoRole role) => find.descendant(
  of: find.byType(TrialResultScreen),
  matching: find.byKey(ValueKey(role)),
);

/// Every value of a card is a number with its unit, or says that it is missing and why.
Future<Map<String, String>> _expectHonestCard(
  WidgetTester tester,
  VideoRole role,
  int frames,
) async {
  final card = _card(role);
  expect(card, findsOneWidget);
  final all = [
    for (final e
        in find.descendant(of: card, matching: find.byType(Text)).evaluate())
      (e.widget as Text).data ?? '',
  ];
  String? valueOf(String name) {
    final reading = find.descendant(
      of: card,
      matching: find.byWidgetPredicate(
        (w) => w is Semantics && w.properties.label == name,
      ),
    );
    if (!shows(reading)) return null;
    return [
      for (final e
          in find
              .descendant(of: reading, matching: find.byType(Text))
              .evaluate())
        (e.widget as Text).data!,
    ].where((t) => t != name).single;
  }

  final shown = <String, String>{};
  const notMeasured = r'Không đo được\. \S.*';
  const lean =
      r'0°, thẳng đứng trên ảnh|Nghiêng [1-9]\d*° sang (trái|phải) ảnh';
  final angles = [
    (texts.kneeName, r'\d{1,3}°'),
    (texts.hipName, r'\d{1,3}°'),
    (texts.trunkName, lean),
  ];
  if (angles.every((angle) => valueOf(angle.$1) == null)) {
    // All three missing for one reason are said once.
    shown['angles'] = all.singleWhere(RegExp('^$notMeasured\$').hasMatch);
  } else {
    for (final (name, number) in angles) {
      final value = valueOf(name);
      expect(
        value,
        matches(RegExp('^(?:$number|$notMeasured)\$')),
        reason: name,
      );
      shown[name] = value!;
    }
  }

  const notFound = r'^Không tìm được\. \S.*';
  const span = r'^\d+([.,]\d+)? giây đến \d+([.,]\d+)? giây$';
  final phases = [
    for (final name in ['Chạy đà', 'Chuẩn bị', 'Vung chân', 'Kết thúc'])
      valueOf(name),
  ].nonNulls.toList();
  if (phases.isEmpty) {
    // All four missing for one reason are said once.
    expect(all.where(RegExp(notFound).hasMatch), hasLength(1));
  } else {
    expect(phases, hasLength(4));
    for (final value in phases) {
      expect(value, matches(RegExp('$span|$notFound')));
    }
  }
  shown['phases'] = phases.isEmpty ? 'one reason' : phases.join(' / ');

  final seen = RegExp(
    r'^Thấy người trong (\d+)% số khung hình \((\d+)/(\d+)\)$',
  );
  final line = all.singleWhere(seen.hasMatch);
  final match = seen.firstMatch(line)!;
  final (percent, found, of) = (
    int.parse(match[1]!),
    int.parse(match[2]!),
    int.parse(match[3]!),
  );
  expect(of, frames, reason: 'frames of the file');
  expect(found, inInclusiveRange(0, of));
  expect(percent, found * 100 ~/ of);
  shown['frames'] = line;
  return shown;
}
