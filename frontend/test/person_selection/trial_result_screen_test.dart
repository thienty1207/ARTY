// The result screen of the trial: what it says of each clip, in words and to a screen reader.
// Sizes, targets, focus order and page fill are tested with its preview states.
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

const _noPhase = MissingReason.movementNotSeen;

const _measured = ClipSummary(
  role: VideoRole.personal,
  isPartial: false,
  measured: Duration(seconds: 3),
  total: Duration(seconds: 3),
  framesWithPerson: 3,
  frames: 4,
  markedAt: Duration(milliseconds: 2000),
  kickingLeg: BodySide.left,
  legMissing: null,
  phases: [
    PhaseReading(TrialPhaseName.approach, missing: _noPhase),
    PhaseReading(
      TrialPhaseName.preparation,
      start: Duration(milliseconds: 400),
      end: Duration(milliseconds: 1100),
    ),
    PhaseReading(
      TrialPhaseName.swing,
      start: Duration(milliseconds: 1100),
      end: Duration(milliseconds: 2000),
    ),
    PhaseReading(
      TrialPhaseName.followThrough,
      start: Duration(milliseconds: 2000),
      end: Duration(milliseconds: 2600),
    ),
  ],
  knee: AngleReading.degrees(152),
  hip: AngleReading.degrees(120),
  trunk: AngleReading.degrees(-12),
  methods: [(name: 'angle_2d_display_pixels', version: 1)],
);

/// Nothing to show but the reasons, and only part of the video.
const _bare = ClipSummary(
  role: VideoRole.reference,
  isPartial: true,
  measured: Duration(seconds: 2),
  total: Duration(seconds: 3),
  framesWithPerson: null,
  frames: null,
  markedAt: Duration(milliseconds: 1500),
  kickingLeg: null,
  legMissing: MissingReason.noKickSeen,
  phases: [
    PhaseReading(TrialPhaseName.approach, missing: MissingReason.noKickSeen),
    PhaseReading(TrialPhaseName.preparation, missing: MissingReason.noKickSeen),
    PhaseReading(TrialPhaseName.swing, missing: MissingReason.noKickSeen),
    PhaseReading(
      TrialPhaseName.followThrough,
      missing: MissingReason.noKickSeen,
    ),
  ],
  knee: AngleReading.missing(MissingReason.legUnknown),
  hip: AngleReading.missing(MissingReason.legUnknown),
  trunk: AngleReading.missing(MissingReason.bodyNotSeen),
);

Future<void> _pump(
  WidgetTester tester,
  TrialSummary summary, {
  Size size = const Size(390, 2400),
  void Function(VideoRole)? onChooseAgain,
  VoidCallback? onDone,
}) => pumpPersonScreen(
  tester,
  TrialResultScreen(
    texts: proposedPersonSelectionTexts(const Locale('en')),
    summary: summary,
    onChooseAgain: onChooseAgain ?? (_) {},
    onDone: onDone ?? () {},
    onBack: () {},
  ),
  size: size,
);

