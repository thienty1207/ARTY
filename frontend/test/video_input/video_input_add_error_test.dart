import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart'
    show RejectionReason;
import 'package:arty/features/video_input/presentation/video_widgets.dart'
    show Notice;
import 'package:arty/features/video_input/presentation/video_zone.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 07 / C4. A refused file is explained inside the card of the video it concerns, under
/// that card's own title, so the title never jumps down and two cards side by side stay easy to
/// tell apart. The message can be dismissed, a good file clears it, and cancelling the picker
/// keeps whatever was valid before.

const _big = 120000000; // over the 100 MB limit

class _Script {
  /// The next outcomes per role, consumed in order.
  final Map<VideoRole, List<PickOutcome>> next = {
    VideoRole.personal: [],
    VideoRole.reference: [],
  };
  final picked = <VideoRole>[];
  final probed = <String>[];
  var _n = 0;

  PickOutcome good(VideoRole role) => Picked(
    LocalMediaRef(
      path: '/cache/${role.name}_${_n++}.mp4',
      ownedByArty: true,
      sizeBytes: 4000000,
    ),
  );

  List<Override> get overrides => [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        onPick: (role) async {
          picked.add(role);
          final queue = next[role]!;
          return queue.isEmpty ? good(role) : queue.removeAt(0);
        },
      ),
    ),
    mediaProbeProvider.overrideWithValue(
      FakeMediaProbe(
        onProbe: (media, id) async {
          probed.add(media.path);
          return ProbeSucceeded(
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
    clipFilesProvider.overrideWithValue(FakeClipFiles()),
  ];
}

final _sheetCheckbox = find.descendant(
  of: find.byType(BottomSheet),
  matching: find.byType(CheckboxListTile),
);

Future<void> _tap(WidgetTester tester, Finder f) async {
  await tester.ensureVisible(f);
  await tester.tap(f);
  await tester.pumpAndSettle();
}

/// Rights box, then the picker: what a person does after pressing a "Choose"/"Replace" button.
Future<void> _choose(WidgetTester tester, Finder button) async {
  await _tap(tester, button);
  await _tap(tester, _sheetCheckbox);
  await _tap(
    tester,
    find.descendant(
      of: find.byType(BottomSheet),
      matching: find.widgetWithText(FilledButton, 'Continue'),
    ),
  );
}

Finder _zone(int i) => find.byType(VideoZone).at(i);
Finder _inZone(int i, Finder f) => find.descendant(of: _zone(i), matching: f);
final _error = find.textContaining('larger than 100 MB');

void main() {
  failOnMissedTaps();

  for (final size in [const Size(1000, 800), const Size(390, 844)]) {
    testWidgets(
      'an oversized file is explained inside its own card, under its title (${size.width.toInt()} wide)',
      (tester) async {
        final script = _Script()
          ..next[VideoRole.reference] = [
            const Picked(
              LocalMediaRef(
                path: '/cache/huge.mp4',
                ownedByArty: true,
                sizeBytes: _big,
              ),
            ),
          ];
        await pumpArty(
          tester,
          route: '/analysis/new',
          size: size,
          overrides: script.overrides,
        );
        double fromCardTop() =>
            tester.getRect(_inZone(1, find.text('Reference video'))).top -
            tester.getRect(_zone(1)).top;
        final titleBefore = fromCardTop();
        await _choose(tester, _inZone(1, find.text('Choose video')));

        expect(_error, findsOneWidget);
        // It is in the Reference card, not the other one.
        expect(find.descendant(of: _zone(1), matching: _error), findsOneWidget);
        expect(find.descendant(of: _zone(0), matching: _error), findsNothing);
        // The early size check ran before any decoder: the file was never probed.
        expect(script.probed, isEmpty);

        final title = tester.getRect(_inZone(1, find.text('Reference video')));
        final message = tester.getRect(_error);
        final button = tester.getRect(_inZone(1, find.text('Choose video')));
        expect(
          fromCardTop(),
          titleBefore,
          reason: 'the title did not move inside its card',
        );
        expect(title.bottom, lessThanOrEqualTo(message.top));
        expect(message.bottom, lessThanOrEqualTo(button.top));
        expect(tester.takeException(), isNull);

        if (size.width > 720) {
          // Side by side: both titles start at the same height.
          expect(
            tester.getRect(_inZone(0, find.text('Your video'))).top,
            title.top,
          );
        }
      },
    );
  }

  testWidgets('dismissing removes the message and keeps the title in place', (
    tester,
  ) async {
    final script = _Script()
      ..next[VideoRole.personal] = [
        const Picked(
          LocalMediaRef(
            path: '/cache/huge.mp4',
            ownedByArty: true,
            sizeBytes: _big,
          ),
        ),
      ];
    await pumpArty(tester, route: '/analysis/new', overrides: script.overrides);
    await _choose(tester, _inZone(0, find.text('Choose video')));
    expect(_error, findsOneWidget);
    double fromTop() =>
        tester.getRect(_inZone(0, find.text('Your video'))).top -
        tester.getRect(_zone(0)).top;
    final title = fromTop();
    await _tap(tester, find.byTooltip('Dismiss'));
    expect(_error, findsNothing);
    expect(fromTop(), title);
    expect(_inZone(0, find.text('Choose video')), findsOneWidget);
  });

  testWidgets('a good file after a refused one clears the message', (
    tester,
  ) async {
    final script = _Script()
      ..next[VideoRole.personal] = [
        const Picked(
          LocalMediaRef(
            path: '/cache/huge.mp4',
            ownedByArty: true,
            sizeBytes: _big,
          ),
        ),
      ];
    await pumpArty(tester, route: '/analysis/new', overrides: script.overrides);
    await _choose(tester, _inZone(0, find.text('Choose video')));
    expect(_error, findsOneWidget);
    await _choose(tester, _inZone(0, find.text('Choose video')));
    expect(_error, findsNothing);
    expect(find.text('Replace'), findsOneWidget);
    expect(
      script.probed,
      hasLength(1),
      reason: 'only the good file was probed',
    );
  });

  testWidgets('cancelling the picker keeps the clip that was already valid', (
    tester,
  ) async {
    final script = _Script();
    await pumpArty(tester, route: '/analysis/new', overrides: script.overrides);
    await _choose(tester, _inZone(0, find.text('Choose video')));
    expect(find.text('Replace'), findsOneWidget);
    script.next[VideoRole.personal] = [const PickCancelled()];
    await _choose(tester, find.text('Replace'));
    expect(
      find.text('Replace'),
      findsOneWidget,
      reason: 'the clip is still there',
    );
    expect(_error, findsNothing);
    expect(script.probed, hasLength(1));
  });

  testWidgets(
    'a failed pick on a clip shows the message under the clip summary',
    (tester) async {
      final script = _Script();
      await pumpArty(
        tester,
        route: '/analysis/new',
        overrides: script.overrides,
      );
      await _choose(tester, _inZone(0, find.text('Choose video')));
      script.next[VideoRole.personal] = [
        const PickFailed(RejectionReason.accessDenied),
      ];
      await _choose(tester, find.text('Replace'));
      final card = _zone(0);
      expect(
        find.descendant(of: card, matching: find.byType(Notice)),
        findsOneWidget,
      );
      final title = tester.getRect(_inZone(0, find.text('Your video')));
      final notice = tester.getRect(
        find.descendant(of: card, matching: find.byType(Notice)),
      );
      expect(title.bottom, lessThanOrEqualTo(notice.top));
      expect(tester.takeException(), isNull);
    },
  );
}
