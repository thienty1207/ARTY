import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/measuring_stopped_screen.dart';
import 'package:arty/features/person_selection/presentation/nobody_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

void main() {
  for (final (reason, heading) in [
    (UnreadableReason.hdr, "This video can't be used"),
    (UnreadableReason.damaged, "This video can't be used"),
    (UnreadableReason.nobodyFound, 'No one found in this video'),
    (UnreadableReason.lowQuality, "The picture isn't clear enough"),
    (UnreadableReason.appFault, 'ARTY ran into a problem'),
  ]) {
    testWidgets('unreadable, ${reason.name}: a short heading first', (
      tester,
    ) async {
      final handle = tester.ensureSemantics();
      final texts = proposedPersonSelectionTexts(const Locale('en'));
      await pumpPersonScreen(
        tester,
        UnreadableVideoScreen(
          texts: texts,
          role: VideoRole.personal,
          reason: reason,
          onReplaceVideo: () {},
          onRetry: () {},
        ),
      );
      final said = tester.getSemantics(find.text(heading));
      expect(said.flagsCollection.isHeader, isTrue);
      expect(said.flagsCollection.isLiveRegion, isTrue);
      expect(
        tester.getTopLeft(find.text(heading)).dy,
        lessThan(tester.getTopLeft(find.text(texts.unreadableText(reason))).dy),
      );
      handle.dispose();
    });
  }

  testWidgets('nobody to follow at a moment: the moment, choose again, and the '
      'measured part when there is one', (tester) async {
    var again = 0;
    var measured = 0;
    var replaced = 0;
    await pumpPersonScreen(
      tester,
      NobodyScreen(
        texts: proposedPersonSelectionTexts(const Locale('en')),
        role: VideoRole.reference,
        position: const Duration(milliseconds: 4200),
        measured: const Duration(milliseconds: 4200),
        total: const Duration(seconds: 8),
        onChooseAgain: () => again++,
        onUseMeasured: () => measured++,
        onReplaceVideo: () => replaced++,
      ),
    );
    expect(find.text('Reference video'), findsOneWidget);
    expect(find.text('No one to follow at 4.2 s'), findsOneWidget);
    expect(
      find.text(
        'Choose again at a moment where the whole body is clear and no one '
        'stands close.',
      ),
      findsOneWidget,
    );
    expect(find.text('4.2 of 8.0 seconds measured'), findsOneWidget);
    await tester.tap(find.widgetWithText(FilledButton, 'Choose again'));
    await tester.tap(
      find.widgetWithText(OutlinedButton, 'Use what was measured'),
    );
    await tester.tap(find.widgetWithText(TextButton, 'Replace video'));
    expect((again, measured, replaced), (1, 1, 1));
  });

  testWidgets('nobody to follow with nothing measured: no part to use', (
    tester,
  ) async {
    await pumpPersonScreen(
      tester,
      NobodyScreen(
        texts: proposedPersonSelectionTexts(const Locale('vi')),
        role: VideoRole.personal,
        position: const Duration(milliseconds: 4200),
        onChooseAgain: () {},
        onReplaceVideo: () {},
      ),
      locale: const Locale('vi'),
    );
    expect(find.text('Không thấy rõ người ở giây 4,2'), findsOneWidget);
    expect(find.text('Chỉ dùng đoạn đã đo'), findsNothing);
    expect(find.textContaining('Đã đo'), findsNothing);
  });

  testWidgets('stopped because the app was left: says so, measures again or '
      'cancels', (tester) async {
    var again = 0;
    var cancelled = 0;
    await pumpPersonScreen(
      tester,
      MeasuringStoppedScreen(
        texts: proposedPersonSelectionTexts(const Locale('en')),
        onMeasureAgain: () => again++,
        onCancel: () => cancelled++,
      ),
    );
    expect(find.text('Measuring stopped'), findsOneWidget);
    expect(
      find.text(
        'You left the app, so ARTY stopped. Your choices are still here.',
      ),
      findsOneWidget,
    );
    await tester.tap(find.widgetWithText(FilledButton, 'Measure again'));
    await tester.tap(find.widgetWithText(OutlinedButton, 'Cancel'));
    expect((again, cancelled), (1, 1));
  });
}
