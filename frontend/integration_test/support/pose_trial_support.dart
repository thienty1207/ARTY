/// What both pose-trial tests share: the input the runner put on the device, a session API that
/// counts, and the way through the real screens up to the trial.
library;

import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:arty/app.dart';
import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/application/person_selection_controller.dart';
import 'package:arty/features/person_selection/application/pose_trial_providers.dart';
import 'package:arty/features/person_selection/application/trial_flow_controller.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/person_selection/presentation/trial_flow_screen.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';

const vietnamese = Locale('vi', 'VN');
final PersonSelectionTexts texts = proposedPersonSelectionTexts(vietnamese);
final AppLocalizations l10n = lookupAppLocalizations(const Locale('vi'));

/// Long on purpose: a slow emulator must not look like a defect. Times are reported, not judged.
const openLimit = Duration(minutes: 5);
const measureLimit = Duration(minutes: 40);

/// The folder `tests/e2e/pose_trial_android.py` filled, and where the report is left for it.
class TrialInput {
  TrialInput._(this.folder, this.out, this.config);

  final Directory folder;
  final Directory out;
  final Map<String, dynamic> config;

  static Future<TrialInput> load() async {
    final support = (await getApplicationSupportDirectory()).path;
    final folder = Directory('$support/arty_trial');
    final config = File('${folder.path}/config.json');
    if (!config.existsSync()) {
      throw StateError(
        'No config.json on the device: start this test with '
        'tests/e2e/pose_trial_android.py, which copies the clips first.',
      );
    }
    final out = Directory('$support/arty_trial_out')
      ..createSync(recursive: true);
    return TrialInput._(
      folder,
      out,
      jsonDecode(config.readAsStringSync()) as Map<String, dynamic>,
    );
  }

  File clip(String name) => File('${folder.path}/$name');

  /// Frames of the file, counted on the host from the file itself, not by the app.
  int framesOf(String name) => (config['clips'] as Map)[name]['frames'] as int;

  void write(Map<String, Object?> report) =>
      File('${out.path}/report.json')
          .writeAsStringSync(jsonEncode(report), flush: true);
}

/// The real bridge, remembering which sessions were opened and closed. The app makes every open
/// and close on this isolate; only the following runs in the background one.
class CountingApi extends PoseSessionHostApi {
  final opened = <String>[];
  final openedPaths = <String>[];
  final closed = <String>[];

  @override
  Future<OpenedClip> open(String sessionId, String path) {
    opened.add(sessionId);
    openedPaths.add(path);
    return super.open(sessionId, path);
  }

  @override
  Future<void> close(String sessionId) async {
    await super.close(sessionId);
    closed.add(sessionId);
  }

  int opensOf(File file) => openedPaths.where((p) => p == file.path).length;
}

/// Whether the native side still holds the session. `colours` takes no frame from it.
Future<bool> nativeHolds(String sessionId) async {
  try {
    await PoseSessionHostApi().colours(sessionId, Int32List(0));
    return true;
  } on PlatformException catch (error) {
    return error.code != 'not_open';
  }
}

/// Every session that was opened is closed, once, and the native side holds none of them.
Future<void> expectNoSessionLeft(WidgetTester tester, CountingApi api) async {
  await pumpUntil(
    tester,
    () => api.closed.length >= api.opened.length,
    'every opened session closed (${api.opened.length} opened, '
    '${api.closed.length} closed)',
  );
  expect(api.closed, unorderedEquals(api.opened));
  expect(api.opened.toSet(), hasLength(api.opened.length));
  for (final id in api.opened) {
    expect(await nativeHolds(id), isFalse, reason: 'a session is left open');
  }
}

String textsOnScreen() => [
  for (final element in find.byType(Text).evaluate())
    (element.widget as Text).data ?? '',
].where((t) => t.isNotEmpty).join(' | ');

