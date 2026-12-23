import 'dart:convert';
import 'dart:io';

import 'package:arty/app.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/arty_clip_files.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/presentation/video_input_screen.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';

import '../test/support/network_spy.dart';

/// SPEC-002 end to end on a real Android device or emulator.
///
/// Real: the app, the screens, the Kotlin probe (MediaExtractor / MediaMetadataRetriever /
/// MediaCodecList), `video_player`, the thumbnails and the brightness measurement.
/// Faked: only the system picker, which cannot be driven from a test; it hands back synthetic
/// fixture files that scripts/s002_android_fixtures.ps1 copied into the app's private folder.
/// Run with `flutter drive` (see tests/evidence/SPEC-002/README.md); screenshots are real captures.

const _personal = 'personal_h264_portrait_12s.mp4';
const _reference = 'reference_h264_landscape_15s.mp4';

late Directory fixtures;
final metrics = <String, Object?>{};

class _QueuePicker extends FakeVideoPicker {
  _QueuePicker(this.queue) : super(onPick: (_) async => const PickCancelled());

  final List<String> queue;

  @override
  Future<PickOutcome> pickVideo(VideoRole role) async {
    calls.add(role);
    final name = queue.removeAt(0);
    final file = File('${fixtures.path}/$name');
    return Picked(
      LocalMediaRef(
        path: file.path,
        ownedByArty: false, // a fixture: ARTY must never delete it
        sizeBytes: file.lengthSync(),
      ),
    );
  }
}

Future<void> pumpUntil(
  WidgetTester tester,
  Finder finder, {
  Duration timeout = const Duration(seconds: 30),
}) async {
  final end = DateTime.now().add(timeout);
  while (finder.evaluate().isEmpty) {
    if (DateTime.now().isAfter(end)) {
      throw TestFailure('Timed out waiting for $finder');
    }
    await tester.pump(const Duration(milliseconds: 100));
  }
  await tester.pump(const Duration(milliseconds: 300));
}

/// Home's button, then the Compare with Idol card on the Analyze tab.
Future<void> openVideoInput(WidgetTester tester) async {
  for (final key in ['home-analyze', 'analyze-compare-idol']) {
    final target = find.byKey(ValueKey(key));
    await tester.ensureVisible(target);
    await tester.tap(target);
    await tester.pumpAndSettle();
  }
}

Finder _inSheet(Finder finder) =>
    find.descendant(of: find.byType(BottomSheet), matching: finder);

/// The live state of the session on screen. Read only: the app is driven through its widgets.
VideoInputState stateOf(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(VideoInputScreen)))
        .read(videoInputControllerProvider);

