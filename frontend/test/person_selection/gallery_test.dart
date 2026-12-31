import 'dart:io';

import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';

const _titles = {
  'en': [
    'Choose · nobody chosen',
    'Choose · one chosen',
    'Choose · tap on nobody',
    'Choose · one person only',
    'Choose · reference video',
    'Ball contact',
    'Ball contact · after "I can\'t tell"',
    'Measuring',
    'Lost track · dressed alike',
    'Lost track · hidden',
    'Lost track · reference video',
    'Unreadable · HDR',
    'Unreadable · general',
    'Opening the video',
    'Choose · a frame failed',
    'Ball contact · a frame failed',
    'Measuring · angles',
    'No one to follow at a moment',
    'Measuring stopped · app left',
    'Result · both videos',
    'Result · one measured in part',
    'Result · one not measured',
    'Result · many values missing',
    'Unreadable · nobodyFound',
    'Unreadable · lowQuality',
    'Unreadable · appFault',
  ],
  'vi': [
    'Chọn người · chưa chọn ai',
    'Chọn người · đã chọn một người',
    'Chọn người · chạm chỗ trống',
    'Chọn người · chỉ có một người',
    'Chọn người · video tham chiếu',
    'Mốc chạm bóng',
    'Mốc chạm bóng · sau "Không thấy rõ"',
    'Đang đo',
    'Mất dấu · mặc giống nhau',
    'Mất dấu · bị che',
    'Mất dấu · video tham chiếu',
    'Không đọc được · HDR',
    'Không đọc được · chung',
    'Đang mở video',
    'Chọn người · lỗi một khung hình',
    'Mốc chạm bóng · lỗi một khung hình',
    'Đang đo · tính góc',
    'Không thấy người ở một lúc',
    'Đã dừng đo · rời ứng dụng',
    'Kết quả · cả hai video',
    'Kết quả · một video đo một phần',
    'Kết quả · một video chưa đo',
    'Kết quả · thiếu nhiều số',
    'Không đọc được · nobodyFound',
    'Không đọc được · lowQuality',
    'Không đọc được · appFault',
  ],
};

/// A sentence each scenario must show, from the proposal page.
const _shows = {
  PersonScenario.chooseNone: 'Tap yourself in the video',
  PersonScenario.chooseOne:
      'ARTY will follow this person. Not right? Tap someone else.',
  PersonScenario.chooseMissed:
      'No one found here. Tap the body, or move to a clearer moment.',
  PersonScenario.chooseSingle: 'Is this you?',
  PersonScenario.chooseReference: 'Tap the player to compare with',
  PersonScenario.contact: 'When the foot meets the ball',
  PersonScenario.contactCantTell: "ARTY won't split this kick into phases.",
  PersonScenario.measuring: 'Measuring the movement',
  PersonScenario.lostAlike: 'Someone dressed like you passed by.',
  PersonScenario.lostHidden: 'You were hidden or out of the picture.',
  PersonScenario.lostReference: 'Someone dressed like this player passed by.',
  PersonScenario.unreadableHdr:
      "This video was recorded in HDR, which ARTY can't read yet. Turn HDR off "
      'in the camera and record again, or choose another video.',
  PersonScenario.unreadable:
      "ARTY can't read this video. Please choose another one.",
  PersonScenario.opening: 'Opening the video…',
  PersonScenario.chooseFrameFailed:
      "That moment couldn't be shown. Move to another one.",
  PersonScenario.contactFrameFailed:
      "That moment couldn't be shown. Move to another one.",
  PersonScenario.measuringAngles: 'Working out the angles',
  PersonScenario.nobodyAtMoment: 'No one to follow at 4.2 s',
  PersonScenario.stoppedInBackground: 'Measuring stopped',
  PersonScenario.resultBoth: 'Trial result',
  PersonScenario.resultPartial: 'Only part of the video was measured.',
  PersonScenario.resultOneMissing: 'This video was not measured.',
  PersonScenario.resultManyMissing:
      'How often the person was seen is not known.',
};

