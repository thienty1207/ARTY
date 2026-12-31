import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/preview/person_selection_fake_reader.dart';
import 'package:arty/features/preview/person_selection_preview_texts.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

class _Contact extends StatefulWidget {
  const _Contact({this.frame = 0, this.locale = const Locale('en')});

  final int frame;
  final Locale locale;

  @override
  State<_Contact> createState() => _ContactState();
}

class _ContactState extends State<_Contact> {
  late int frame = widget.frame;
  bool cantTell = false;
  final answers = <int>[];
  final clip = DrawnClipReader(
    sourceTimesUs: DrawnClipReader.evenTimes(90, 30),
    figures: (_) => const [],
  );
  int continued = 0;

  @override
  Widget build(BuildContext context) => ContactMomentScreen(
    texts: previewPersonSelectionTexts(widget.locale),
    role: VideoRole.personal,
    shown: clip.shownAt(frame),
    timeline: clip.timeline,
    selected: frame,
    aspectRatio: 1,
    cantTell: cantTell,
    onFrameChanged: (value) => setState(() => frame = value),
    onThisMoment: () => answers.add(frame),
    onCantTell: () => setState(() => cantTell = true),
    onContinue: () => continued++,
    onPickAgain: () => setState(() => cantTell = false),
  );
}

bool _on(WidgetTester tester, String tooltip) =>
    tester
        .widget<IconButton>(
          find.ancestor(
            of: find.byTooltip(tooltip),
            matching: find.byType(IconButton),
          ),
        )
        .onPressed !=
    null;

const _cantTellNote = "ARTY won't split this kick into phases.";