Future<void> pumpUntil(
  WidgetTester tester,
  bool Function() done,
  String what, {
  Duration limit = openLimit,
}) async {
  final end = DateTime.now().add(limit);
  while (!done()) {
    if (DateTime.now().isAfter(end)) {
      throw TestFailure(
        'Not within ${limit.inMinutes} min: $what. '
        'On screen: ${textsOnScreen()}',
      );
    }
    await tester.pump(const Duration(milliseconds: 100));
  }
  await tester.pump(const Duration(milliseconds: 300));
}

bool shows(Finder finder) => finder.evaluate().isNotEmpty;

/// Not `pumpAndSettle`: a screen that measures never settles.
Future<void> tap(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pump(const Duration(milliseconds: 300));
  await tester.tap(finder);
  await tester.pump(const Duration(milliseconds: 300));
  await tester.pump(const Duration(milliseconds: 300));
}

Future<void> systemBack(WidgetTester tester) async {
  await tester.binding.handlePopRoute();
  await tester.pump(const Duration(milliseconds: 500));
  await tester.pump(const Duration(milliseconds: 500));
}

ProviderContainer containerOf(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(ArtyApp)));

VideoInputState inputOf(WidgetTester tester) =>
    containerOf(tester).read(videoInputControllerProvider);

/// The system picker, the one thing a test cannot drive: it hands back the file set for a role.
class RolePicker extends FakeVideoPicker {
  RolePicker() : super(onPick: (_) async => const PickCancelled());

  final files = <VideoRole, File>{};

  @override
  Future<PickOutcome> pickVideo(VideoRole role) async {
    calls.add(role);
    final file = files[role]!;
    return Picked(
      LocalMediaRef(
        path: file.path,
        ownedByArty: false,
        sizeBytes: file.lengthSync(),
      ),
    );
  }
}

/// The real app from Home, in Vietnamese and the light theme.
Future<(CountingApi, RolePicker)> launchApp(WidgetTester tester) async {
  tester.platformDispatcher
    ..localeTestValue = vietnamese
    ..localesTestValue = const [vietnamese]
    ..platformBrightnessTestValue = Brightness.light;
  addTearDown(tester.platformDispatcher.clearAllTestValues);
  final api = CountingApi();
  final picker = RolePicker();
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        videoPickerProvider.overrideWithValue(picker),
        poseSessionsProvider.overrideWith((ref) => PoseSessions(api)),
      ],
      child: const ArtyApp(),
    ),
  );
  await tester.pumpAndSettle();
  return (api, picker);
}

/// The rights sheet that stands before the picker.
Future<void> acknowledgeRights(WidgetTester tester) async {
  Finder inSheet(Finder f) =>
      find.descendant(of: find.byType(BottomSheet), matching: f);
  await pumpUntil(tester, () => shows(find.byType(BottomSheet)), 'the sheet');
  await tap(tester, inSheet(find.byType(CheckboxListTile)));
  await tap(
    tester,
    inSheet(find.widgetWithText(FilledButton, l10n.viRightsContinue)),
  );
}

/// Home or the Analyze tab, Compare with Idol, both videos.
Future<void> addVideos(
  WidgetTester tester,
  RolePicker picker, {
  required File personal,
  required File reference,
}) async {
  picker.files[VideoRole.personal] = personal;
  picker.files[VideoRole.reference] = reference;
  for (final key in ['home-analyze', 'analyze-compare-idol']) {
    final entry = find.byKey(ValueKey(key));
    // Only the first time: afterwards the app is already on the Analyze tab.
    if (key == 'home-analyze' && !shows(entry)) continue;
    await tap(tester, entry);
    await tester.pumpAndSettle();
  }
  for (final role in VideoRole.values) {
    await tap(tester, find.text(l10n.viChoose).first);
    await acknowledgeRights(tester);
    await pumpUntil(tester, () {
      final slot = inputOf(tester).slot(role);
      return slot.clip != null && !slot.busy;
    }, 'the ${role.name} video read');
  }
}