Future<void> tapVisible(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

/// The Android system back button, as the platform delivers it.
Future<void> systemBack(WidgetTester tester) async {
  await tester.binding.handlePopRoute();
  await tester.pumpAndSettle();
}

AppTab currentTab(WidgetTester tester) => tester
    .widget<AppBottomNavigation>(find.byType(AppBottomNavigation))
    .current;

/// Replace the clip behind [button] (`Replace` or `Replace video`), up to the picker.
Future<void> replaceClip(
  WidgetTester tester, {
  String button = 'Replace',
}) async {
  await tapVisible(tester, find.text(button).first);
  await tester.tap(_inSheet(find.byType(CheckboxListTile)));
  await tester.pumpAndSettle();
  await tester.tap(_inSheet(find.widgetWithText(FilledButton, 'Continue')));
  await tester.pump();
}

/// ARTY's thumbnails on the device right now.
Future<Set<String>> thumbnails() async {
  final folder = Directory(await defaultThumbnailDirectory());
  if (!folder.existsSync()) return {};
  return {
    for (final file in folder.listSync())
      if (file.uri.pathSegments.last.startsWith('thumb_')) file.path,
  };
}

/// Rights acknowledgement first, then the (fake) picker.
Future<void> chooseClip(
  WidgetTester tester, {
  String label = 'Choose video',
}) async {
  final choose = find.text(label).first;
  await tester.ensureVisible(choose);
  await tester.tap(choose);
  await tester.pumpAndSettle();
  await tester.tap(_inSheet(find.byType(CheckboxListTile)));
  await tester.pumpAndSettle();
  await tester.tap(_inSheet(find.widgetWithText(FilledButton, 'Continue')));
  await tester.pump();
}

Future<void> tapContinue(WidgetTester tester) async {
  final next = find.widgetWithText(FilledButton, 'Continue');
  await tester.ensureVisible(next);
  await tester.tap(next);
  await tester.pumpAndSettle();
}

/// Review step: the first clip with unanswered questions has them on the page; answer its three
/// with [answer]. When it is complete the next clip's questions open by themselves.
Future<void> answerClip(WidgetTester tester, {String answer = 'Yes'}) async {
  for (var i = 0; i < 3; i++) {
    final chip = find
        .widgetWithText(ChoiceChip, answer)
        .evaluate()
        .where((e) => !(e.widget as ChoiceChip).selected)
        .first;
    final target = find.byWidget(chip.widget);
    await tester.ensureVisible(target);
    await tester.tap(target);
    await tester.pumpAndSettle();
  }
}

/// Brightness is measured on the device; "Prepare for analysis" stays off until it is done.
Future<void> waitUntilEnabled(WidgetTester tester) async {
  final button = find.widgetWithText(FilledButton, 'Prepare for analysis');
  final end = DateTime.now().add(const Duration(seconds: 30));
  while (tester.widget<FilledButton>(button).onPressed == null &&
      DateTime.now().isBefore(end)) {
    await tester.pump(const Duration(milliseconds: 200));
  }
}

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  setUpAll(() async {
    fixtures = Directory(
      '${(await getApplicationSupportDirectory()).path}/fixtures',
    );
    final ready = File('${fixtures.path}/READY');
    final deadline = DateTime.now().add(const Duration(minutes: 3));
    while (!ready.existsSync() && DateTime.now().isBefore(deadline)) {
      await Future<void>.delayed(const Duration(seconds: 2));
    }
    await binding.convertFlutterSurfaceToImage();
  });

  tearDownAll(() {
    // ignore: avoid_print
    print('S002_FLOW_METRICS ${jsonEncode(metrics)}');
  });

  Future<_QueuePicker> start(WidgetTester tester, List<String> queue) async {
    final picker = _QueuePicker(queue);
    final overrides = <Override>[videoPickerProvider.overrideWithValue(picker)];
    await tester.pumpWidget(
      ProviderScope(overrides: overrides, child: const ArtyApp()),
    );
    await tester.pumpAndSettle();
    return picker;
  }

  Future<void> shot(WidgetTester tester, String name) async {
    await tester.pump(const Duration(milliseconds: 300));
    await binding.takeScreenshot('android-native-$name');
  }

  testWidgets('five tabs, the video flow above them and the system back', (
    tester,
  ) async {
    await start(tester, ['personal_h264_portrait_12s.mp4']);
    Future<void> tab(String name) async {
      await tester.tap(find.byKey(ValueKey('tab-$name')));
      await tester.pumpAndSettle();
      expect(find.byType(AppBottomNavigation), findsOneWidget);
    }

    for (final name in ['analyze', 'training', 'progress', 'profile', 'home']) {
      await tab(name);
      await shot(tester, 'tab-$name');
    }
    for (final name in ['profile', 'progress', 'training', 'analyze']) {
      await tab(name);
      await systemBack(tester);
      expect(currentTab(tester), AppTab.home, reason: 'back from $name');
    }
    // At Home the system is asked to leave the app. The request is recorded, not carried out,
    // because leaving would end the test.
    final left = <String>[];
    final messenger = tester.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'SystemNavigator.pop') left.add(call.method);
      return null;
    });
    await systemBack(tester);
    messenger.setMockMethodCallHandler(SystemChannels.platform, null);
    expect(left, hasLength(1));

    await openVideoInput(tester);
    expect(find.byType(AppBottomNavigation), findsNothing);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    await shot(tester, 'flow-covers-the-bar');
    await systemBack(tester);
    expect(currentTab(tester), AppTab.analyze);
    // Opening the flow again starts an empty session.
    await tester.tap(find.byKey(const ValueKey('analyze-compare-idol')));
    await tester.pumpAndSettle();
    expect(find.textContaining('12.0 s'), findsNothing);
    await systemBack(tester);
    await systemBack(tester);
    expect(currentTab(tester), AppTab.home);
  });

  testWidgets('two valid clips reach ready on a real device', (tester) async {
    await start(tester, [
      'personal_h264_portrait_12s.mp4',
      'reference_h264_landscape_15s.mp4',
    ]);
    await shot(tester, 'home');
    await openVideoInput(tester);
    await shot(tester, 'video-input-empty');

    final first = Stopwatch()..start();
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    metrics['first_clip_pick_to_shown_ms'] = first.elapsedMilliseconds;
    final second = Stopwatch()..start();
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('15.0 s'));
    metrics['second_clip_pick_to_shown_ms'] = second.elapsedMilliseconds;
    await shot(tester, 'two-clips-added');
    await tapContinue(tester);
    await shot(tester, 'review-needs-answers');
    await answerClip(tester);
    await answerClip(tester);
    await shot(tester, 'review-answered');
    await tapContinue(tester);

    // Missing consent branch (T03): everything else is in order, consent is not given.
    final right = find.text('Right');
    await tester.ensureVisible(right);
    await tester.tap(right);
    await tester.pump();
    await tester.tap(find.widgetWithText(ChoiceChip, 'Yes'));
    await tester.pump();
    final prepare = find.text('Prepare for analysis');
    // Brightness is measured on the device; the main action waits for it.
    await waitUntilEnabled(tester);
    await tester.ensureVisible(prepare);
    await tester.tap(prepare);
    await tester.pumpAndSettle();
    expect(find.text('Allow analysis on this phone.'), findsOneWidget);
    expect(find.text('Videos ready'), findsNothing);
    await shot(tester, 'missing-consent-blocks');

    final consent = find.byType(SwitchListTile);
    await tester.ensureVisible(consent);
    await tester.tap(consent);
    await tester.pump(const Duration(milliseconds: 500));
    await waitUntilEnabled(tester);
    await tester.ensureVisible(prepare);
    await tester.tap(prepare);
    await tester.pumpAndSettle();
    expect(find.text('Videos ready'), findsOneWidget);
    await shot(tester, 'ready');
  });

  testWidgets('a clip over 60 s is rejected with guidance', (tester) async {
    await start(tester, ['duration_61s.mp4']);
    await openVideoInput(tester);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('longer than 60 seconds'));
    expect(find.text("Can't be used"), findsOneWidget);
    await shot(tester, 'rejected-duration-over-60s');
  });

  testWidgets('a pair with a 61 s clip is refused as a pair, then recovers', (
    tester,
  ) async {
    // The native probe reads both files for real; only the system picker is replaced.
    await start(tester, [
      'personal_h264_portrait_12s.mp4',
      'duration_61s.mp4',
      'reference_h264_landscape_15s.mp4',
    ]);
    await openVideoInput(tester);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    // One clip only: no verdict about a pair.
    expect(find.text("These videos can't be compared yet"), findsNothing);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('longer than 60 seconds'));
    // Both clips are known and one is refused: the pair is refused on the spot.
    expect(find.text("These videos can't be compared yet"), findsOneWidget);
    expect(find.text('Videos ready'), findsNothing);
    expect(
      tester
          .widget<FilledButton>(find.widgetWithText(FilledButton, 'Continue'))
          .onPressed,
      isNull,
    );
    await shot(tester, 'pair-rejected-61s');
    // Replace the refused clip: the verdict goes, and the user is not pushed forward.
    final replace = find.text('Replace video');
    await tester.ensureVisible(replace);
    await tester.tap(replace);
    await tester.pumpAndSettle();
    await tester.tap(_inSheet(find.byType(CheckboxListTile)));
    await tester.pumpAndSettle();
    await tester.tap(_inSheet(find.widgetWithText(FilledButton, 'Continue')));
    await tester.pump();
    await pumpUntil(tester, find.textContaining('15.0 s'));
    expect(find.text("These videos can't be compared yet"), findsNothing);
    expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
    // (No screenshot: the recovered state is the same page as "two-clips-added".)
  });

  testWidgets('a text file renamed .mp4 is not accepted', (tester) async {
    await start(tester, ['fake_video.mp4']);
    await openVideoInput(tester);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('not a video'));
    await shot(tester, 'rejected-not-a-video');
  });

  testWidgets('a truncated file is reported as damaged', (tester) async {
    await start(tester, ['truncated.mp4']);
    await openVideoInput(tester);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('damaged'));
  });

  testWidgets('answering "No" to the full body question warns and blocks', (
    tester,
  ) async {
    await start(tester, [
      'personal_h264_portrait_12s.mp4',
      'reference_h264_landscape_15s.mp4',
    ]);
    await openVideoInput(tester);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('15.0 s'));
    await tapContinue(tester);
    // The first clip's questions are on the page already.
    final no = find.widgetWithText(ChoiceChip, 'No').at(1);
    await tester.ensureVisible(no);
    await tester.tap(no);
    await tester.pumpAndSettle();
    expect(find.textContaining('whole body is not visible'), findsOneWidget);
    await shot(tester, 'full-body-not-visible-warning');
  });

  testWidgets('the preview player opens and plays a real clip', (tester) async {
    await start(tester, [
      'personal_h264_portrait_12s.mp4',
      'reference_h264_landscape_15s.mp4',
    ]);
    await openVideoInput(tester);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('15.0 s'));
    await tapContinue(tester);
    final preview = find.text('Preview').first;
    await tester.ensureVisible(preview);
    await tester.tap(preview);
    // The Play button exists while the decoder starts; wait until it is enabled.
    final play = find.widgetWithIcon(IconButton, Icons.play_arrow);
    await pumpUntil(tester, play);
    final ready = DateTime.now().add(const Duration(seconds: 20));
    while (tester.widget<IconButton>(play).onPressed == null &&
        DateTime.now().isBefore(ready)) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    await tester.tap(find.byTooltip('Play'));
    // The decoder reports it is playing: this is a real clip on a real player.
    await pumpUntil(tester, find.byTooltip('Pause'));
    await tester.pump(const Duration(seconds: 1));
    await shot(tester, 'preview-player-playing');
    await tester.tap(find.text('Close'));
    await tester.pumpAndSettle();
  });

  testWidgets(
    'clips at the size limit: 100 000 000 bytes passes, one byte more fails',
    (tester) async {
      await start(tester, ['size_exact_100mb.mp4', 'size_over_100mb.mp4']);
      await openVideoInput(tester);
      final big = Stopwatch()..start();
      await chooseClip(tester);
      await pumpUntil(tester, find.textContaining('100.00 MB'));
      metrics['exact_100mb_pick_to_shown_ms'] = big.elapsedMilliseconds;
      expect(find.textContaining('larger than 100 MB'), findsNothing);
      await chooseClip(
        tester,
      ); // replaces it with the one that is 1 byte too big
      await pumpUntil(tester, find.textContaining('larger than 100 MB'));
      await shot(tester, 'rejected-size-over-100mb');
    },
  );

  testWidgets(
    '12 completed video replacements stay within the RSS regression budget',
    (tester) async {
      const replacements = 12;
      const budgetMb = 80;
      // The first pick, then one file for each replacement, alternating so that a new clip can
      // never be mistaken for the one before it.
      String fixtureFor(int i) => i.isEven ? _personal : _reference;
      String durationFor(int i) => i.isEven ? '12.0 s' : '15.0 s';
      final picker = await start(tester, [
        for (var i = 0; i <= replacements; i++) fixtureFor(i),
      ]);
      final thumbnailsBefore = await thumbnails();
      await openVideoInput(tester);
      int rssMb() => ProcessInfo.currentRss ~/ (1024 * 1024);
      VideoClip clip() => stateOf(tester).slot(VideoRole.personal).clip!;

      await chooseClip(tester);
      await pumpUntil(tester, find.textContaining(durationFor(0)));
      final initialPicks = picker.calls.length;
      final before = rssMb();
      final times = <int>[];
      for (var i = 1; i <= replacements; i++) {
        final previous = clip().id;
        final watch = Stopwatch()..start();
        await replaceClip(tester);
        await pumpUntil(tester, find.textContaining(durationFor(i)));
        times.add(watch.elapsedMilliseconds);

        final slot = stateOf(tester).slot(VideoRole.personal);
        expect(slot.activity, SlotActivity.idle, reason: 'replacement $i');
        expect(slot.failure, isNull, reason: 'replacement $i');
        expect(clip().id, isNot(previous), reason: 'replacement $i');
        expect(clip().metadata.durationMs, i.isEven ? 12000 : 15000);
        expect(find.textContaining(durationFor(i - 1)), findsNothing);
        expect(tester.takeException(), isNull);
      }
      // Nothing that arrives late may take the last clip's place.
      final last = clip().id;
      await tester.pump(const Duration(seconds: 3));
      expect(clip().id, last);
      final after = rssMb();
      // Only the clip on screen keeps a thumbnail: the twelve replaced ones were released.
      final held = (await thumbnails()).difference(thumbnailsBefore);
      expect(held, [clip().thumbnail!.filePath]);

      final sorted = [...times]..sort();
      final total = picker.calls.length;
      metrics['initial_pick_count'] = initialPicks;
      metrics['replacement_count'] = total - initialPicks;
      metrics['total_pick_count'] = total;
      metrics['replace_each_ms'] = times;
      metrics['replace_min_ms'] = sorted.first;
      metrics['replace_median_ms'] =
          (sorted[sorted.length ~/ 2 - 1] + sorted[sorted.length ~/ 2]) ~/ 2;
      metrics['replace_max_ms'] = sorted.last;
      metrics['replacement_rss_before_mb'] = before;
      metrics['replacement_rss_after_mb'] = after;
      metrics['replacement_rss_delta_mb'] = after - before;
      metrics['replacement_rss_budget_mb'] = budgetMb;
      metrics['thumbnails_held_after_replacements'] = held.length;
      expect(initialPicks, 1);
      expect(total - initialPicks, replacements);
      expect(total, replacements + 1);
      expect(times, hasLength(replacements));
      // Debug build on an emulator: a loose bound that still catches a leak of whole videos.
      expect(after - before, lessThan(budgetMb));

      await systemBack(tester);
      await tester.pump(const Duration(seconds: 1));
      expect((await thumbnails()).difference(thumbnailsBefore), isEmpty);
    },
  );

  // The two tests below, and the one after them, watch dart:io with [NetworkSpy] from before the
  // app starts until after the flow is left. Native code (the Kotlin probe, ExoPlayer) is outside
  // what the spy can see.
  testWidgets(
    'the whole two-clip flow reaches ready and leaves, with no network connection',
    (tester) async {
      final spy = NetworkSpy()..install();
      addTearDown(spy.uninstall);
      await proveNetworkSpy(spy);
      final picker = await start(tester, [_personal, _reference]);
      final thumbnailsBefore = await thumbnails();
      await openVideoInput(tester);
      await chooseClip(tester);
      await pumpUntil(tester, find.textContaining('12.0 s'));
      await chooseClip(tester);
      await pumpUntil(tester, find.textContaining('15.0 s'));
      expect(picker.calls, [VideoRole.personal, VideoRole.reference]);
      for (final role in VideoRole.values) {
        final clip = stateOf(tester).slot(role).clip!;
        expect(clip.validation.accepted, isTrue, reason: role.name);
        expect(clip.rightsAcknowledgedAt, isNotNull, reason: role.name);
        expect(File(clip.thumbnail!.filePath!).existsSync(), isTrue);
      }

      await tapContinue(tester);
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      await answerClip(tester);
      await answerClip(tester);
      await tapContinue(tester);
      expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
      await tapVisible(tester, find.text('Right'));
      await tapVisible(tester, find.widgetWithText(ChoiceChip, 'Yes'));
      expect(stateOf(tester).session.processingConsentAt, isNull);
      await tapVisible(tester, find.byType(SwitchListTile));
      await waitUntilEnabled(tester);
      final granted = stateOf(tester);
      expect(granted.session.processingConsentAt, isNotNull);
      // Consent given: the device measured the brightness of both clips.
      for (final role in VideoRole.values) {
        expect(granted.slot(role).clip!.measuredMeanLuma, isNotNull);
      }
      await tapVisible(tester, find.text('Prepare for analysis'));
      expect(find.text('Videos ready'), findsOneWidget);
      final manifest = stateOf(tester).manifest!;
      expect(manifest.status, ManifestStatus.ready);
      final json = jsonEncode(manifest.toJson());
      expect(json, isNot(contains('http')));
      expect(json, isNot(contains('.mp4')));
      expect(json, isNot(contains(fixtures.path)));
      await shot(tester, 'ready-under-network-spy');

      // Out again with the system button: one step at a time, then back to where it was opened.
      await systemBack(tester);
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      await systemBack(tester);
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      expect(stateOf(tester).manifest!.status, ManifestStatus.ready);
      await systemBack(tester);
      expect(find.byType(VideoInputScreen), findsNothing);
      expect(currentTab(tester), AppTab.analyze);
      await tester.pump(const Duration(seconds: 1));
      expect((await thumbnails()).difference(thumbnailsBefore), isEmpty);
      expect(tester.takeException(), isNull);
      expect(spy.attempts, isEmpty);
      metrics['happy_path_network_attempts'] = spy.attempts.length;
    },
  );

  testWidgets('refusals and changes of mind keep everything on the device', (
    tester,
  ) async {
    final spy = NetworkSpy()..install();
    addTearDown(spy.uninstall);
    await proveNetworkSpy(spy);
    final picker = await start(tester, [
      _personal,
      'duration_61s.mp4',
      _reference,
      'fake_video.mp4',
      'vfr_h264_8s.mp4',
    ]);
    await openVideoInput(tester);
    VideoClip clip(VideoRole role) => stateOf(tester).slot(role).clip!;
    bool continueEnabled() =>
        tester
            .widget<FilledButton>(find.widgetWithText(FilledButton, 'Continue'))
            .onPressed !=
        null;

    // Without the right to use it, the picker is never opened.
    await tapVisible(tester, find.text('Choose video').first);
    await tester.tap(_inSheet(find.text('Cancel')));
    await tester.pumpAndSettle();
    expect(picker.calls, isEmpty);
    expect(stateOf(tester).slot(VideoRole.personal).clip, isNull);

    // A clip over 60 s: the pair is refused, and replacing it lifts the refusal.
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('longer than 60 seconds'));
    expect(find.text("These videos can't be compared yet"), findsOneWidget);
    expect(continueEnabled(), isFalse);
    await replaceClip(tester, button: 'Replace video');
    await pumpUntil(tester, find.textContaining('15.0 s'));
    expect(find.text("These videos can't be compared yet"), findsNothing);

    // A file that is not a video, offered as a replacement: the old clip stays, nothing moves on.
    final kept = clip(VideoRole.personal).id;
    await replaceClip(tester);
    await pumpUntil(tester, find.text('Keep current video'));
    expect(clip(VideoRole.personal).id, kept);
    expect(stateOf(tester).unresolvedReplacements, isNotEmpty);
    expect(stateOf(tester).manifest, isNull);
    expect(continueEnabled(), isFalse);
    await tapVisible(tester, find.text('Keep current video'));
    expect(stateOf(tester).unresolvedReplacements, isEmpty);
    expect(clip(VideoRole.personal).id, kept);

    // Another video after all.
    await replaceClip(tester);
    await pumpUntil(tester, find.textContaining('8.4 s'));
    expect(clip(VideoRole.personal).id, isNot(kept));

    await tapContinue(tester);
    await answerClip(tester);
    await answerClip(tester);
    await tapContinue(tester);
    await tapVisible(tester, find.text('Right'));
    await tapVisible(tester, find.widgetWithText(ChoiceChip, 'Yes'));
    // Everything but the consent: not ready, and nothing was measured.
    await waitUntilEnabled(tester);
    await tapVisible(tester, find.text('Prepare for analysis'));
    expect(find.text('Allow analysis on this phone.'), findsOneWidget);
    expect(stateOf(tester).manifest, isNull);
    for (final role in VideoRole.values) {
      expect(clip(role).measuredMeanLuma, isNull, reason: role.name);
    }

    // Consent given, then taken back: the result and the measurements go.
    await tapVisible(tester, find.byType(SwitchListTile));
    await waitUntilEnabled(tester);
    await tapVisible(tester, find.text('Prepare for analysis'));
    expect(stateOf(tester).manifest!.status, ManifestStatus.ready);
    await tapVisible(tester, find.byType(SwitchListTile));
    expect(stateOf(tester).session.processingConsentAt, isNull);
    expect(stateOf(tester).manifest, isNull);
    expect(find.text('Videos ready'), findsNothing);
    for (final role in VideoRole.values) {
      expect(clip(role).measuredMeanLuma, isNull, reason: role.name);
    }

    await systemBack(tester);
    await systemBack(tester);
    await systemBack(tester);
    expect(currentTab(tester), AppTab.analyze);
    expect(tester.takeException(), isNull);
    expect(spy.attempts, isEmpty);
    metrics['negative_path_network_attempts'] = spy.attempts.length;
  });

  testWidgets('leaving while a 100 MB file is being read stops the work', (
    tester,
  ) async {
    final spy = NetworkSpy()..install();
    addTearDown(spy.uninstall);
    await proveNetworkSpy(spy);
    await start(tester, ['size_exact_100mb.mp4']);
    final thumbnailsBefore = await thumbnails();
    await openVideoInput(tester);
    await chooseClip(tester);
    expect(
      stateOf(tester).slot(VideoRole.personal).activity,
      SlotActivity.probing,
      reason: 'the test must leave while the file is still being read',
    );
    await tester.binding.handlePopRoute();
    // The native task is told to stop; give a late answer every chance to arrive.
    for (var i = 0; i < 50; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.byType(VideoInputScreen), findsNothing);
    expect(currentTab(tester), AppTab.analyze);
    expect((await thumbnails()).difference(thumbnailsBefore), isEmpty);
    await tester.tap(find.byKey(const ValueKey('analyze-compare-idol')));
    await tester.pumpAndSettle();
    expect(find.textContaining('100.00 MB'), findsNothing);
    expect(stateOf(tester).slot(VideoRole.personal).clip, isNull);
    await systemBack(tester);
    expect(tester.takeException(), isNull);
    expect(spy.attempts, isEmpty);
  });
}