void main() {
  testWidgets('at the first frame only the forward step works', (tester) async {
    await pumpPersonScreen(tester, const _Contact());
    expect(find.text('When the foot meets the ball'), findsOneWidget);
    expect(_on(tester, 'Back one frame'), isFalse);
    expect(_on(tester, 'Forward one frame'), isTrue);
    expect(find.text('0.00 s'), findsOneWidget);
    await tester.tap(find.byTooltip('Forward one frame'));
    await tester.pump();
    expect(find.text('0.03 s'), findsOneWidget);
    expect(_on(tester, 'Back one frame'), isTrue);
  });

  testWidgets('at the last frame only the back step works', (tester) async {
    await pumpPersonScreen(tester, const _Contact(frame: 89));
    expect(_on(tester, 'Forward one frame'), isFalse);
    expect(find.text('2.97 s'), findsOneWidget);
    await tester.tap(find.byTooltip('Back one frame'));
    await tester.pump();
    expect(find.text('2.93 s'), findsOneWidget);
    expect(_on(tester, 'Forward one frame'), isTrue);
  });

  testWidgets('both answers reach the caller, and "I can\'t tell" says what '
      'follows', (tester) async {
    await pumpPersonScreen(tester, const _Contact(frame: 45));
    expect(find.text(_cantTellNote), findsNothing);
    await tester.tap(find.text('This moment'));
    expect(tester.state<_ContactState>(find.byType(_Contact)).answers, [45]);
    await tester.tap(find.text("I can't tell"));
    await tester.pumpAndSettle();
    expect(find.text(_cantTellNote), findsOneWidget);
  });

  testWidgets('after "I can\'t tell" the way on is "Continue"', (tester) async {
    await pumpPersonScreen(tester, const _Contact(frame: 45));
    await tester.tap(find.text("I can't tell"));
    await tester.pumpAndSettle();
    expect(find.text('This moment'), findsNothing);
    expect(find.text("I can't tell"), findsNothing);
    await tester.tap(find.widgetWithText(FilledButton, 'Continue'));
    expect(tester.state<_ContactState>(find.byType(_Contact)).continued, 1);
  });

  for (final (way, act) in <(String, Future<void> Function(WidgetTester))>[
    (
      '"Pick the moment again"',
      (tester) => tester.tap(
        find.widgetWithText(OutlinedButton, 'Pick the moment again'),
      ),
    ),
    (
      'a frame step',
      (tester) => tester.tap(find.byTooltip('Forward one frame')),
    ),
    (
      'the slider',
      (tester) => tester.drag(find.byType(Slider), const Offset(60, 0)),
    ),
  ]) {
    testWidgets('$way brings the first two answers back', (tester) async {
      await pumpPersonScreen(tester, const _Contact(frame: 45));
      await tester.tap(find.text("I can't tell"));
      await tester.pumpAndSettle();
      await act(tester);
      await tester.pumpAndSettle();
      expect(find.text(_cantTellNote), findsNothing);
      expect(find.text('This moment'), findsOneWidget);
      expect(find.text("I can't tell"), findsOneWidget);
      expect(find.text('Continue'), findsNothing);
    });
  }

  testWidgets('Vietnamese writes the time with a comma', (tester) async {
    await pumpPersonScreen(
      tester,
      const _Contact(frame: 45, locale: Locale('vi')),
      locale: const Locale('vi'),
    );
    expect(find.text('1,50 giây'), findsOneWidget);
    expect(find.text('Đúng lúc này'), findsOneWidget);
  });

  testWidgets('measuring shows the progress of both videos and can be '
      'cancelled', (tester) async {
    final handle = tester.ensureSemantics();
    var cancelled = 0;
    await pumpPersonScreen(
      tester,
      MeasuringScreen(
        texts: previewPersonSelectionTexts(const Locale('en')),
        ownProgress: 0.62,
        referenceProgress: 0.18,
        onCancel: () => cancelled++,
      ),
    );
    expect(find.text('Measuring the movement'), findsOneWidget);
    expect(find.text('Your video stays on this phone'), findsOneWidget);
    expect(find.text('Your video'), findsOneWidget);
    expect(find.text('Reference video'), findsOneWidget);
    expect(find.text('62%'), findsOneWidget);
    expect(find.text('18%'), findsOneWidget);
    expect(
      tester.getSemantics(find.byType(LinearProgressIndicator).first).value,
      '62%',
    );
    await tester.tap(find.text('Cancel'));
    expect(cancelled, 1);
    handle.dispose();
  });

  // The page's words, for the user's own video and for the reference video.
  for (final (role, reason, locale, title, sentence) in [
    (
      VideoRole.personal,
      LostReason.alike,
      'en',
      'ARTY lost track of you at 4.2 s',
      'Someone dressed like you passed by.',
    ),
    (
      VideoRole.personal,
      LostReason.hidden,
      'vi',
      'ARTY không chắc đâu là bạn từ giây 4,2',
      'Bạn bị che khuất hoặc ra khỏi hình.',
    ),
    (
      VideoRole.reference,
      LostReason.alike,
      'en',
      'ARTY lost track of the player at 4.2 s',
      'Someone dressed like this player passed by.',
    ),
    (
      VideoRole.reference,
      LostReason.alike,
      'vi',
      'ARTY không chắc đâu là cầu thủ cần so sánh từ giây 4,2',
      'Có người mặc giống cầu thủ này đi ngang qua.',
    ),
    (
      VideoRole.reference,
      LostReason.hidden,
      'en',
      'ARTY lost track of the player at 4.2 s',
      'This player was hidden or out of the picture.',
    ),
    (
      VideoRole.reference,
      LostReason.hidden,
      'vi',
      'ARTY không chắc đâu là cầu thủ cần so sánh từ giây 4,2',
      'Cầu thủ này bị che khuất hoặc ra khỏi hình.',
    ),
  ]) {
    testWidgets('lost track, ${role.name}, ${reason.name}, $locale: the video, '
        'the time, the reason and both ways on', (tester) async {
      var again = 0;
      var measured = 0;
      await pumpPersonScreen(
        tester,
        LostTrackScreen(
          texts: previewPersonSelectionTexts(Locale(locale)),
          role: role,
          frame: const ColoredBox(color: Colors.transparent),
          aspectRatio: 1,
          position: const Duration(milliseconds: 4200),
          reason: reason,
          onChooseAgain: () => again++,
          onUseMeasured: () => measured++,
        ),
        locale: Locale(locale),
      );
      expect(
        find.text(switch ((role, locale)) {
          (VideoRole.personal, 'en') => 'Your video',
          (VideoRole.personal, _) => 'Video của bạn',
          (VideoRole.reference, 'en') => 'Reference video',
          (VideoRole.reference, _) => 'Video tham chiếu',
        }),
        findsOneWidget,
      );
      expect(find.text(title), findsOneWidget);
      expect(find.text(sentence), findsOneWidget);
      await tester.tap(find.byType(FilledButton));
      await tester.tap(find.byType(OutlinedButton));
      expect((again, measured), (1, 1));
    });
  }

  for (final (reason, sentence) in [
    (
      UnreadableReason.hdr,
      "This video was recorded in HDR, which ARTY can't read yet. Turn HDR off "
          'in the camera and record again, or choose another video.',
    ),
    (
      UnreadableReason.other,
      "ARTY can't read this video. Please choose another one.",
    ),
  ]) {
    testWidgets('unreadable, ${reason.name}: which video, why and what to do', (
      tester,
    ) async {
      var replaced = 0;
      await pumpPersonScreen(
        tester,
        UnreadableVideoScreen(
          texts: previewPersonSelectionTexts(const Locale('en')),
          role: VideoRole.reference,
          reason: reason,
          onReplaceVideo: () => replaced++,
          onRetry: () {},
        ),
      );
      // Which video it is, said once.
      expect(find.text('Reference video'), findsOneWidget);
      expect(find.text(sentence), findsOneWidget);
      await tester.tap(find.text('Replace video'));
      expect(replaced, 1);
    });
  }
}
