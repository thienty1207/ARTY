import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 09 / B4 on the screen: a refused pair followed by a failed replacement asks the
/// user what to do, and shows no verdict until they have answered.

/// Each role takes its next outcome from its queue; a good file otherwise. The video whose
/// path contains "long" is read as 61 s.
class _Script {
  final next = <VideoRole, List<PickOutcome>>{
    VideoRole.personal: [],
    VideoRole.reference: [],
  };
  var picks = 0;

  List<Override> get overrides => [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        onPick: (role) async {
          picks++;
          final queue = next[role]!;
          return queue.isEmpty
              ? Picked(
                  LocalMediaRef(
                    path: '/cache/${role.name}_$picks.mp4',
                    ownedByArty: true,
                  ),
                )
              : queue.removeAt(0);
        },
      ),
    ),
    mediaProbeProvider.overrideWithValue(
      FakeMediaProbe(
        onProbe: (media, id) async => ProbeSucceeded(
          syntheticMetadata(
            durationMs: media.path.contains('long') ? 61000 : 12000,
          ),
          thumbnail: const ThumbnailRef(
            width: 90,
            height: 160,
            synthetic: true,
          ),
        ),
      ),
    ),
    clipFilesProvider.overrideWithValue(FakeClipFiles()),
    flowHistoryProvider.overrideWithValue(null),
  ];
}

Future<void> _tap(WidgetTester tester, Finder f) async {
  await tester.ensureVisible(f);
  await tester.pumpAndSettle();
  await tester.tap(f);
  await tester.pumpAndSettle();
}

Future<void> _choose(WidgetTester tester, Finder button) async {
  await _tap(tester, button);
  await _tap(
    tester,
    find.descendant(
      of: find.byType(BottomSheet),
      matching: find.byType(CheckboxListTile),
    ),
  );
  await _tap(
    tester,
    find.descendant(
      of: find.byType(BottomSheet),
      matching: find.byType(FilledButton),
    ),
  );
}

const _panel = "These videos can't be compared yet";

void main() {
  failOnMissedTaps();

  Future<_Script> rejectedPair(WidgetTester tester) async {
    final script = _Script();
    script.next[VideoRole.reference]!.add(
      const Picked(
        LocalMediaRef(path: '/cache/long_ref.mp4', ownedByArty: true),
      ),
    );
    await pumpArty(tester, route: '/analysis/new', overrides: script.overrides);
    await _choose(tester, find.text('Choose video').first);
    await _choose(tester, find.text('Choose video'));
    expect(find.text(_panel), findsOneWidget);
    return script;
  }

  testWidgets('a failed replacement of the refused video offers both ways out '
      'and drops the verdict', (tester) async {
    final script = await rejectedPair(tester);
    script.next[VideoRole.reference]!.add(
      const PickFailed(RejectionReason.accessDenied),
    );
    await _choose(tester, find.text('Replace video'));
    expect(find.text(_panel), findsNothing);
    expect(
      find.textContaining('The previous video is still selected.'),
      findsOneWidget,
    );
    expect(find.text('Try again'), findsOneWidget);
    await _tap(tester, find.text('Keep current video'));
    expect(find.text(_panel), findsOneWidget);
    expect(
      find.textContaining('The previous video is still selected.'),
      findsNothing,
    );
  });

  testWidgets('a failed replacement of the good video also drops the verdict', (
    tester,
  ) async {
    final script = await rejectedPair(tester);
    script.next[VideoRole.personal]!.add(
      const PickFailed(RejectionReason.accessDenied),
    );
    await _choose(tester, find.text('Replace'));
    expect(find.text(_panel), findsNothing);
    // The next thing to do is to answer the open replacement, and the bar says so.
    expect(
      find.text('Try again or keep the current video to continue.'),
      findsOneWidget,
    );
    expect(
      find.text("Replace the video that can't be used to continue."),
      findsNothing,
    );
    await _tap(tester, find.text('Keep current video'));
    expect(find.text(_panel), findsOneWidget);
    expect(
      find.text("Replace the video that can't be used to continue."),
      findsOneWidget,
    );
  });
}
