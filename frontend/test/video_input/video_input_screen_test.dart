import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/preview/video_input_scenarios.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/presentation/clip_player.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// Drives the real screen with fake adapters: the picker returns a synthetic file at once and
/// the probe answers from a script chosen per file name.
class _Env {
  _Env({this.probeFor});

  final ProbeOutcome Function(String name)? probeFor;
  final picked = <String>[];
  final released = FakeClipFiles();
  int nextFile = 0;

  List<Override> get overrides => [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        onPick: (role) async {
          final name = '${role.name}_${nextFile++}';
          picked.add(name);
          return Picked(
            LocalMediaRef(path: '/cache/$name.mp4', ownedByArty: true),
          );
        },
      ),
    ),
    mediaProbeProvider.overrideWithValue(
      FakeMediaProbe(
        onProbe: (media, id) async {
          final name = media.path.split('/').last.replaceAll('.mp4', '');
          return probeFor?.call(name) ??
              ProbeSucceeded(
                syntheticMetadata(),
                thumbnail: const ThumbnailRef(
                  width: 90,
                  height: 160,
                  synthetic: true,
                ),
              );
        },
        onBrightness: (_) async => 0.5,
      ),
    ),
    clipFilesProvider.overrideWithValue(released),
    clipPlayerFactoryProvider.overrideWithValue(_StandInPlayer.new),
  ];
}

class _StandInPlayer extends ClipPlayer {
  _StandInPlayer(LocalMediaRef media);
  bool _playing = false;
  @override
  Future<void> initialize() async => notifyListeners();
  @override
  bool get ready => true;
  @override
  bool get failed => false;
  @override
  bool get playing => _playing;
  @override
  Duration get position => Duration.zero;
  @override
  Duration get duration => const Duration(seconds: 12);
  @override
  double get aspectRatio => 9 / 16;
  @override
  Future<void> play() async {
    _playing = true;
    notifyListeners();
  }

  @override
  Future<void> pause() async {
    _playing = false;
    notifyListeners();
  }

  @override
  Future<void> seekTo(Duration position) async {}
  @override
  Widget buildView(BuildContext context) =>
      const ColoredBox(color: Color(0xFF445566));
}

final _sheetCheckbox = find.descendant(
  of: find.byType(BottomSheet),
  matching: find.byType(CheckboxListTile),
);

Finder _sheetButton(String label) => find.descendant(
  of: find.byType(BottomSheet),
  matching: find.widgetWithText(FilledButton, label),
);

/// Choose a video in the first still-empty zone: rights first, then the picker.
Future<void> chooseClip(WidgetTester tester) async {
  final choose = find.text('Choose video').first;
  await tester.ensureVisible(choose);
  await tester.tap(choose);
  await tester.pumpAndSettle();
  await tester.tap(_sheetCheckbox);
  await tester.pumpAndSettle();
  await tester.tap(_sheetButton('Continue'));
  await tester.pumpAndSettle();
}

Future<void> tapContinue(WidgetTester tester) async {
  final next = find.widgetWithText(FilledButton, 'Continue');
  await tester.ensureVisible(next);
  await tester.tap(next);
  await tester.pumpAndSettle();
}

/// Review step: the questions are on the page. Answer every one "Yes": the first clip's three,
/// then the second clip's three, which open by themselves once the first clip is complete.
Future<void> answerAllYes(WidgetTester tester) async {
  for (var i = 0; i < 6; i++) {
    final open = find
        .widgetWithText(ChoiceChip, 'Yes')
        .evaluate()
        .where((e) => !(e.widget as ChoiceChip).selected)
        .toList();
    expect(open, isNotEmpty, reason: 'question ${i + 1} is not on the page');
    final chip = find.byWidget(open.first.widget);
    await tester.ensureVisible(chip);
    await tester.tap(chip);
    await tester.pumpAndSettle();
  }
}

/// Add both videos and answer everything, ending on the Confirm step.
Future<void> reachConfirm(WidgetTester tester) async {
  await chooseClip(tester);
  await chooseClip(tester);
  await tapContinue(tester);
  await answerAllYes(tester);
  await tapContinue(tester);
}

