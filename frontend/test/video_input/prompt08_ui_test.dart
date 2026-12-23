import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/flow_history_port.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 08 / B1, B6, B7, C1, C3, C4, C6, C7 as a person meets them on the screen.

class _Script {
  /// The next picker outcomes per role, consumed in order; a good file otherwise.
  final next = <VideoRole, List<PickOutcome>>{
    VideoRole.personal: [],
    VideoRole.reference: [],
  };
  var picks = 0;
  Picked? lost;
  var durationMs = 12000;

  List<Override> get overrides => [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        lost: lost,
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
          syntheticMetadata(durationMs: durationMs),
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
  ];
}

/// A browser history that only remembers what it was told.
class _History implements FlowHistory {
  final entries = <int>[0];
  var at = 0;
  void Function(int step)? listener;

  @override
  int get depth => entries[at];

  @override
  void push(int step) {
    entries
      ..removeRange(at + 1, entries.length)
      ..add(step);
    at++;
  }

  /// A browser moves later, and tells the page when it has.
  bool slow = false;
  final _moves = <int>[];

  @override
  void go(int delta) {
    _moves.add(delta);
    if (!slow) arrive();
  }

  void arrive() {
    for (final delta in _moves) {
      at = (at + delta).clamp(0, entries.length - 1);
    }
    _moves.clear();
    listener?.call(depth);
  }

  @override
  void Function() listen(void Function(int step) onStep) {
    listener = onStep;
    return () => listener = null;
  }
}

final _sheetCheckbox = find.descendant(
  of: find.byType(BottomSheet),
  matching: find.byType(CheckboxListTile),
);
final _sheetContinue = find.descendant(
  of: find.byType(BottomSheet),
  matching: find.byType(FilledButton),
);

Future<void> _tap(WidgetTester tester, Finder f) async {
  await tester.ensureVisible(f);
  await tester.pumpAndSettle();
  await tester.tap(f);
  await tester.pumpAndSettle();
}

/// Press a button that opens the rights box, tick it and go on.
Future<void> _choose(WidgetTester tester, Finder button) async {
  await _tap(tester, button);
  await _tap(tester, _sheetCheckbox);
  await _tap(tester, _sheetContinue);
}

Finder _primary(String label) => find.widgetWithText(FilledButton, label);
bool _enabled(WidgetTester tester, String label) =>
    tester.widget<FilledButton>(_primary(label)).onPressed != null;

Future<void> _start(
  WidgetTester tester,
  _Script script, {
  Size size = const Size(390, 844),
  double scale = 1,
  Locale locale = const Locale('en'),
  Brightness brightness = Brightness.light,
  _History? history,
}) => pumpArty(
  tester,
  route: '/analysis/new',
  size: size,
  textScale: scale,
  locale: locale,
  brightness: brightness,
  overrides: [
    ...script.overrides,
    flowHistoryProvider.overrideWithValue(history),
  ],
);

Future<void> _toReview(WidgetTester tester, _Script script) async {
  await _choose(tester, find.text('Choose video').first);
  await _choose(tester, find.text('Choose video'));
  await _tap(tester, _primary('Continue'));
}

/// Answer the [n] questions that are open and unanswered with "Yes".
Future<void> _answer(WidgetTester tester, [int n = 6]) async {
  for (var i = 0; i < n; i++) {
    final open = find
        .widgetWithText(ChoiceChip, 'Yes')
        .evaluate()
        .where((e) => !(e.widget as ChoiceChip).selected)
        .first;
    await _tap(tester, find.byWidget(open.widget));
  }
}

Future<void> _toConfirm(WidgetTester tester, _Script script) async {
  await _toReview(tester, script);
  await _answer(tester);
  await _tap(tester, _primary('Continue'));
}

