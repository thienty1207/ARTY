import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/presentation/clip_player.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';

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

Future<void> chooseClip(
  WidgetTester tester,
  String chooseLabel, {
  int index = 0,
}) async {
  final button = find.widgetWithText(FilledButton, chooseLabel).at(index);
  await tester.ensureVisible(button);
  await tester.tap(button);
  await tester.pumpAndSettle();
  // Rights sheet: untick by default, then confirm.
  await tester.tap(_sheetCheckbox);
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('home has a real route to a new analysis', (tester) async {
    final env = _Env();
    await pumpArty(tester, overrides: env.overrides);
    await tester.tap(find.text('New analysis'));
    await tester.pumpAndSettle();
    expect(find.text('Your video'), findsOneWidget);
    expect(find.text('Reference video'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Choose video'), findsNWidgets(2));
  });

  testWidgets(
    'the rights box starts unticked and Continue is off until it is ticked',
    (tester) async {
      final env = _Env();
      await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
      await tester.tap(find.widgetWithText(FilledButton, 'Choose video').first);
      await tester.pumpAndSettle();
      expect(tester.widget<CheckboxListTile>(_sheetCheckbox).value, isFalse);
      final cont = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Continue'),
      );
      expect(cont.onPressed, isNull);
      // Cancelling never opens the picker.
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(env.picked, isEmpty);
    },
  );

  testWidgets(
    'prepare with nothing chosen lists what is missing and prepares nothing',
    (tester) async {
      final env = _Env();
      await pumpArty(tester, route: '/analysis/new', overrides: env.overrides);
      final prepare = find.text('Prepare for analysis');
      await tester.ensureVisible(prepare);
      await tester.tap(prepare);
      await tester.pumpAndSettle();
      expect(find.text('Still needed'), findsOneWidget);
      expect(find.text('Your video: choose a video.'), findsOneWidget);
      expect(find.text('Reference video: choose a video.'), findsOneWidget);
      expect(find.text('Allow analysis on this phone.'), findsOneWidget);
      expect(find.text('Videos ready'), findsNothing);
    },
  );

  testWidgets('a full flow reaches ready with no result shown', (tester) async {
    final env = _Env();
    await pumpArty(
      tester,
      route: '/analysis/new',
      size: const Size(390, 2400),
      overrides: env.overrides,
    );
    await chooseClip(tester, 'Choose video');
    await chooseClip(tester, 'Choose video');
    expect(env.picked, hasLength(2));
    // Three questions per clip: tap "Yes" on every question of both clips.
    for (final yes
        in find.widgetWithText(ChoiceChip, 'Yes').evaluate().toList()) {
      await tester.tap(find.byWidget(yes.widget));
      await tester.pump();
    }
    await tester.tap(
      find.widgetWithText(ChoiceChip, 'Yes').last,
    ); // angle question
    await tester.tap(find.text('Right'));
    final consent = find.widgetWithText(
      CheckboxListTile,
      'I allow ARTY to analyse my clips on this phone.',
    );
    await tester.ensureVisible(consent);
    await tester.tap(consent);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Prepare for analysis'));
    await tester.tap(find.text('Prepare for analysis'));
    await tester.pumpAndSettle();
    expect(find.text('Videos ready'), findsOneWidget);
    expect(find.textContaining('Analysis is not available'), findsOneWidget);
    expect(find.text('Still needed'), findsNothing);
  });

  testWidgets('a video over 60 s is rejected with its reason and a way out', (
    tester,
  ) async {
    final env = _Env(
      probeFor: (_) => ProbeSucceeded(syntheticMetadata(durationMs: 60001)),
    );
    await pumpArty(
      tester,
      route: '/analysis/new',
      size: const Size(390, 1600),
      overrides: env.overrides,
    );
    await chooseClip(tester, 'Choose video');
    expect(find.text("Can't be used"), findsOneWidget);
    expect(find.textContaining('longer than 60 seconds'), findsOneWidget);
    expect(find.textContaining('Is only one person'), findsNothing);
    expect(find.text('Replace'), findsOneWidget);
  });

  testWidgets('answering "No" to full body warns and blocks, with guidance', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(
      tester,
      route: '/analysis/new',
      size: const Size(390, 1800),
      overrides: env.overrides,
    );
    await chooseClip(tester, 'Choose video');
    await tester.tap(find.widgetWithText(ChoiceChip, 'No').at(1));
    await tester.pumpAndSettle();
    expect(find.textContaining('whole body is not visible'), findsOneWidget);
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
  });

  testWidgets('removing a clip releases its files and empties the card', (
    tester,
  ) async {
    final env = _Env();
    await pumpArty(
      tester,
      route: '/analysis/new',
      size: const Size(390, 1800),
      overrides: env.overrides,
    );
    await chooseClip(tester, 'Choose video');
    await tester.tap(find.text('Remove'));
    await tester.pumpAndSettle();
    expect(env.released.releasedClips, hasLength(1));
    expect(find.widgetWithText(FilledButton, 'Choose video'), findsNWidgets(2));
  });

  testWidgets('leaving the screen releases the clips', (tester) async {
    final env = _Env();
    await pumpArty(
      tester,
      size: const Size(390, 1800),
      overrides: env.overrides,
    );
    await tester.tap(find.text('New analysis'));
    await tester.pumpAndSettle();
    await chooseClip(tester, 'Choose video');
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(env.released.releasedClips, hasLength(1));
  });

  testWidgets('the preview sheet opens and closes the player', (tester) async {
    final env = _Env();
    await pumpArty(
      tester,
      route: '/analysis/new',
      size: const Size(390, 1800),
      overrides: env.overrides,
    );
    await chooseClip(tester, 'Choose video');
    // The synthetic probe gives no media file, but the picked file is kept: preview is offered.
    await tester.tap(find.text('Preview'));
    await tester.pumpAndSettle();
    expect(find.text('Your video: preview'), findsOneWidget);
    await tester.tap(find.byTooltip('Play'));
    await tester.pump();
    expect(find.byTooltip('Pause'), findsOneWidget);
    await tester.tap(find.text('Close'));
    await tester.pumpAndSettle();
    expect(find.text('Your video: preview'), findsNothing);
  });
}