void main() {
  testWidgets('says it is a trial and what the angles are worth', (
    tester,
  ) async {
    await _pump(tester, const TrialSummary(personal: _measured));
    expect(find.text('Trial result'), findsOneWidget);
    expect(
      find.textContaining('not accurate enough yet to judge a movement by'),
      findsOneWidget,
    );
    expect(find.textContaining('read from the picture'), findsOneWidget);
  });

  testWidgets('shows a measured clip, each value with its unit', (
    tester,
  ) async {
    await _pump(tester, const TrialSummary(personal: _measured));
    for (final text in [
      'Your video',
      'Person seen in 75% of frames (3 of 4)',
      'Ball contact marked at 2.00 s',
      'Kicking leg: left',
      '152°',
      '120°',
      '12° to the left in the picture',
      '0.40 s to 1.10 s',
      'Not found. This movement was not seen.',
    ]) {
      expect(find.text(text), findsOneWidget, reason: text);
    }
  });

  testWidgets('a screen reader hears a name with its value and unit', (
    tester,
  ) async {
    final handle = tester.ensureSemantics();
    await _pump(tester, const TrialSummary(personal: _measured));
    for (final (name, value) in [
      ('Knee of the kicking leg', '152 degrees'),
      ('Trunk lean', '12 degrees to the left in the picture'),
      ('Swing', '1.10 s to 2.00 s'),
    ]) {
      expect(
        tester.getSemantics(find.bySemanticsLabel(name)),
        isSemantics(label: name, value: value),
      );
    }
    handle.dispose();
  });

  testWidgets('a missing value is said in words, never as a number', (
    tester,
  ) async {
    await _pump(tester, const TrialSummary(reference: _bare));
    expect(find.textContaining('°'), findsNothing);
    expect(find.textContaining('null'), findsNothing);
    expect(
      find.text('Not measured. The kicking leg is not known.'),
      findsNWidgets(2),
    );
    expect(
      find.text(
        'Not measured. The body parts needed could not be seen clearly.',
      ),
      findsOneWidget,
    );
    expect(
      find.text('How often the person was seen is not known.'),
      findsOneWidget,
    );
    expect(find.text('Kicking leg: not known'), findsOneWidget);
    expect(find.text('Only part of the video was measured.'), findsOneWidget);
    // The four phases share one reason, said once.
    expect(find.text('Not found. No kick could be seen.'), findsOneWidget);
    expect(
      find.textContaining('The marked moment may be wrong.'),
      findsOneWidget,
    );
  });

  testWidgets('a clip that was not measured says so and can be chosen again', (
    tester,
  ) async {
    final chosen = <VideoRole>[];
    var done = 0;
    await _pump(
      tester,
      const TrialSummary(personal: _measured),
      onChooseAgain: chosen.add,
      onDone: () => done++,
    );
    expect(find.text('This video was not measured.'), findsOneWidget);
    expect(find.textContaining('may be wrong'), findsNothing);
    final again = find.widgetWithText(OutlinedButton, 'Choose again');
    expect(again, findsNWidgets(2));
    await tester.tap(again.at(0));
    await tester.tap(again.at(1));
    await tester.tap(find.text('Done'));
    expect(chosen, [VideoRole.personal, VideoRole.reference]);
    expect(done, 1);
  });

  testWidgets('the versions are under details, closed at first', (
    tester,
  ) async {
    await _pump(tester, const TrialSummary(personal: _measured));
    expect(find.textContaining('angle_2d_display_pixels'), findsNothing);
    await tester.tap(find.text('Details'));
    await tester.pumpAndSettle();
    expect(find.textContaining('angle_2d_display_pixels 1'), findsOneWidget);
  });

  testWidgets('the clips are one under the other on a phone held upright, side '
      'by side on a wide page', (tester) async {
    const both = TrialSummary(personal: _measured, reference: _bare);
    await _pump(tester, both);
    var own = tester.getTopLeft(find.text('Your video'));
    var other = tester.getTopLeft(find.text('Reference video'));
    expect(other.dx, own.dx);
    expect(other.dy, greaterThan(own.dy));

    await _pump(tester, both, size: const Size(1024, 2400));
    own = tester.getTopLeft(find.text('Your video'));
    other = tester.getTopLeft(find.text('Reference video'));
    expect(other.dy, own.dy);
    expect(other.dx, greaterThan(own.dx));
  });
  for (final (language, details, licences) in [
    ('en', 'Details', 'Licences'),
    ('vi', 'Chi tiết', 'Giấy phép'),
  ]) {
    testWidgets('$language: the licences open from Details, on a small phone '
        'with large text', (tester) async {
      LicenseRegistry.reset();
      await pumpPersonScreen(
        tester,
        TrialResultScreen(
          texts: proposedPersonSelectionTexts(Locale(language)),
          summary: const TrialSummary(personal: _measured),
          onChooseAgain: (_) {},
          onDone: () {},
        ),
        size: const Size(320, 568),
        textScale: 2,
        locale: Locale(language),
      );
      expect(find.text(licences), findsNothing);
      await tester.ensureVisible(find.text(details));
      await tester.pumpAndSettle();
      await tester.tap(find.text(details));
      await tester.pumpAndSettle();
      final button = find.text(licences);
      await tester.ensureVisible(button);
      await tester.pumpAndSettle();
      expect(button.hitTestable(), findsOneWidget);
      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(find.byType(LicensePage), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