void main() {
  failOnMissedTaps();

  group('B1: a replacement that fails is said on the screen', () {
    testWidgets('on Review, with a way to retry or keep the old video', (
      tester,
    ) async {
      final script = _Script();
      await _start(tester, script);
      await _toReview(tester, script);
      await _answer(tester);
      expect(_enabled(tester, 'Continue'), isTrue);
      script.next[VideoRole.personal]!.add(
        const PickFailed(RejectionReason.accessDenied),
      );
      await _choose(tester, find.text('Replace').first);
      expect(
        find.textContaining('The previous video is still selected.'),
        findsOneWidget,
      );
      expect(find.text('Action required'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(_enabled(tester, 'Continue'), isFalse);
      expect(
        find.text('Try again or keep the current video to continue.'),
        findsOneWidget,
      );
      await _tap(tester, find.text('Keep current video'));
      expect(find.textContaining('still selected'), findsNothing);
      expect(_enabled(tester, 'Continue'), isTrue);
    });

    testWidgets('Try again opens the rights box and takes the new video', (
      tester,
    ) async {
      final script = _Script();
      await _start(tester, script);
      await _choose(tester, find.text('Choose video').first);
      await _choose(tester, find.text('Choose video'));
      script.next[VideoRole.reference]!.add(
        const PickFailed(RejectionReason.accessDenied),
      );
      await _choose(tester, find.text('Replace').last);
      expect(_enabled(tester, 'Continue'), isFalse);
      await _choose(tester, find.text('Try again'));
      expect(find.textContaining('still selected'), findsNothing);
      expect(_enabled(tester, 'Continue'), isTrue);
    });

    testWidgets('two quick taps on Replace open one rights box', (
      tester,
    ) async {
      final script = _Script();
      await _start(tester, script);
      await _choose(tester, find.text('Choose video').first);
      final replace = find.text('Replace');
      final centre = tester.getCenter(replace);
      await tester.tapAt(centre);
      await tester.tapAt(centre);
      await tester.pumpAndSettle();
      expect(find.byType(BottomSheet), findsOneWidget);
    });
  });

  group('D2: two activations before the next frame', () {
    // What a fast double click does on the web when a screen reader is on: the semantics
    // action arrives twice, and no hit test stands between the two.
    for (final label in ['Continue', 'Cancel']) {
      testWidgets('on "$label" close the rights box and nothing more', (
        tester,
      ) async {
        final handle = tester.ensureSemantics();
        final script = _Script();
        await _start(tester, script);
        await _tap(tester, find.text('Choose video').first);
        await _tap(tester, _sheetCheckbox);
        final button = find.semantics.byLabel(label);
        tester.semantics.tap(button.last);
        tester.semantics.tap(button.last);
        await tester.pumpAndSettle();
        expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
        expect(script.picks, label == 'Continue' ? 1 : 0);
        handle.dispose();
      });
    }

    testWidgets('on Back go one step only, while the browser is still moving', (
      tester,
    ) async {
      final history = _History()..slow = true;
      final script = _Script();
      await _start(tester, script, history: history);
      await _toConfirm(tester, script);
      final back = find.widgetWithText(OutlinedButton, 'Back');
      await tester.tap(back);
      await tester.tap(back);
      history.arrive();
      await tester.pumpAndSettle();
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      // And the next press works again.
      await tester.tap(find.widgetWithText(OutlinedButton, 'Back'));
      history.arrive();
      await tester.pumpAndSettle();
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
    });
  });

  // PROMPT 10 / W4: the browser's Forward can land on the entry of a step that can no longer
  // be shown. Left there, the next Back presses change nothing on screen.
  group('W4: the browser Forward', () {
    testWidgets('into a step without videos is walked back at once', (
      tester,
    ) async {
      // As after leaving the flow and pressing Forward once: an empty session on the first
      // entry, with the entries of the closed session still ahead of it.
      final history = _History()..entries.addAll([1, 2]);
      await _start(tester, _Script(), history: history);
      for (final steps in [1, 2]) {
        history.go(steps);
        await tester.pumpAndSettle();
        expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
        expect(
          history.at,
          0,
          reason: 'Forward $steps left a Back press unused',
        );
      }
    });

    testWidgets('to Confirm while a replacement is open stays on Review', (
      tester,
    ) async {
      final history = _History();
      final script = _Script();
      await _start(tester, script, history: history);
      await _toConfirm(tester, script);
      await _tap(tester, find.widgetWithText(OutlinedButton, 'Back'));
      script.next[VideoRole.personal]!.add(
        const PickFailed(RejectionReason.accessDenied),
      );
      await _choose(tester, find.text('Replace').first);
      history.go(1);
      await tester.pumpAndSettle();
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      expect(history.depth, 1);
      // Once the choice is made, the same Forward works.
      await _tap(tester, find.text('Keep current video'));
      history.go(1);
      await tester.pumpAndSettle();
      expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
    });
  });

  group('B5: a recovered pick', () {
    testWidgets('asks which video it is and for the rights', (tester) async {
      final script = _Script()
        ..lost = const Picked(
          LocalMediaRef(path: '/cache/lost.mp4', ownedByArty: true),
        );
      await _start(tester, script);
      await tester.pumpAndSettle();
      expect(find.textContaining('Which video is it?'), findsOneWidget);
      await _choose(tester, find.text("It's the reference"));
      expect(find.textContaining('Which video is it?'), findsNothing);
      expect(find.text('Still missing: Your video.'), findsOneWidget);
    });
  });

  group('B7: one clip\'s questions at a time', () {
    int openGroups() =>
        find.textContaining('quality questions').evaluate().length;

    testWidgets('opening another folds the open one, and back', (tester) async {
      final script = _Script();
      await _start(tester, script, size: const Size(390, 844));
      await _toReview(tester, script);
      expect(openGroups(), 1);
      // Answer ahead: open the reference while the first clip is unfinished.
      await _tap(tester, find.text('Answer questions'));
      expect(openGroups(), 1);
      expect(find.text('Reference video: quality questions'), findsOneWidget);
      // The first one can be opened again: neither is locked.
      await _tap(tester, find.text('Answer questions'));
      expect(openGroups(), 1);
      expect(find.text('Your video: quality questions'), findsOneWidget);
      await _answer(tester, 3);
      expect(find.text('Reference video: quality questions'), findsOneWidget);
      expect(openGroups(), 1);
    });

    testWidgets('editing a finished clip keeps it open', (tester) async {
      final script = _Script();
      await _start(tester, script);
      await _toReview(tester, script);
      await _answer(tester, 3);
      await _tap(tester, find.text('Edit answers'));
      expect(openGroups(), 1);
      expect(find.text('Your video: quality questions'), findsOneWidget);
      await _tap(tester, find.widgetWithText(ChoiceChip, 'Not sure').last);
      expect(find.text('Your video: quality questions'), findsOneWidget);
      await _tap(tester, find.text('Hide answers'));
      expect(find.text('Reference video: quality questions'), findsOneWidget);
    });

    testWidgets('a wide screen follows the same rule', (tester) async {
      final script = _Script();
      await _start(tester, script, size: const Size(1366, 768));
      await _toReview(tester, script);
      await _tap(tester, find.text('Answer questions'));
      expect(openGroups(), 1);
    });
  });

  group('C3: what a video\'s state says', () {
    testWidgets('a short clip is ready with suggestions, not a problem', (
      tester,
    ) async {
      final script = _Script()..durationMs = 8000;
      await _start(tester, script);
      await _toConfirm(tester, script);
      expect(find.text('Ready with suggestions'), findsNWidgets(2));
      expect(find.text('Needs attention'), findsNothing);
      expect(find.text('Action required'), findsNothing);
    });

    testWidgets('an answer that blocks asks for action', (tester) async {
      final script = _Script();
      await _start(tester, script);
      await _toReview(tester, script);
      await _tap(tester, find.widgetWithText(ChoiceChip, 'No').first);
      expect(find.text('Action required'), findsOneWidget);
    });

    testWidgets('a statement about both videos is written in the plural', (
      tester,
    ) async {
      final script = _Script();
      await _start(tester, script);
      await _toReview(tester, script);
      // The open group's questions in order: one person Yes, whole body No, light Yes.
      for (var clip = 0; clip < 2; clip++) {
        await _tap(tester, find.widgetWithText(ChoiceChip, 'Yes').at(0));
        await _tap(tester, find.widgetWithText(ChoiceChip, 'No').at(1));
        await _tap(tester, find.widgetWithText(ChoiceChip, 'Yes').at(2));
      }
      await _tap(tester, _primary('Continue'));
      expect(find.text('Both videos'), findsOneWidget);
      expect(find.textContaining('not visible in both videos'), findsOneWidget);
    });
  });

  group('C6: a screen reader', () {
    testWidgets(
      'hears the step and the skill, and which video a button is for',
      (tester) async {
        final handle = tester.ensureSemantics();
        final script = _Script();
        await _start(tester, script);
        expect(
          find.bySemanticsLabel(
            'Step 1 of 3: Add videos. Skill: Basic shooting',
          ),
          findsOneWidget,
        );
        await _toReview(tester, script);
        for (final label in [
          'Replace: Your video',
          'Replace: Reference video',
          'Remove: Your video',
          'Preview: Reference video',
          'Answer questions: Reference video',
        ]) {
          expect(find.bySemanticsLabel(label), findsOneWidget, reason: label);
        }
        handle.dispose();
      },
    );

    for (final brightness in Brightness.values) {
      testWidgets('finds every target large enough (${brightness.name})', (
        tester,
      ) async {
        final handle = tester.ensureSemantics();
        final script = _Script();
        await _start(tester, script, brightness: brightness);
        await _toReview(tester, script);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
        await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        await expectLater(tester, meetsGuideline(textContrastGuideline));
        handle.dispose();
      });
    }
  });

  group('C7: what is missing on the first step', () {
    testWidgets('both, then only the one still missing', (tester) async {
      final script = _Script();
      await _start(tester, script);
      expect(find.text('Add both videos to continue.'), findsOneWidget);
      await _choose(tester, find.text('Choose video').first);
      expect(find.text('Still missing: Reference video.'), findsOneWidget);
    });

    testWidgets('a new step starts at its top', (tester) async {
      final script = _Script();
      await _start(tester, script, size: const Size(320, 568), scale: 2);
      await _choose(tester, find.text('Choose video').first);
      await _choose(tester, find.text('Choose video'));
      await tester.drag(
        find.byType(SingleChildScrollView),
        const Offset(0, -3000),
      );
      await tester.pumpAndSettle();
      await _tap(tester, _primary('Continue'));
      final page = tester.state<ScrollableState>(
        find
            .descendant(
              of: find.byType(SingleChildScrollView),
              matching: find.byType(Scrollable),
            )
            .first,
      );
      expect(page.position.pixels, 0);
    });
  });

  group('C1: "Still needed" keeps clear of the bar', () {
    for (final (size, scale) in [
      (const Size(320, 568), 1.0),
      (const Size(390, 844), 1.0),
      (const Size(430, 932), 1.0),
      (const Size(820, 1180), 1.0),
      (const Size(1366, 768), 1.0),
      (const Size(390, 844), 2.0),
      (const Size(844, 390), 1.0),
      (const Size(320, 568), 2.0),
    ]) {
      testWidgets('${size.width.toInt()}x${size.height.toInt()} at ${scale}x', (
        tester,
      ) async {
        final script = _Script();
        await _start(tester, script, size: size, scale: scale);
        await _toConfirm(tester, script);
        await _tap(tester, _primary('Prepare for analysis'));
        final box = tester.getRect(
          find
              .ancestor(
                of: find.text('Still needed'),
                matching: find.byType(Container),
              )
              .first,
        );
        final page = tester.getRect(find.byType(SingleChildScrollView));
        // The bar (or, on a short screen, the button that scrolls with the page).
        final button = tester.getRect(_primary('Prepare for analysis'));
        final short = size.height / scale < 400;
        if (short) {
          expect(button.top - box.bottom, greaterThanOrEqualTo(12));
        } else {
          final gap = page.bottom - box.bottom;
          final scrolls =
              tester
                  .state<ScrollableState>(
                    find
                        .descendant(
                          of: find.byType(SingleChildScrollView),
                          matching: find.byType(Scrollable),
                        )
                        .first,
                  )
                  .position
                  .maxScrollExtent >
              0;
          if (box.height + 16 <= page.height) {
            expect(gap, greaterThanOrEqualTo(12), reason: 'gap $gap');
            // A page that has to scroll leaves no more room than that under the box.
            if (scrolls) {
              expect(gap, lessThanOrEqualTo(24), reason: 'gap $gap');
            }
            expect(box.top, greaterThanOrEqualTo(page.top));
          } else {
            // Longer than the room: its heading is shown and the rest scrolls.
            expect(box.top, closeTo(page.top, 1));
          }
        }
        expect(find.text('Still needed').hitTestable(), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('B6: Back', () {
    // PROMPT 09 moved the parent of the flow from Home to the Analyze tab.
    testWidgets('an address opened directly has a way back to Analyze', (
      tester,
    ) async {
      final script = _Script();
      await _start(tester, script);
      await _tap(tester, find.byType(BackButton));
      expect(find.text('Choose your analysis mode'), findsOneWidget);
      await _tap(tester, find.byKey(const ValueKey('tab-home')));
      expect(find.text('Analyze technique'), findsOneWidget);
    });

    testWidgets('from Home there is one Analyze tab under the flow', (
      tester,
    ) async {
      final script = _Script();
      await pumpArty(tester, overrides: script.overrides);
      await openVideoInput(tester);
      await _tap(tester, find.byType(BackButton));
      expect(find.text('Choose your analysis mode'), findsOneWidget);
      expect(find.byType(BackButton), findsNothing);
    });

    testWidgets('steps are written to the browser history and follow it', (
      tester,
    ) async {
      final history = _History();
      final script = _Script();
      await _start(tester, script, history: history);
      await _toConfirm(tester, script);
      expect(history.entries, [0, 1, 2]);
      history.go(-1); // the browser's Back button
      await tester.pumpAndSettle();
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      expect(find.text('All 3 questions answered'), findsNWidgets(2));
      history.go(1); // Forward
      await tester.pumpAndSettle();
      expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
      // The app's own Back walks the same entries instead of adding new ones.
      await _tap(tester, find.widgetWithText(OutlinedButton, 'Back'));
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      await _tap(tester, find.byType(BackButton));
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      expect(history.at, 0);
      expect(history.entries, [0, 1, 2]);
    });

    testWidgets('removing a clip winds the history back with the step', (
      tester,
    ) async {
      final history = _History();
      final script = _Script();
      await _start(tester, script, history: history);
      await _toReview(tester, script);
      expect(history.at, 1);
      await _tap(tester, find.text('Remove').first);
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      expect(history.at, 0);
    });
  });
}