/// Answers what the video input still asks, up to the ready panel with the trial's entry.
/// Returns how often the consent had to be ticked.
Future<int> driveToReady(WidgetTester tester) async {
  var consents = 0;
  final end = DateTime.now().add(openLimit);
  while (!shows(find.byType(TrialEntry))) {
    if (DateTime.now().isAfter(end)) {
      throw TestFailure('No ready panel. On screen: ${textsOnScreen()}');
    }
    final unanswered = find
        .widgetWithText(ChoiceChip, l10n.viYes)
        .evaluate()
        .where((e) => !(e.widget as ChoiceChip).selected);
    final consent = find.byType(SwitchListTile);
    final primary = [l10n.viContinue, l10n.viPrepare]
        .map((label) => find.widgetWithText(FilledButton, label))
        .where(
          (f) => shows(f) && tester.widget<FilledButton>(f).onPressed != null,
        );
    if (unanswered.isNotEmpty) {
      await tap(tester, find.byWidget(unanswered.first.widget));
    } else if (inputOf(tester).session.dominantFoot == null &&
        shows(find.text(l10n.viFootRight))) {
      await tap(tester, find.text(l10n.viFootRight));
    } else if (shows(consent) &&
        !tester.widget<SwitchListTile>(consent).value) {
      await tap(tester, consent);
      consents++;
    } else if (primary.isNotEmpty) {
      await tap(tester, primary.first);
    } else {
      await tester.pump(const Duration(milliseconds: 200));
    }
  }
  await tester.pump(const Duration(milliseconds: 500));
  return consents;
}

Future<void> openTrial(WidgetTester tester) async {
  await tap(
    tester,
    find.widgetWithText(OutlinedButton, texts.trialEntryAction),
  );
  await pumpUntil(
    tester,
    () => shows(find.byType(TrialFlowScreen)),
    'the trial screen',
  );
}

Finder chooseScreen(VideoRole role) =>
    find.byWidgetPredicate((w) => w is ChoosePersonScreen && w.role == role);

Finder contactScreen(VideoRole role) =>
    find.byWidgetPredicate((w) => w is ContactMomentScreen && w.role == role);

/// Taps the largest person on the frame, moving through the video until somebody is found.
/// False when nobody is found at any of the moments tried: then the step offers no way on.
Future<bool> choosePerson(
  WidgetTester tester,
  VideoRole role, {
  Future<void> Function(String name)? shot,
}) async {
  await pumpUntil(
    tester,
    () => shows(chooseScreen(role)),
    'the choose step of ${role.name}',
  );
  PersonSelectionState reading() =>
      containerOf(tester).read(personSelectionControllerProvider);
  for (final share in [null, 0.25, 0.5, 0.75, 0.1, 0.9]) {
    if (share != null) {
      final slider = find.byType(Slider);
      await tester.ensureVisible(slider);
      await tester.pump(const Duration(milliseconds: 300));
      final rect = tester.getRect(slider);
      await tester.tapAt(
        Offset(rect.left + rect.width * share, rect.center.dy),
      );
      await tester.pump(const Duration(milliseconds: 300));
    }
    await pumpUntil(
      tester,
      () => !reading().loading && reading().shown != null,
      'a frame of ${role.name}',
    );
    if (reading().shown!.people.isNotEmpty) break;
  }
  final people = reading().shown!.people;
  if (people.isEmpty) return false;
  await shot?.call('choose-${role.name}');
  final box = people.reduce(
    (a, b) =>
        (a.right - a.left) * (a.bottom - a.top) >=
            (b.right - b.left) * (b.bottom - b.top)
        ? a
        : b,
  );
  final frame = find.byKey(const Key('person-frame'));
  await tester.ensureVisible(frame);
  await tester.pump(const Duration(milliseconds: 300));
  final rect = tester.getRect(frame);
  await tester.tapAt(
    Offset(
      rect.left + rect.width * (box.left + box.right) / 2,
      rect.top + rect.height * (box.top + box.bottom) / 2,
    ),
  );
  await tester.pump(const Duration(milliseconds: 400));
  await shot?.call('chosen-${role.name}');
  final button = find.byWidgetPredicate(
    (w) =>
        w is FilledButton &&
        w.child is Text &&
        [texts.follow, texts.followOne].contains((w.child! as Text).data),
  );
  expect(tester.widget<FilledButton>(button).onPressed, isNotNull);
  await tap(tester, button);
  return true;
}