void main() {
  failOnMissedTaps();

  testWidgets('home has a real route to a new analysis', (tester) async {
    final env = _Env();
    await pumpArty(tester, overrides: env.overrides);
    await tester.tap(find.text('Analyze technique'));
    await tester.pumpAndSettle();
    expect(find.text('Your video'), findsOneWidget);
    expect(find.text('Reference video'), findsOneWidget);
    expect(find.text('Choose video'), findsNWidgets(2));
    expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
  });

  testWidgets(
    'the rights box starts unticked and Continue is off until it is ticked',
    (tester) async {
      final env = _Env();
      await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
      await tester.tap(find.text('Choose video').first);
      await tester.pumpAndSettle();
      expect(tester.widget<CheckboxListTile>(_sheetCheckbox).value, isFalse);
      expect(
        tester.widget<FilledButton>(_sheetButton('Continue')).onPressed,
        isNull,
      );
      // Cancelling never opens the picker.
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(env.picked, isEmpty);
    },
  );

  testWidgets('with nothing added the step cannot continue and says why', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    expect(
      tester
          .widget<FilledButton>(find.widgetWithText(FilledButton, 'Continue'))
          .onPressed,
      isNull,
    );
    expect(find.text('Add both videos to continue.'), findsOneWidget);
    expect(find.text('Videos ready'), findsNothing);
  });

  testWidgets('a full flow reaches ready with no result shown', (tester) async {
    final env = _Env();
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    await reachConfirm(tester);
    expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
    await tester.tap(find.text('Right'));
    await tester.pump();
    await tester.tap(find.widgetWithText(ChoiceChip, 'Yes'));
    await tester.pump();
    final consent = find.byType(SwitchListTile);
    await tester.ensureVisible(consent);
    await tester.tap(consent);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Prepare for analysis'));
    await tester.pumpAndSettle();
    expect(find.text('Videos ready'), findsOneWidget);
    expect(find.textContaining('Analysis is not available'), findsOneWidget);
    expect(find.text('Still needed'), findsNothing);
  });

  testWidgets(
    'prepare without consent lists what is missing and prepares nothing',
    (tester) async {
      final env = _Env();
      await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
      await reachConfirm(tester);
      await tester.tap(find.text('Prepare for analysis'));
      await tester.pumpAndSettle();
      expect(find.text('Still needed'), findsOneWidget);
      expect(find.text('Allow analysis on this phone.'), findsOneWidget);
      expect(find.text('Videos ready'), findsNothing);
    },
  );

  testWidgets('a video over 60 s is rejected with its reason and a way out', (
    tester,
  ) async {
    final env = _Env(
      probeFor: (_) => ProbeSucceeded(syntheticMetadata(durationMs: 60001)),
    );
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    await chooseClip(tester);
    expect(find.text("Can't be used"), findsOneWidget);
    expect(find.textContaining('longer than 60 seconds'), findsOneWidget);
    expect(find.text('Replace video'), findsOneWidget);
    // It never moves forward with an unusable clip.
    await chooseClip(tester);
    expect(
      tester
          .widget<FilledButton>(find.widgetWithText(FilledButton, 'Continue'))
          .onPressed,
      isNull,
    );
    expect(
      find.text('Replace the video that can\'t be used to continue.'),
      findsOneWidget,
    );
  });

  testWidgets('answering "No" to full body warns and blocks, with guidance', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    await chooseClip(tester);
    await chooseClip(tester);
    await tapContinue(tester);
    // The first clip's questions are already open: no button to press first.
    expect(
      find.text('Answer questions'),
      findsOneWidget,
    ); // only the second clip's
    final no = find.widgetWithText(ChoiceChip, 'No').at(1);
    await tester.ensureVisible(no);
    await tester.tap(no);
    await tester.pumpAndSettle();
    expect(find.textContaining('whole body is not visible'), findsOneWidget);
    // ... and it is in view at once, right under the question that caused it, not below the list.
    expect(
      find.textContaining('whole body is not visible').hitTestable(),
      findsOneWidget,
    );
    final warning = tester
        .getTopLeft(find.textContaining('whole body is not visible'))
        .dy;
    final nextQuestion = tester
        .getTopLeft(
          find.text('Is there enough light to see the body clearly?').first,
        )
        .dy;
    expect(
      warning,
      lessThan(nextQuestion),
      reason: 'warning sits between the question and the next',
    );
    expect(find.text('You reported'), findsWidgets);
  });

  testWidgets('Vietnamese shows Vietnamese copy and no English leftovers', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(
      tester,
      locale: const Locale('vi'),
      route: '/analysis/new',
      overrides: env.overrides,
    );
    expect(find.text('Phân tích mới'), findsOneWidget);
    expect(find.text('Video của bạn'), findsOneWidget);
    expect(find.text('Choose video'), findsNothing);
    expect(find.text('Chọn video'), findsNWidgets(2));
    expect(find.text('Bước 1/3: Thêm video'), findsOneWidget);
  });

  testWidgets('removing a clip releases its files and empties the zone', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    await chooseClip(tester);
    await tester.tap(find.text('Remove'));
    await tester.pumpAndSettle();
    expect(env.released.releasedClips, hasLength(1));
    expect(find.text('Choose video'), findsNWidgets(2));
  });

  testWidgets('leaving the screen releases the clips', (tester) async {
    final env = _Env();
    await pumpArty(tester, overrides: env.overrides);
    await tester.tap(find.text('Analyze technique'));
    await tester.pumpAndSettle();
    await chooseClip(tester);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(env.released.releasedClips, hasLength(1));
  });

  testWidgets('the step survives a rotation and the clips are kept', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    await chooseClip(tester);
    await chooseClip(tester);
    await tapContinue(tester);
    expect(find.text('Step 2 of 3: Review'), findsOneWidget);
    tester.view.physicalSize =
        const Size(844, 390) * tester.view.devicePixelRatio;
    await tester.pumpAndSettle();
    expect(find.text('Step 2 of 3: Review'), findsOneWidget);
    expect(env.released.releasedClips, isEmpty);
    expect(tester.takeException(), isNull);
  });

  testWidgets('the preview sheet opens and closes the player', (tester) async {
    final env = _Env();
    await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
    await chooseClip(tester);
    await chooseClip(tester);
    await tapContinue(tester);
    await tester.tap(find.text('Preview').first);
    await tester.pumpAndSettle();
    expect(find.text('Your video: preview'), findsOneWidget);
    await tester.tap(find.byTooltip('Play'));
    await tester.pump();
    expect(find.byTooltip('Pause'), findsOneWidget);
    await tester.tap(find.text('Close'));
    await tester.pumpAndSettle();
    expect(find.text('Your video: preview'), findsNothing);
  });

  testWidgets('a rejected pair is shown as rejected, never as ready', (
    tester,
  ) async {
    await pumpArty(
      tester,
      route: previewVideoInputPath(VideoInputScenario.rejected),
    );
    expect(find.text("These videos can't be compared yet"), findsOneWidget);
    expect(find.textContaining('longer than 60 seconds'), findsWidgets);
    expect(find.text('Videos ready'), findsNothing);
    expect(
      tester
          .widget<FilledButton>(find.widgetWithText(FilledButton, 'Continue'))
          .onPressed,
      isNull,
    );
  });

  testWidgets('the ready state says so and offers no way to start analysis', (
    tester,
  ) async {
    await pumpArty(
      tester,
      route: previewVideoInputPath(VideoInputScenario.ready),
    );
    expect(find.text('Videos ready'), findsOneWidget);
    expect(find.textContaining('Analysis is not available'), findsOneWidget);
  });

  testWidgets(
    'after a clip is removed the flow does not skip ahead by itself',
    (tester) async {
      final env = _Env();
      await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
      await chooseClip(tester);
      await chooseClip(tester);
      await tapContinue(tester);
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      await tester.tap(find.text('Remove').first);
      await tester.pumpAndSettle();
      // Removing a clip sends the user back to Add ...
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      // ... and a new clip does not push them forward again: Continue is theirs to press.
      await chooseClip(tester);
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      expect(find.text('Step 2 of 3: Review'), findsNothing);
      await tapContinue(tester);
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
    },
  );
}
