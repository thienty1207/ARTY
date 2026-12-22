import 'dart:convert';
import 'dart:io';

import 'package:arty/app.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';

/// SPEC-002 end to end on a real Android device or emulator.
///
/// Real: the app, the screens, the Kotlin probe (MediaExtractor / MediaMetadataRetriever /
/// MediaCodecList), `video_player`, the thumbnails and the brightness measurement.
/// Faked: only the system picker, which cannot be driven from a test; it hands back synthetic
/// fixture files that scripts/s002_android_fixtures.ps1 copied into the app's private folder.
/// Run with `flutter drive` (see tests/evidence/SPEC-002/README.md); screenshots are real captures.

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

    /// The Android system back button, as the platform delivers it.
    Future<void> systemBack() async {
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
    }

    AppTab current() => tester
        .widget<AppBottomNavigation>(find.byType(AppBottomNavigation))
        .current;

    for (final name in ['analyze', 'training', 'progress', 'profile', 'home']) {
      await tab(name);
      await shot(tester, 'tab-$name');
    }
    await tab('training');
    await systemBack();
    expect(current(), AppTab.home);

    await openVideoInput(tester);
    expect(find.byType(AppBottomNavigation), findsNothing);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining('12.0 s'));
    await shot(tester, 'flow-covers-the-bar');
    await systemBack();
    expect(current(), AppTab.analyze);
    // Opening the flow again starts an empty session.
    await tester.tap(find.byKey(const ValueKey('analyze-compare-idol')));
    await tester.pumpAndSettle();
    expect(find.textContaining('12.0 s'), findsNothing);
    await systemBack();
    await systemBack();
    expect(current(), AppTab.home);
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

  testWidgets('replacing a clip 12 times does not grow the process memory', (
    tester,
  ) async {
    final names = [
      for (var i = 0; i < 12; i++)
        i.isEven
            ? 'personal_h264_portrait_12s.mp4'
            : 'reference_h264_landscape_15s.mp4',
    ];
    await start(tester, names);
    await openVideoInput(tester);
    final times = <int>[];
    int rssMb() => ProcessInfo.currentRss ~/ (1024 * 1024);
    await chooseClip(tester);
    await pumpUntil(tester, find.textContaining(' s ·'));
    final before = rssMb();
    for (var i = 1; i < 12; i++) {
      final watch = Stopwatch()..start();
      final replace = find.text('Replace').first;
      await tester.ensureVisible(replace);
      await tester.tap(replace);
      await tester.pumpAndSettle();
      await tester.tap(_inSheet(find.byType(CheckboxListTile)));
      await tester.pumpAndSettle();
      await tester.tap(_inSheet(find.widgetWithText(FilledButton, 'Continue')));
      await tester.pump();
      await pumpUntil(
        tester,
        find.textContaining(i.isEven ? '12.0 s' : '15.0 s'),
      );
      times.add(watch.elapsedMilliseconds);
    }
    final after = rssMb();
    metrics['replace_12x_rss_mb_before'] = before;
    metrics['replace_12x_rss_mb_after'] = after;
    metrics['replace_each_ms'] = times;
    // Debug build, emulator: a loose bound that still catches a leak of whole videos.
    expect(after - before, lessThan(80));
  });

  testWidgets('the whole flow opens no network connection', (tester) async {
    var created = 0;
    await HttpOverrides.runWithHttpOverrides(() async {
      await start(tester, ['personal_h264_portrait_12s.mp4']);
      await openVideoInput(tester);
      await chooseClip(tester);
      await pumpUntil(tester, find.textContaining('12.0 s'));
    }, _Spy(() => created++));
    expect(created, 0);
  });
}

class _Spy extends HttpOverrides {
  _Spy(this.onCreate);
  final void Function() onCreate;
  @override
  HttpClient createHttpClient(SecurityContext? context) {
    onCreate();
    throw StateError('no network expected');
  }
}
