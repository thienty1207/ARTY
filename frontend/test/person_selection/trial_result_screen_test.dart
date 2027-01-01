// The result screen of the trial: what it says of each clip, in words and to a screen reader.
// Sizes, targets, focus order and page fill are tested with its preview states.
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/preview/person_selection_results.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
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
  knee: AngleReading.missing(MissingReason.noKickSeen),
  hip: AngleReading.missing(MissingReason.noKickSeen),
  trunk: AngleReading.missing(MissingReason.noKickSeen),
);

/// A kick as supported by the movement: [leg] is named and the angles are read.
ClipSummary _kick({
  VideoRole role = VideoRole.personal,
  BodySide leg = BodySide.left,
  bool otherFoot = false,
}) => ClipSummary(
  role: role,
  isPartial: false,
  measured: _measured.measured,
  total: _measured.total,
  framesWithPerson: 3,
  frames: 4,
  markedAt: _measured.markedAt,
  kickingLeg: leg,
  legMissing: null,
  otherFootThanNamed: otherFoot,
  phases: _measured.phases,
  knee: _measured.knee,
  hip: _measured.hip,
  trunk: _measured.trunk,
);

/// No leg and no value at the mark, all for [reason].
ClipSummary _without(MissingReason reason, {bool marked = true}) => ClipSummary(
  role: VideoRole.personal,
  isPartial: false,
  measured: _measured.measured,
  total: _measured.total,
  framesWithPerson: 3,
  frames: 4,
  markedAt: marked ? _measured.markedAt : null,
  kickingLeg: null,
  legMissing: reason,
  phases: [
    for (final name in TrialPhaseName.values)
      PhaseReading(name, missing: reason),
  ],
  knee: AngleReading.missing(reason),
  hip: AngleReading.missing(reason),
  trunk: AngleReading.missing(reason),
);

/// The words of a state: which are on the screen, in English and in Vietnamese.
typedef _State = ({
  String name,
  ClipSummary clip,
  List<String> en,
  List<String> vi,
});

const _supportedEn =
    'The movement around this moment looks like a kick. ARTY does not see the '
    'ball.';
const _supportedVi =
    'Chuyển động quanh lúc này giống một cú đá. ARTY không nhận ra quả bóng.';

/// A state without a leg: its reason stands under the leg, once under the angles and once under the
/// phases.
_State _refused(
  String name,
  MissingReason reason,
  String en,
  String vi, {
  bool mayBeWrong = true,
}) => (
  name: name,
  clip: _without(reason),
  en: [
    'You marked ball contact at 2.00 s',
    'Kicking leg: not known',
    en,
    'Angles at the frame you marked',
    'Not measured. $en',
    'Not found. $en',
    if (mayBeWrong)
      'No kick could be made out at the marked moment. The mark may be wrong.',
  ],
  vi: [
    'Bạn đánh dấu lúc chạm bóng ở 2,00 giây',
    'Chân đá: chưa xác định',
    vi,
    'Góc tại khung hình bạn đánh dấu',
    'Không đo được. $vi',
    'Không tìm được. $vi',
    if (mayBeWrong)
      'Không nhận ra được cú đá tại lúc bạn đánh dấu. Có thể lúc đánh dấu chưa '
          'đúng.',
  ],
);

const _dependsEn =
    'The leg moves very fast here. A mark one frame off can change the angle of '
    'the kicking knee by tens of degrees.';
const _dependsVi =
    'Lúc này chân vung rất nhanh. Chỉ cần đánh dấu lệch một khung hình, góc gối '
    'chân đá có thể đổi tới vài chục độ.';

