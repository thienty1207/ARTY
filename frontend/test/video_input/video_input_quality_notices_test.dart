import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/presentation/quality_notices.dart';
import 'package:arty/features/video_input/presentation/video_widgets.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 07 / C1-C3. Quality statements are grouped by the video they are about on Confirm,
/// kept clear of the "Edit answers" button on Review, and the three parts of the flow share one
/// column on a wide screen. Geometry is measured, not just looked up by text.

const _short = QualityFlag(
  QualityFlagCode.shorterThanRecommended,
  FlagSeverity.warning,
  FlagSource.measured,
);
const _lowMeasured = QualityFlag(
  QualityFlagCode.lowLightMeasured,
  FlagSeverity.warning,
  FlagSource.measured,
);
const _lowReported = QualityFlag(
  QualityFlagCode.lowLightReported,
  FlagSeverity.warning,
  FlagSource.userReported,
);

/// One clip of the scripted flow: how long it is, how bright it is and what the user answers to
/// the three questions (single person, whole body, light).
class _Clip {
  const _Clip({this.ms = 12000, this.luma = 0.5, this.answers = _yes3});

  final int ms;
  final double luma;
  final List<String> answers;
}

const _yes3 = ['Yes', 'Yes', 'Yes'];

List<Override> _overrides(_Clip personal, _Clip reference) {
  var n = 0;
  _Clip of(String path) => path.contains('personal') ? personal : reference;
  return [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        onPick: (role) async => Picked(
          LocalMediaRef(
            path: '/cache/${role.name}_${n++}.mp4',
            ownedByArty: true,
          ),
        ),
      ),
    ),
    mediaProbeProvider.overrideWithValue(
      FakeMediaProbe(
        onProbe: (media, id) async => ProbeSucceeded(
          syntheticMetadata(durationMs: of(media.path).ms),
          thumbnail: const ThumbnailRef(
            width: 90,
            height: 160,
            synthetic: true,
          ),
        ),
        onBrightness: (media) async => of(media.path).luma,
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

Future<void> _addClips(
  WidgetTester tester, {
  String yes = 'Choose video',
}) async {
  for (var i = 0; i < 2; i++) {
    await _tap(tester, find.text(yes).first);
    await _tap(tester, _sheetCheckbox);
    await _tap(
      tester,
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.widgetWithText(FilledButton, 'Continue'),
      ),
    );
  }
}

/// Answers the three questions of the clip that is open, in order, with the given labels.
Future<void> _answer(WidgetTester tester, List<String> answers) async {
  for (var q = 0; q < 3; q++) {
    await _tap(
      tester,
      find.descendant(
        of: find.byType(QualityQuestion).at(q),
        matching: find.widgetWithText(ChoiceChip, answers[q]),
      ),
    );
  }
}

/// Real flow from the route to the Review step with both clips' questions answered.
Future<void> _toReview(
  WidgetTester tester, {
  _Clip personal = const _Clip(),
  _Clip reference = const _Clip(),
  Size size = const Size(390, 844),
  double scale = 1,
  Locale locale = const Locale('en'),
}) async {
  await pumpArty(
    tester,
    route: '/analysis/new',
    size: size,
    textScale: scale,
    locale: locale,
    overrides: _overrides(personal, reference),
  );
  await _addClips(
    tester,
    yes: locale.languageCode == 'vi' ? 'Chọn video' : 'Choose video',
  );
  await _tap(
    tester,
    find.widgetWithText(
      FilledButton,
      locale.languageCode == 'vi' ? 'Tiếp tục' : 'Continue',
    ),
  );
  await _answer(tester, personal.answers);
  await _answer(tester, reference.answers);
}

Future<void> _toConfirm(
  WidgetTester tester, {
  _Clip personal = const _Clip(),
  _Clip reference = const _Clip(),
  String angle = 'Yes',
  bool consent = false,
  bool fill = true,
  Size size = const Size(390, 844),
  double scale = 1,
}) async {
  await _toReview(
    tester,
    personal: personal,
    reference: reference,
    size: size,
    scale: scale,
  );
  await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));
  expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
  if (!fill) return;
  await _tap(tester, find.text('Right'));
  final angleChip = find.descendant(
    of: find
        .ancestor(
          of: find.text('Were both clips filmed from a similar angle?'),
          matching: find.byType(Material),
        )
        .first,
    matching: find.widgetWithText(ChoiceChip, angle),
  );
  await _tap(tester, angleChip);
  // Brightness is only measured after the user allows processing.
  if (consent) await _tap(tester, find.byType(SwitchListTile));
}