Future<void> markContact(
  WidgetTester tester,
  VideoRole role, {
  bool cantTell = false,
  Future<void> Function(String name)? shot,
}) async {
  await pumpUntil(tester, () {
    if (!shows(contactScreen(role))) return false;
    return !containerOf(tester).read(personSelectionControllerProvider).loading;
  }, 'the contact step of ${role.name}');
  await shot?.call('contact-${role.name}');
  if (cantTell) {
    // Already answered so when the step is shown again.
    if (shows(find.widgetWithText(OutlinedButton, texts.cantTell))) {
      await tap(tester, find.widgetWithText(OutlinedButton, texts.cantTell));
    }
    await shot?.call('contact-${role.name}-cant-tell');
    await tap(tester, find.widgetWithText(FilledButton, texts.carryOn));
  } else {
    await tap(tester, find.widgetWithText(FilledButton, texts.thisMoment));
  }
}

/// Person and contact of both videos; the last tap starts the measuring.
Future<void> answerBoth(
  WidgetTester tester, {
  Future<void> Function(String name)? shot,
}) async {
  for (final role in VideoRole.values) {
    expect(
      await choosePerson(tester, role, shot: shot),
      isTrue,
      reason: 'nobody found in the ${role.name} video',
    );
    await markContact(
      tester,
      role,
      cantTell: role == VideoRole.reference,
      shot: shot,
    );
  }
}

/// Waits for whatever the measuring ends in.
Future<TrialOutcome> waitForOutcome(WidgetTester tester) async {
  TrialOutcome outcome() =>
      trialOutcomeOf(containerOf(tester).read(analysisTrialProvider));
  await pumpUntil(
    tester,
    () => outcome() is! TrialMeasuring,
    'the end of the measuring',
    limit: measureLimit,
  );
  await tester.pump(const Duration(milliseconds: 500));
  // The screen says only what the user can do; the codes of the reader and the follower go to
  // the log.
  final trial = containerOf(tester).read(analysisTrialProvider);
  for (final (role, clip) in [
    ('personal', trial.personal),
    ('reference', trial.reference),
  ]) {
    final end = switch (clip?.outcome) {
      ClipFailed(:final failure) => '$failure',
      ClipNobody(:final at, :final reason) =>
        'nobody at ${at.timeMs} ms: ${reason.name}',
      ClipLost(:final at, :final reason) =>
        'lost at ${at.timeMs} ms: ${reason.name}',
      _ => null,
    };
    if (end == null) continue;
    final chosen = [
      for (final choice in clip!.choices)
        choice is PointChoice
            ? '${choice.timeMs} ms at ${choice.x.toStringAsFixed(3)}, ${choice.y.toStringAsFixed(3)}'
            : '${choice.timeMs} ms',
    ];
    // ignore: avoid_print
    print('ARTY_TRIAL_END $role $end; chosen $chosen');
  }
  return outcome();
}

/// Back until the Analyze tab, so that the video input and the trial are both gone. Not further:
/// Back there would end the activity, and the test with it.
Future<void> leaveFlow(WidgetTester tester) async {
  for (var i = 0; i < 12; i++) {
    if (shows(find.byKey(const ValueKey('analyze-compare-idol')))) return;
    final done = find.widgetWithText(FilledButton, texts.done);
    if (shows(done)) {
      await tap(tester, done);
      await tester.pump(const Duration(seconds: 1));
    } else {
      await systemBack(tester);
    }
  }
  throw TestFailure('Back did not leave the video input: ${textsOnScreen()}');
}