/// [moving] for a screen with a bar that runs until the work is done: it never settles.
Future<void> _open(
  WidgetTester tester,
  String location, {
  bool moving = false,
}) async {
  GoRouter.of(tester.element(find.byType(Scaffold).first)).go(location);
  if (moving) {
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
  } else {
    await tester.pumpAndSettle();
  }
}

/// The states that only differ by the reason show that reason's words.
String _reasonText(PersonScenario scenario) =>
    proposedPersonSelectionTexts(const Locale('en'))
        .unreadableText(scenario.reason!);

void main() {
  for (final entry in _titles.entries) {
    testWidgets('the gallery lists every screen state in ${entry.key}', (
      tester,
    ) async {
      await pumpArty(tester, locale: Locale(entry.key));
      await _open(tester, kPreviewGalleryPath);
      for (final title in entry.value) {
        await tester.scrollUntilVisible(find.text(title), 120);
        expect(find.text(title), findsOneWidget);
      }
    });
  }

  testWidgets('each state opens at its own address and can be left', (
    tester,
  ) async {
    await pumpArty(tester);
    for (final scenario in PersonScenario.values) {
      await _open(tester, previewPersonPath(scenario), moving: scenario.moves);
      expect(
        find.text(_shows[scenario] ?? _reasonText(scenario)),
        findsOneWidget,
        reason: '$scenario',
      );
    }
    await _open(tester, previewPersonPath(PersonScenario.chooseNone));
    await tester.tap(find.byType(BackButton));
    await tester.pumpAndSettle();
    expect(find.text('Preview gallery'), findsOneWidget);
  });

  testWidgets('a tap in the gallery chooses that frame only: another moment '
      'shows nobody chosen, coming back shows the choice', (tester) async {
    await pumpArty(tester, route: previewPersonPath(PersonScenario.chooseNone));
    FilledButton button() =>
        tester.widget<FilledButton>(find.byType(FilledButton));
    double at() => tester.widget<Slider>(find.byType(Slider)).value;
    void moveTo(double value) =>
        tester.widget<Slider>(find.byType(Slider)).onChanged!(value);
    expect(button().onPressed, isNull);
    await tester.tap(find.bySemanticsLabel('Person 1'), warnIfMissed: false);
    await tester.pumpAndSettle();
    expect(button().onPressed, isNotNull);
    final start = at();
    moveTo(start / 2);
    await tester.pumpAndSettle();
    expect(button().onPressed, isNull);
    moveTo(start);
    await tester.pumpAndSettle();
    expect(button().onPressed, isNotNull);
  });

  testWidgets('an unknown person state is "not found"', (tester) async {
    await pumpArty(tester);
    await _open(tester, '/__preview/person/chosen'); // no such state
    expect(find.text('Page not found'), findsOneWidget);
  });

  // ADR-031 part (c) is not approved: only the debug preview may lead to these screens, and the
  // one flow of the trial (ADR-033). Both are compiled out of a release.
  test('only the preview imports the person selection screens, and the router '
      'and the video input the flow of the trial', () {
    const trialDoors = {
      'lib/core/router/app_router.dart',
      'lib/features/video_input/presentation/video_input_screen.dart',
      'lib/features/video_input/presentation/confirm_step.dart',
    };
    const flow =
        'features/person_selection/presentation/trial_flow_screen.dart';
    final importers = <String>[];
    for (final file in Directory('lib').listSync(recursive: true)) {
      if (file is! File || !file.path.endsWith('.dart')) continue;
      final path = file.path.replaceAll(r'\', '/');
      if (path.startsWith('lib/features/person_selection/')) continue;
      var source = file.readAsStringSync();
      if (trialDoors.contains(path)) {
        // Behind the constant a release folds to false, and nothing else of the feature.
        expect(source, contains('kTrialCanExist'), reason: path);
        source = source.replaceAll(flow, '');
      }
      if (source.contains('features/person_selection/') ||
          source.contains('features/preview/person_selection_')) {
        importers.add(path);
      }
    }
    expect(importers, isNotEmpty);
    expect(
      importers.where((path) => !path.startsWith('lib/features/preview/')),
      isEmpty,
    );
  });
}