Finder _notices() => find.byType(Notice);

String _title(WidgetTester t, Finder notice) => t
    .widgetList<Text>(find.descendant(of: notice, matching: find.byType(Text)))
    .map((x) => x.data)
    .whereType<String>()
    .join(' | ');

void main() {
  failOnMissedTaps();

  group('groupQualityFlags (pure)', () {
    test('both clips carry the same statement: one notice, scope both', () {
      final out = groupQualityFlags(personal: [_short], reference: [_short]);
      expect(out, hasLength(1));
      expect(out.single.scope, QualityScope.both);
      expect(out.single.flag, _short);
    });

    test('only the user clip: scope personal', () {
      final out = groupQualityFlags(personal: [_short], reference: const []);
      expect(out.single.scope, QualityScope.personal);
    });

    test('only the reference clip: scope reference', () {
      final out = groupQualityFlags(personal: const [], reference: [_short]);
      expect(out.single.scope, QualityScope.reference);
    });

    test('different statements stay apart, in the order first seen', () {
      final out = groupQualityFlags(
        personal: [_short],
        reference: [_lowReported],
      );
      expect(out.map((n) => (n.flag.code, n.scope)), [
        (QualityFlagCode.shorterThanRecommended, QualityScope.personal),
        (QualityFlagCode.lowLightReported, QualityScope.reference),
      ]);
    });

    test(
      'same code but another source is never merged (measured vs reported)',
      () {
        const reportedShort = QualityFlag(
          QualityFlagCode.shorterThanRecommended,
          FlagSeverity.warning,
          FlagSource.userReported,
        );
        final out = groupQualityFlags(
          personal: [_short],
          reference: [reportedShort],
        );
        expect(out, hasLength(2));
        expect(out[0].scope, QualityScope.personal);
        expect(out[1].scope, QualityScope.reference);
        expect(out.map((n) => n.flag.source).toSet(), {
          FlagSource.measured,
          FlagSource.userReported,
        });
      },
    );

    test('same code and source but another severity is never merged', () {
      const info = QualityFlag(
        QualityFlagCode.shorterThanRecommended,
        FlagSeverity.info,
        FlagSource.measured,
      );
      expect(
        groupQualityFlags(personal: [_short], reference: [info]),
        hasLength(2),
      );
    });

    test('session statements keep their own scope and never join a clip', () {
      const angle = QualityFlag(
        QualityFlagCode.angleMismatchReported,
        FlagSeverity.warning,
        FlagSource.userReported,
      );
      final out = groupQualityFlags(
        personal: [_short],
        reference: [_short],
        session: [angle],
      );
      expect(out.map((n) => n.scope), [
        QualityScope.both,
        QualityScope.session,
      ]);
    });

    test('nothing in, nothing out; every input flag is represented once', () {
      expect(
        groupQualityFlags(personal: const [], reference: const []),
        isEmpty,
      );
      final p = List<QualityFlag>.unmodifiable([_short, _lowMeasured, _short]);
      final r = List<QualityFlag>.unmodifiable([_lowMeasured, _lowReported]);
      final out = groupQualityFlags(personal: p, reference: r);
      expect(out.map((n) => n.flag).toSet(), {
        _short,
        _lowMeasured,
        _lowReported,
      });
      expect(out, hasLength(3));
      // The inputs are untouched (they are unmodifiable, so a write would have thrown).
      expect(p, hasLength(3));
      expect(r, hasLength(2));
    });
  });

  group('Confirm names the video each warning is about', () {
    const shortClip = _Clip(ms: 2800);

    testWidgets('two clips of 2.8 s: one merged notice, "Both videos"', (
      tester,
    ) async {
      await _toConfirm(tester, personal: shortClip, reference: shortClip);
      expect(find.textContaining('Shorter than 10 seconds'), findsOneWidget);
      expect(find.text('Both videos'), findsOneWidget);
      expect(_notices(), findsOneWidget);
      expect(find.text('Measured'), findsOneWidget);
    });

    testWidgets('only the user clip is short: titled "Your video"', (
      tester,
    ) async {
      await _toConfirm(tester, personal: shortClip);
      expect(find.textContaining('Shorter than 10 seconds'), findsOneWidget);
      expect(
        find.descendant(of: _notices(), matching: find.text('Your video')),
        findsOneWidget,
      );
      expect(find.text('Both videos'), findsNothing);
    });

    testWidgets('only the reference clip is short: titled "Reference video"', (
      tester,
    ) async {
      await _toConfirm(tester, reference: shortClip);
      expect(
        find.descendant(of: _notices(), matching: find.text('Reference video')),
        findsOneWidget,
      );
      expect(find.text('Both videos'), findsNothing);
    });

    testWidgets('different warnings: each one under its own video', (
      tester,
    ) async {
      await _toConfirm(
        tester,
        personal: shortClip,
        reference: const _Clip(ms: 45000),
      );
      expect(_notices(), findsNWidgets(2));
      final first = _title(tester, _notices().at(0));
      final second = _title(tester, _notices().at(1));
      expect(first, contains('Your video'));
      expect(first, contains('Shorter than 10 seconds'));
      expect(second, contains('Reference video'));
      expect(second, contains('Longer than 30 seconds'));
    });

    testWidgets(
      'measured and reported light stay two notices with their sources',
      (tester) async {
        await _toConfirm(
          tester,
          personal: const _Clip(luma: 0.05),
          reference: const _Clip(answers: ['Yes', 'Yes', 'No']),
          consent: true,
        );
        expect(_notices(), findsNWidgets(2));
        final first = _title(tester, _notices().at(0));
        final second = _title(tester, _notices().at(1));
        expect(first, allOf(contains('Measured'), contains('Your video')));
        expect(
          second,
          allOf(contains('You reported'), contains('Reference video')),
        );
      },
    );

    testWidgets('a session-level warning is not given to either video', (
      tester,
    ) async {
      await _toConfirm(tester, angle: 'No');
      expect(_notices(), findsOneWidget);
      final text = _title(tester, _notices());
      expect(text, contains('The two videos compared'));
      expect(text, isNot(contains('Your video')));
      expect(text, isNot(contains('Reference video')));
      expect(text, contains('You reported'));
    });

    testWidgets('mixed: clip warnings and a session warning together', (
      tester,
    ) async {
      await _toConfirm(
        tester,
        personal: shortClip,
        reference: shortClip,
        angle: 'Not sure',
      );
      expect(_notices(), findsNWidgets(2));
      expect(_title(tester, _notices().at(0)), contains('Both videos'));
      expect(
        _title(tester, _notices().at(1)),
        contains('The two videos compared'),
      );
    });

    testWidgets('no warning at all says so', (tester) async {
      await _toConfirm(tester);
      expect(_notices(), findsNothing);
      expect(find.text('No problems found.'), findsOneWidget);
    });

    testWidgets('Vietnamese titles', (tester) async {
      await _toConfirm(tester, personal: shortClip, reference: shortClip);
      // Same flow, then switch the platform language to Vietnamese and read the same notice.
      tester.platformDispatcher.localesTestValue = [const Locale('vi')];
      await tester.pumpAndSettle();
      expect(find.text('Cả hai video'), findsOneWidget);
      expect(find.textContaining('Ngắn hơn 10 giây'), findsOneWidget);
      expect(_notices(), findsOneWidget);
    });
  });

  group('Review keeps a warning clear of "Edit answers"', () {
    Rect rect(WidgetTester t, Finder f) => t.getRect(f);

    testWidgets('folded: 12 dp between the button and the first warning', (
      tester,
    ) async {
      await _toReview(
        tester,
        personal: const _Clip(ms: 2800),
        reference: const _Clip(ms: 2800),
      );
      expect(find.text('Edit answers'), findsNWidgets(2));
      final button = rect(
        tester,
        find.widgetWithText(OutlinedButton, 'Edit answers').first,
      );
      final notice = rect(tester, _notices().first);
      expect(notice.top - button.bottom, Space.m);
      expect(notice.overlaps(button), isFalse);
    });

    testWidgets(
      'folded: 8 dp between two warnings, 16 dp (the card padding) below the last',
      (tester) async {
        // Short clip + "not sure" about the light: two warnings, both listed while folded.
        await _toReview(
          tester,
          personal: const _Clip(ms: 2800, answers: ['Yes', 'Yes', 'Not sure']),
        );
        final firstTwo = [_notices().at(0), _notices().at(1)];
        final a = rect(tester, firstTwo[0]);
        final b = rect(tester, firstTwo[1]);
        expect(b.top - a.bottom, Space.s);
        final card = find
            .ancestor(of: firstTwo[1], matching: find.byType(Container))
            .first;
        expect(
          rect(tester, card).bottom - b.bottom,
          Space.l + 1,
          reason: "padding + 1 dp border",
        );
      },
    );

    testWidgets('folded without a warning adds no extra height', (
      tester,
    ) async {
      await _toReview(tester);
      expect(_notices(), findsNothing);
      final button = rect(
        tester,
        find.widgetWithText(OutlinedButton, 'Edit answers').first,
      );
      final card = find
          .ancestor(
            of: find.widgetWithText(OutlinedButton, 'Edit answers').first,
            matching: find.byType(Container),
          )
          .first;
      expect(
        rect(tester, card).bottom - button.bottom,
        Space.l + 1,
        reason: "padding + 1 dp border",
      );
    });

    testWidgets(
      'open: a warning sits Space.m under its own answer, and Space.m above the next question',
      (tester) async {
        await _toReview(
          tester,
          personal: const _Clip(answers: ['No', 'Yes', 'Yes']),
        );
        // The personal clip is complete and folded now; open it by hand to read the open layout.
        await _tap(tester, find.text('Edit answers').first);
        expect(find.text('Hide answers'), findsOneWidget);
        final noticeFinder = _notices().first;
        final notice = rect(tester, noticeFinder);
        final firstQuestion = rect(tester, find.byType(QualityQuestion).first);
        final secondQuestion = rect(tester, find.byType(QualityQuestion).at(1));
        // QualityQuestion's own bottom padding is Space.m, so measure to its chips.
        final chips = rect(
          tester,
          find
              .descendant(
                of: find.byType(QualityQuestion).first,
                matching: find.byType(ChoiceChip),
              )
              .last,
        );
        expect(notice.top - chips.bottom, greaterThanOrEqualTo(Space.m));
        expect(notice.overlaps(chips), isFalse);
        expect(firstQuestion.bottom, lessThanOrEqualTo(notice.top));
        expect(secondQuestion.top - notice.bottom, Space.m);
      },
    );

    for (final scale in [1.0, 2.0]) {
      testWidgets('folded gap holds at text ${scale}x and at 320x568', (
        tester,
      ) async {
        await _toReview(
          tester,
          size: const Size(320, 568),
          scale: scale,
          personal: const _Clip(ms: 2800),
        );
        final button = tester.getRect(
          find.widgetWithText(OutlinedButton, 'Edit answers').first,
        );
        final notice = tester.getRect(_notices().first);
        expect(notice.top - button.bottom, Space.m);
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('one column on a wide screen', () {
    // The progress bar, the page and the action bar share the left and right edges.
    final progress = find.byWidgetPredicate(
      (w) =>
          w is Container && w.constraints == BoxConstraints.tightFor(height: 4),
    );

    Future<void> expectAligned(WidgetTester tester, Size size) async {
      await _toReview(tester, size: size);
      Rect bar() => tester.getRect(
        find.ancestor(of: progress.first, matching: find.byType(Row)).first,
      );
      final label = tester.getRect(find.text('Step 2 of 3: Review'));
      final heading = tester.getRect(find.text('Review your videos'));
      final back = tester.getRect(find.widgetWithText(OutlinedButton, 'Back'));
      final cont = tester.getRect(
        find.widgetWithText(FilledButton, 'Continue'),
      );
      expect(
        bar().left,
        closeTo(label.left, 0.5),
        reason: 'label under progress',
      );
      expect(
        bar().left,
        closeTo(heading.left, 0.5),
        reason: 'page under progress',
      );
      expect(
        bar().left,
        closeTo(back.left, 0.5),
        reason: 'buttons under progress',
      );
      expect(bar().right, closeTo(cont.right, 0.5), reason: 'right edges');
      expect(tester.takeException(), isNull);
    }

    for (final size in [
      const Size(1920, 1080),
      const Size(1366, 768),
      const Size(820, 1180),
      const Size(390, 844),
      const Size(844, 390),
      const Size(320, 568),
    ]) {
      testWidgets(
        'header, page and buttons line up at ${size.width.toInt()}x${size.height.toInt()}',
        (tester) async {
          await expectAligned(tester, size);
        },
      );
    }

    testWidgets('on 1920 the column is not stretched to the screen edge', (
      tester,
    ) async {
      await _toReview(tester, size: const Size(1920, 1080));
      final bar = tester.getRect(
        find.ancestor(of: progress.first, matching: find.byType(Row)).first,
      );
      expect(bar.width, 960);
      expect(bar.center.dx, closeTo(960, 0.5));
    });
  });
  group('Confirm: nothing is hidden behind the action bar', () {
    // The bar is outside the scrolling page, so the page ends where the bar starts. At the end of
    // the scroll the last line of the page must be fully above the bar, at every size.
    final page = find.descendant(
      of: find.byType(SingleChildScrollView),
      matching: find.byType(Scrollable),
    );
    Finder prepare() =>
        find.widgetWithText(FilledButton, 'Prepare for analysis');

    Future<void> toEnd(WidgetTester tester) async {
      final position = tester.state<ScrollableState>(page.first).position;
      position.jumpTo(position.maxScrollExtent);
      await tester.pumpAndSettle();
    }

    for (final (size, scale) in [
      (const Size(390, 844), 1.0),
      (const Size(320, 568), 1.0),
      (const Size(320, 568), 2.0),
      (const Size(430, 932), 2.0),
      (const Size(844, 390), 1.0),
    ]) {
      testWidgets(
        'every blocker and warning can be scrolled fully into view (${size.width.toInt()}x${size.height.toInt()}, text ${scale}x)',
        (tester) async {
          await _toConfirm(
            tester,
            personal: const _Clip(ms: 2800),
            reference: const _Clip(ms: 2800),
            fill: false,
            size: size,
            scale: scale,
          );
          // Nothing chosen yet: foot, angle and consent are all missing.
          await _tap(tester, prepare());
          expect(find.text('Still needed'), findsOneWidget);
          await toEnd(tester);
          final missing = find.text('Still needed');
          final viewport = tester.getRect(page.first);
          // The last element of the page: its bottom edge is inside the viewport.
          final list = find
              .ancestor(of: missing, matching: find.byType(Container))
              .first;
          expect(
            tester.getRect(list).bottom,
            lessThanOrEqualTo(viewport.bottom),
          );
          // At 2x on a small phone the list is taller than the page: its title is then above the
          // visible part, and one scroll up brings it back.
          await tester.ensureVisible(missing);
          await tester.pumpAndSettle();
          expect(missing.hitTestable(), findsOneWidget);
          expect(tester.takeException(), isNull);
          // The warnings are reachable too.
          await tester.ensureVisible(find.text('Both videos'));
          await tester.pumpAndSettle();
          expect(find.text('Both videos').hitTestable(), findsOneWidget);
        },
      );
    }

    testWidgets('ready: no dead primary button, Back is still there', (
      tester,
    ) async {
      await _toConfirm(tester, consent: true);
      await _tap(tester, prepare());
      expect(find.text('Videos ready'), findsOneWidget);
      expect(prepare(), findsNothing);
      expect(find.widgetWithText(OutlinedButton, 'Back'), findsOneWidget);
    });
  });
}