final _states = <_State>[
  (
    name: 'a kick',
    clip: _kick(),
    en: [
      'You marked ball contact at 2.00 s',
      _supportedEn,
      'Kicking leg: left',
      '152°',
    ],
    vi: [
      'Bạn đánh dấu lúc chạm bóng ở 2,00 giây',
      _supportedVi,
      'Chân đá: trái',
      '152°',
    ],
  ),
  (
    name: 'the other foot',
    clip: _kick(leg: BodySide.right, otherFoot: true),
    en: [
      _supportedEn,
      'Kicking leg: right',
      'You chose left as your dominant foot. In this video ARTY sees the right '
          'leg kicking.',
      _dependsEn,
    ],
    vi: [
      _supportedVi,
      'Chân đá: phải',
      'Bạn đã chọn chân thuận là chân trái. Trong video này, ARTY thấy chân đá '
          'là chân phải.',
      _dependsVi,
    ],
  ),
  (
    name: 'the reference',
    clip: _kick(role: VideoRole.reference, leg: BodySide.right),
    en: [_supportedEn, 'Kicking leg: right'],
    vi: [_supportedVi, 'Chân đá: phải'],
  ),
  _refused(
    'walking',
    MissingReason.noKickSeen,
    'No movement could clearly be seen as a kick.',
    'Không thấy rõ chuyển động nào giống cú đá.',
  ),
  _refused(
    'a mark elsewhere',
    MissingReason.markDoesNotFit,
    'The marked moment does not fit the movement.',
    'Lúc đã đánh dấu không khớp với chuyển động.',
  ),
  _refused(
    'several movements',
    MissingReason.severalKicks,
    'Several fast movements look alike, so it is not known which one is the '
        'kick.',
    'Có nhiều đoạn chuyển động nhanh giống nhau, nên không biết đoạn nào là cú '
        'đá.',
  ),
  _refused(
    'a leg not seen',
    MissingReason.legsNotSeen,
    'Around the marked moment both legs were not seen long enough, or the video '
        'starts too close to it.',
    'Quanh lúc đánh dấu không thấy đủ cả hai chân, hoặc video bắt đầu quá sát '
        'lúc đó.',
    mayBeWrong: false,
  ),
  (
    name: 'no mark',
    clip: _without(MissingReason.notMarked, marked: false),
    en: [
      'Ball contact was not marked.',
      'Kicking leg: not known',
      'Not measured. Ball contact was not marked.',
    ],
    vi: [
      'Chưa đánh dấu lúc chạm bóng.',
      'Chân đá: chưa xác định',
      'Không đo được. Chưa đánh dấu lúc chạm bóng.',
    ],
  ),
];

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
  test(
    'the preview shows a kick, the other foot, walking and a mark elsewhere',
    () {
      final kick = previewTrialResult(PersonScenario.resultBoth).personal!;
      expect((kick.kickingLeg != null, kick.otherFootThanNamed), (true, false));
      expect(
        previewTrialResult(PersonScenario.resultPartial)
            .personal!
            .otherFootThanNamed,
        isTrue,
      );
      final refused = previewTrialResult(PersonScenario.resultManyMissing);
      expect(
        [
          for (final clip in [refused.personal!, refused.reference!])
            (clip.kickingLeg, clip.legMissing, clip.knee.degrees),
        ],
        [
          (null, MissingReason.noKickSeen, null),
          (null, MissingReason.markDoesNotFit, null),
        ],
      );
    },
  );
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
      'You marked ball contact at 2.00 s',
      _supportedEn,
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
    // The three angles share one reason, said once.
    expect(
      find.text('Not measured. No movement could clearly be seen as a kick.'),
      findsOneWidget,
    );
    expect(find.text('Knee of the kicking leg'), findsNothing);
    expect(
      find.text('How often the person was seen is not known.'),
      findsOneWidget,
    );
    expect(find.text('Kicking leg: not known'), findsOneWidget);
    expect(find.text('Only part of the video was measured.'), findsOneWidget);
    // The four phases share one reason, said once.
    expect(
      find.text('Not found. No movement could clearly be seen as a kick.'),
      findsOneWidget,
    );
    expect(find.textContaining('The mark may be wrong.'), findsOneWidget);
    expect(find.textContaining('looks like a kick'), findsNothing);
  });

  testWidgets('angles missing for different reasons are said one by one', (
    tester,
  ) async {
    await _pump(
      tester,
      const TrialSummary(
        personal: ClipSummary(
          role: VideoRole.personal,
          isPartial: false,
          measured: Duration(seconds: 3),
          total: Duration(seconds: 3),
          framesWithPerson: 3,
          frames: 4,
          markedAt: Duration(milliseconds: 2000),
          kickingLeg: BodySide.left,
          legMissing: null,
          phases: [],
          knee: AngleReading.degrees(152),
          hip: AngleReading.missing(MissingReason.bodyNotSeen),
          trunk: AngleReading.missing(MissingReason.bodyNotSeen),
        ),
      ),
    );
    expect(find.text('152°'), findsOneWidget);
    expect(
      find.text(
        'Not measured. The body parts needed could not be seen clearly.',
      ),
      findsNWidgets(2),
    );
  });

  for (final language in ['en', 'vi']) {
    for (final (screen, size, textScale) in [
      ('a small phone with large text', const Size(320, 568), 2.0),
      ('a tablet', const Size(1024, 768), 1.0),
    ]) {
      testWidgets('$language, $screen: every state says its words and fits', (
        tester,
      ) async {
        for (final state in _states) {
          final own = state.clip.role == VideoRole.personal;
          await pumpPersonScreen(
            tester,
            TrialResultScreen(
              key: ValueKey(state.name),
              texts: proposedPersonSelectionTexts(Locale(language)),
              summary: own
                  ? TrialSummary(personal: state.clip)
                  : TrialSummary(reference: state.clip),
              onChooseAgain: (_) {},
              onDone: () {},
            ),
            size: size,
            textScale: textScale,
            locale: Locale(language),
          );
          for (final words in language == 'en' ? state.en : state.vi) {
            expect(find.text(words), findsOneWidget, reason: state.name);
          }
          final refused = state.clip.kickingLeg == null;
          expect(
            find.textContaining('°'),
            refused ? findsNothing : findsWidgets,
            reason: state.name,
          );
          expect(tester.takeException(), isNull, reason: state.name);
        }
      });
    }
  }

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
