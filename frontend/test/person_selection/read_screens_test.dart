import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/opening_video_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/preview/person_selection_scenario_screen.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

/// Words a user has no use for, and anything that looks like a code.
final _jargon = RegExp(
  r'codec|BT\.?2020|10.bit|HEVC|H\.?26[45]|pixel|decod|giải mã|[a-z]_[a-z]|\{',
  caseSensitive: false,
);

void main() {
  for (final language in ['en', 'vi']) {
    test('every reason has its own plain words in $language', () {
      final texts = proposedPersonSelectionTexts(Locale(language));
      final said = [
        for (final reason in UnreadableReason.values)
          texts.unreadableText(reason),
      ];
      expect(said.toSet(), hasLength(UnreadableReason.values.length));
      for (final sentence in [
        ...said,
        for (final reason in UnreadableReason.values)
          texts.unreadableTitle(reason),
        texts.nobodyAdvice,
        texts.stoppedText,
        texts.measuringFollowing,
        texts.contactRelies,
        texts.opening,
        texts.retry,
        texts.frameFailed,
      ]) {
        expect(sentence.trim(), isNotEmpty);
        expect(sentence, isNot(matches(_jargon)), reason: sentence);
      }
    });
  }

  test('a video that is 10-bit and not HDR is not called HDR', () {
    for (final language in ['en', 'vi']) {
      final texts = proposedPersonSelectionTexts(Locale(language));
      for (final reason in [
        UnreadableReason.tenBit,
        UnreadableReason.colours,
        UnreadableReason.format,
      ]) {
        expect(texts.unreadableText(reason), isNot(contains('HDR')));
      }
    }
  });

  test('the two languages say different words for every reason', () {
    final en = proposedPersonSelectionTexts(const Locale('en'));
    final vi = proposedPersonSelectionTexts(const Locale('vi'));
    for (final reason in UnreadableReason.values) {
      expect(vi.unreadableText(reason), isNot(en.unreadableText(reason)));
    }
  });

  test('too long and too large name the limits the app already applies', () {
    for (final language in ['en', 'vi']) {
      final texts = proposedPersonSelectionTexts(Locale(language));
      expect(texts.unreadableText(UnreadableReason.tooLong), contains('60'));
      expect(texts.unreadableText(UnreadableReason.tooLarge), contains('100'));
    }
  });

  for (final reason in UnreadableReason.values) {
    testWidgets('unreadable, ${reason.name}: the words and only the actions '
        'that can help', (tester) async {
      var replaced = 0;
      var retried = 0;
      final texts = proposedPersonSelectionTexts(const Locale('vi'));
      await pumpPersonScreen(
        tester,
        UnreadableVideoScreen(
          texts: texts,
          role: VideoRole.personal,
          reason: reason,
          onReplaceVideo: () => replaced++,
          onRetry: () => retried++,
        ),
        locale: const Locale('vi'),
      );
      expect(find.text(texts.unreadableText(reason)), findsOneWidget);
      expect(find.text(texts.unreadableTitle(reason)), findsOneWidget);
      expect(
        find.text('Thử lại'),
        reason.canRetry ? findsOneWidget : findsNothing,
      );
      expect(
        find.text('Thay video'),
        reason.canReplace ? findsOneWidget : findsNothing,
      );
      if (reason.canRetry) await tester.tap(find.text('Thử lại'));
      if (reason.canReplace) await tester.tap(find.text('Thay video'));
      expect(
        (retried, replaced),
        (reason.canRetry ? 1 : 0, reason.canReplace ? 1 : 0),
      );
    });
  }

  testWidgets('opening: which video, a bar with no made-up percentage, and a '
      'way to stop', (tester) async {
    var cancelled = 0;
    await pumpPersonScreen(
      tester,
      OpeningVideoScreen(
        texts: proposedPersonSelectionTexts(const Locale('en')),
        role: VideoRole.reference,
        onCancel: () => cancelled++,
      ),
      settle: false,
    );
    expect(find.text('Reference video'), findsOneWidget);
    expect(find.text('Opening the video…'), findsOneWidget);
    expect(
      tester
          .widget<LinearProgressIndicator>(find.byType(LinearProgressIndicator))
          .value,
      isNull,
    );
    expect(find.textContaining('%'), findsNothing);
    await tester.tap(find.text('Cancel'));
    expect(cancelled, 1);
  });

  for (final (scenario, button) in [
    (PersonScenario.chooseFrameFailed, 'Yes, follow this person'),
    (PersonScenario.contactFrameFailed, 'This moment'),
  ]) {
    testWidgets(
      '${scenario.name}: a short note, and another frame can be used',
      (tester) async {
        final texts = proposedPersonSelectionTexts(const Locale('en'));
        await pumpPersonScreen(
          tester,
          PersonSelectionScenarioScreen(scenario: scenario, onBack: () {}),
        );
        expect(find.text(texts.frameFailed), findsOneWidget);
        expect(find.text(button), findsOneWidget);
        final slider = tester.widget<Slider>(find.byType(Slider));
        slider.onChanged!(slider.value - 10);
        await tester.pumpAndSettle();
        expect(find.text(texts.frameFailed), findsNothing);
      },
    );
  }

  test('every reason has a scenario', () {
    expect({
      for (final scenario in PersonScenario.values) ?scenario.reason,
    }, UnreadableReason.values.toSet());
  });
}
