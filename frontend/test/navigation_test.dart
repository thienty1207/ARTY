import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/profile/profile_data.dart';
import 'package:arty/features/shell/app_bottom_navigation.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/features/shell/home_screen.dart';
import 'package:arty/features/shell/promotion_carousel.dart';
import 'package:arty/features/training/training_data.dart';
import 'package:arty/features/training/training_screen.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/presentation/video_input_screen.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pump_app.dart';
import 'support/strict_taps.dart';
import 'support/video_world.dart' show good, media;

/// PROMPT 09. The two levels of navigation: five tab roots that share one bottom bar and keep
/// their state, and feature screens that cover it and return where they were opened from.

const _labels = ['Home', 'Analyze', 'Training', 'Progress', 'Profile'];
const _step1 = 'Step 1 of 3: Add videos';
const _analyzeSubtitle = 'Choose your analysis mode';

Finder _tab(AppTab tab) => find.byKey(ValueKey('tab-${tab.name}'));

Future<void> _go(WidgetTester tester, AppTab tab) async {
  await tester.tap(_tab(tab));
  await tester.pumpAndSettle();
}

Future<void> _back(WidgetTester tester) async {
  await tester.binding.handlePopRoute();
  await tester.pumpAndSettle();
}

GoRouter _router(WidgetTester tester) =>
    GoRouter.of(tester.element(find.byType(Scaffold).first));

AppTab _current(WidgetTester tester) => tester
    .widget<AppBottomNavigation>(find.byType(AppBottomNavigation))
    .current;

double _offset(WidgetTester tester, Type screen) => tester
    .state<ScrollableState>(
      find
          .descendant(
            of: find.byType(screen),
            matching: find.byType(Scrollable),
          )
          .first,
    )
    .position
    .pixels;

/// The system's own channel, recording requests to leave the app.
List<String> _recordExits(WidgetTester tester) {
  final exits = <String>[];
  tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
    SystemChannels.platform,
    (call) async {
      if (call.method == 'SystemNavigator.pop') exits.add(call.method);
      return null;
    },
  );
  addTearDown(
    () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      SystemChannels.platform,
      null,
    ),
  );
  return exits;
}

/// Picks and probes succeed at once; releases are recorded.
List<Override> _videoOverrides(FakeClipFiles files) => [
  videoPickerProvider.overrideWithValue(
    FakeVideoPicker(onPick: (role) async => Picked(media(role.name))),
  ),
  mediaProbeProvider.overrideWithValue(
    FakeMediaProbe(onProbe: (_, _) async => good()),
  ),
  clipFilesProvider.overrideWithValue(files),
];

Future<void> _tapVisible(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

/// Chooses both videos, answers everything and goes to Confirm.
Future<void> _toConfirm(WidgetTester tester) async {
  final choose = find.text('Choose video');
  for (var i = 0; i < 2; i++) {
    await _tapVisible(tester, choose.first);
    await _tapVisible(
      tester,
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.byType(Checkbox),
      ),
    );
    await _tapVisible(
      tester,
      find.descendant(
        of: find.byType(BottomSheet),
        matching: find.byType(FilledButton),
      ),
    );
  }
  await _tapVisible(tester, find.widgetWithText(FilledButton, 'Continue'));
  for (var i = 0; i < 6; i++) {
    final open = find
        .widgetWithText(ChoiceChip, 'Yes')
        .evaluate()
        .firstWhere((e) => !(e.widget as ChoiceChip).selected);
    await _tapVisible(tester, find.byWidget(open.widget));
  }
  await _tapVisible(tester, find.widgetWithText(FilledButton, 'Continue'));
  expect(find.text('Step 3 of 3: Confirm'), findsOneWidget);
}

void main() {
  failOnMissedTaps();

  group('the bar', () {
    testWidgets('Home is current, five tabs in order, each selected in turn', (
      tester,
    ) async {
      final handle = tester.ensureSemantics();
      await pumpArty(tester);
      expect(find.byType(AppBottomNavigation), findsOneWidget);
      expect(_current(tester), AppTab.home);
      final lefts = [
        for (final tab in AppTab.values) tester.getRect(_tab(tab)).left,
      ];
      expect(lefts, [...lefts]..sort());
      expect(AppTab.values, hasLength(5));
      for (final tab in [...AppTab.values.skip(1), AppTab.home]) {
        await _go(tester, tab);
        expect(find.byType(AppBottomNavigation), findsOneWidget);
        expect(_current(tester), tab);
        expect(find.byType(BackButton), findsNothing);
        for (final other in AppTab.values) {
          expect(
            tester.getSemantics(_tab(other)),
            isSemantics(
              label: _labels[other.index],
              isButton: true,
              isSelected: other == tab,
            ),
            reason: '${other.name} while on ${tab.name}',
          );
        }
      }
      handle.dispose();
    });

    testWidgets('Vietnamese labels', (tester) async {
      await pumpArty(tester, locale: const Locale('vi'));
      for (final label in [
        'Trang chủ',
        'Phân tích',
        'Tập luyện',
        'Tiến độ',
        'Hồ sơ',
      ]) {
        expect(
          find.descendant(
            of: find.byType(AppBottomNavigation),
            matching: find.text(label),
          ),
          findsOneWidget,
        );
      }
    });

    for (final tab in AppTab.values) {
      testWidgets('${tab.path} opens directly on its tab', (tester) async {
        await pumpArty(tester, route: tab.path);
        expect(_current(tester), tab);
        expect(find.byType(BackButton), findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('a label is never broken inside a word on a narrow phone', (
      tester,
    ) async {
      await pumpArty(tester, size: const Size(320, 568), textScale: 2);
      for (final label in _labels) {
        final text = tester.renderObject<RenderParagraph>(
          find.descendant(
            of: find.byType(AppBottomNavigation),
            matching: find.text(label),
          ),
        );
        final boxes = text.getBoxesForSelection(
          TextSelection(baseOffset: 0, extentOffset: label.length),
        );
        expect(boxes.map((b) => b.top).toSet(), hasLength(1), reason: label);
      }
      expect(tester.takeException(), isNull);
    });
  });

  group('Analyze', () {
    for (final (name, finder) in [
      ('the Home button', find.byKey(const ValueKey('home-analyze'))),
      ('the tab', _tab(AppTab.analyze)),
    ]) {
      testWidgets('$name opens the landing, not the flow', (tester) async {
        var sessions = 0;
        await pumpArty(
          tester,
          overrides: [
            videoInputControllerProvider.overrideWith(() {
              sessions++;
              return VideoInputController();
            }),
          ],
        );
        await tester.tap(finder);
        await tester.pumpAndSettle();
        expect(find.text(_analyzeSubtitle), findsOneWidget);
        expect(find.byType(VideoInputScreen), findsNothing);
        expect(_current(tester), AppTab.analyze);
        // The landing starts no video session, so no player, picker or file work.
        expect(sessions, 0);
      });
    }

    testWidgets('Compare with Idol opens the flow without the bar', (
      tester,
    ) async {
      await pumpArty(tester);
      await openVideoInput(tester);
      expect(find.text(_step1), findsOneWidget);
      expect(find.byType(AppBottomNavigation), findsNothing);
      await _back(tester);
      expect(find.text(_analyzeSubtitle), findsOneWidget);
      expect(_current(tester), AppTab.analyze);
    });

    testWidgets('pressed twice at once, the flow opens once', (tester) async {
      await pumpArty(tester, route: '/analyze');
      final card = tester.widget<InkWell>(
        find.descendant(
          of: find.byKey(const ValueKey('analyze-compare-idol')),
          matching: find.byType(InkWell),
        ),
      );
      card.onTap!();
      card.onTap!();
      await tester.pumpAndSettle();
      expect(
        find.byType(VideoInputScreen, skipOffstage: false),
        findsOneWidget,
      );
      await _back(tester);
      expect(find.byType(VideoInputScreen, skipOffstage: false), findsNothing);
      expect(find.text(_analyzeSubtitle), findsOneWidget);
    });

    testWidgets('modes that do not exist say so and open nothing', (
      tester,
    ) async {
      await pumpArty(tester, route: '/analyze');
      expect(find.text('Coming soon'), findsNWidgets(2));
      for (final key in ['analyze-my-technique', 'analyze-compare-myself']) {
        await _tapVisible(tester, find.byKey(ValueKey(key)));
        expect(
          find.text(
            'This mode is not available yet. ARTY cannot analyze with it.',
          ),
          findsOneWidget,
        );
        expect(find.byType(VideoInputScreen), findsNothing);
        await tester.tap(find.byType(CloseButton));
        await tester.pumpAndSettle();
      }
    });

    testWidgets('two recent analyses, and See all leads to Progress', (
      tester,
    ) async {
      await pumpArty(tester, route: '/analyze');
      expect(find.text('Shooting'), findsOneWidget);
      expect(find.text('Dribbling'), findsOneWidget);
      await _tapVisible(tester, find.text('See all'));
      expect(_current(tester), AppTab.progress);
    });

    testWidgets('with no history there is no recent section at all', (
      tester,
    ) async {
      await pumpArty(
        tester,
        route: '/analyze',
        overrides: [homeProvider.overrideWith((_) async => const HomeData())],
      );
      expect(find.text('Recent analysis'), findsNothing);
      expect(find.text('See all'), findsNothing);
    });
  });

  group('Video Input', () {
    testWidgets('Confirm, Review, Add, then the Analyze tab; files released', (
      tester,
    ) async {
      final files = FakeClipFiles();
      await pumpArty(tester, overrides: _videoOverrides(files));
      await openVideoInput(tester);
      await _toConfirm(tester);
      await _back(tester);
      expect(find.text('Step 2 of 3: Review'), findsOneWidget);
      await _back(tester);
      expect(find.text(_step1), findsOneWidget);
      // Both videos are still there one step back, and nothing has been released.
      expect(find.text('Replace'), findsNWidgets(2));
      expect(find.text('Choose video'), findsNothing);
      expect(files.releasedClips, isEmpty);
      await _back(tester);
      expect(find.text(_analyzeSubtitle), findsOneWidget);
      expect(files.releasedClips, hasLength(2));
      expect(files.releasedMedia, hasLength(2));
      // Opening it again starts empty: nothing of the old session is kept.
      await _tapVisible(
        tester,
        find.byKey(const ValueKey('analyze-compare-idol')),
      );
      expect(find.text('Choose video'), findsNWidgets(2));
    });

    testWidgets('an address opened directly goes back to Analyze', (
      tester,
    ) async {
      await pumpArty(tester, route: '/analysis/new');
      expect(find.byType(AppBottomNavigation), findsNothing);
      await _back(tester);
      expect(find.text(_analyzeSubtitle), findsOneWidget);
      expect(_current(tester), AppTab.analyze);
    });
  });

  group('system Back', () {
    testWidgets('from a tab root goes Home, and from Home leaves the app', (
      tester,
    ) async {
      final exits = _recordExits(tester);
      await pumpArty(tester);
      for (final tab in AppTab.values.skip(1)) {
        await _go(tester, tab);
        await _back(tester);
        expect(_current(tester), AppTab.home, reason: tab.name);
        expect(exits, isEmpty);
      }
      await _back(tester);
      expect(exits, hasLength(1));
    });

    testWidgets('closes an open sheet before anything else', (tester) async {
      await pumpArty(tester);
      await _go(tester, AppTab.profile);
      await _tapVisible(tester, find.text('Privacy'));
      expect(find.byType(BottomSheet), findsOneWidget);
      await _back(tester);
      expect(find.byType(BottomSheet), findsNothing);
      expect(_current(tester), AppTab.profile);
    });
  });

  group('state', () {
    testWidgets('each tab keeps its scroll, and a second tap goes to the top', (
      tester,
    ) async {
      await pumpArty(tester, size: const Size(320, 568));
      await tester.drag(find.byType(HomeScreen), const Offset(0, -400));
      await tester.pumpAndSettle();
      final home = _offset(tester, HomeScreen);
      expect(home, greaterThan(200));
      await _go(tester, AppTab.training);
      await tester.drag(find.byType(TrainingScreen), const Offset(0, -300));
      await tester.pumpAndSettle();
      final training = _offset(tester, TrainingScreen);
      expect(training, greaterThan(100));
      await _go(tester, AppTab.home);
      expect(_offset(tester, HomeScreen), home);
      await _go(tester, AppTab.training);
      expect(_offset(tester, TrainingScreen), training);
      await _go(tester, AppTab.training);
      expect(_offset(tester, TrainingScreen), 0);
      await _go(tester, AppTab.home);
      expect(_offset(tester, HomeScreen), home);
      await _go(tester, AppTab.home);
      expect(_offset(tester, HomeScreen), 0);
    });

    testWidgets('Home keeps its place under the flow', (tester) async {
      await pumpArty(tester, size: const Size(320, 568));
      await tester.drag(find.byType(HomeScreen), const Offset(0, -300));
      await tester.pumpAndSettle();
      final home = _offset(tester, HomeScreen);
      await _go(tester, AppTab.analyze);
      await _tapVisible(
        tester,
        find.byKey(const ValueKey('analyze-compare-idol')),
      );
      await _back(tester);
      await _go(tester, AppTab.home);
      expect(_offset(tester, HomeScreen), home);
    });

    testWidgets('a language or theme change and a rotation keep the tab', (
      tester,
    ) async {
      await pumpArty(tester, route: '/progress');
      tester.platformDispatcher.localesTestValue = [const Locale('vi')];
      await tester.pumpAndSettle();
      expect(_current(tester), AppTab.progress);
      expect(find.text('Lịch sử phân tích'), findsOneWidget);
      tester.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
      await tester.pumpAndSettle();
      expect(_current(tester), AppTab.progress);
      tester.view.physicalSize = const Size(844, 390) * 3;
      await tester.pumpAndSettle();
      expect(_current(tester), AppTab.progress);
      expect(tester.takeException(), isNull);
    });

    testWidgets('the Home carousel waits while Home is hidden or covered', (
      tester,
    ) async {
      await pumpArty(tester);
      expect(find.text('VELOCITY'), findsOneWidget);
      await _go(tester, AppTab.analyze);
      await tester.pump(const Duration(seconds: 20));
      await tester.pumpAndSettle();
      await _go(tester, AppTab.home);
      expect(find.text('VELOCITY'), findsOneWidget);

      await tester.tap(find.byTooltip('Notifications'));
      await tester.pumpAndSettle();
      await tester.pump(const Duration(seconds: 20));
      await tester.tap(find.byType(CloseButton));
      await tester.pumpAndSettle();
      expect(find.text('VELOCITY'), findsOneWidget);

      // Back in view it advances once per interval: one timer, not one per visit.
      for (final title in ['MATCH', 'ARTY']) {
        await tester.pump(const Duration(seconds: 7));
        await tester.pumpAndSettle();
        expect(
          find.descendant(
            of: find.byType(PromotionCarousel),
            matching: find.text(title),
          ),
          findsOneWidget,
        );
      }
    });

    testWidgets('120 tab switches leave one screen, one bar, one timer', (
      tester,
    ) async {
      await pumpArty(tester);
      for (var i = 1; i <= 120; i++) {
        final tab = AppTab.values[i % 5];
        await tester.tap(_tab(tab));
        await tester.pump(const Duration(milliseconds: 40));
        expect(_current(tester), tab, reason: 'switch $i');
      }
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(_current(tester), AppTab.home);
      expect(
        find.byType(AppBottomNavigation, skipOffstage: false),
        findsOneWidget,
      );
      expect(find.byType(HomeScreen, skipOffstage: false), findsOneWidget);
      expect(
        find.byType(PromotionCarousel, skipOffstage: false),
        findsOneWidget,
      );
      expect(
        _router(tester).routerDelegate.currentConfiguration.matches,
        hasLength(1),
      );
      // The root navigator and one per tab, however often they were visited.
      expect(find.byType(Navigator, skipOffstage: false), findsNWidgets(6));
      expect(tester.binding.transientCallbackCount, 0);
    });

    testWidgets(
      'a hidden tab is out of reach of a screen reader and keyboard',
      (tester) async {
        final handle = tester.ensureSemantics();
        await pumpArty(tester);
        await _go(tester, AppTab.analyze);
        final labels = tester.semantics
            .simulatedAccessibilityTraversal()
            .map((node) => node.label)
            .join('|');
        expect(labels, contains('Compare with Idol'));
        expect(labels, isNot(contains('Analyze technique')));
        for (var i = 0; i < 20; i++) {
          await tester.sendKeyEvent(LogicalKeyboardKey.tab);
          await tester.pump();
          final focused = FocusManager.instance.primaryFocus?.context;
          expect(
            focused?.findAncestorWidgetOfExactType<HomeScreen>(),
            isNull,
            reason: 'focus reached the hidden Home tab',
          );
        }
        handle.dispose();
      },
    );
  });

  group('empty screens of a new installation', () {
    final production = <Override>[
      homeProvider.overrideWith((_) async => const HomeData()),
      trainingProvider.overrideWithValue(const TrainingData()),
      profileProvider.overrideWithValue(null),
    ];

    testWidgets('Training says how to start and leads to Analyze', (
      tester,
    ) async {
      await pumpArty(tester, route: '/training', overrides: production);
      expect(find.text('Your training starts here'), findsOneWidget);
      expect(find.text('Continue training'), findsNothing);
      await _tapVisible(
        tester,
        find.widgetWithText(FilledButton, 'Analyze technique'),
      );
      expect(_current(tester), AppTab.analyze);
    });

    testWidgets('Progress shows no score, not even zero', (tester) async {
      await pumpArty(tester, route: '/progress', overrides: production);
      expect(find.text('No progress yet'), findsOneWidget);
      expect(find.text('Skill score'), findsNothing);
      expect(find.textContaining('/100'), findsNothing);
      await _tapVisible(
        tester,
        find.widgetWithText(FilledButton, 'Analyze technique'),
      );
      expect(_current(tester), AppTab.analyze);
    });

    testWidgets('Profile invents no user', (tester) async {
      await pumpArty(tester, route: '/profile', overrides: production);
      expect(find.text('Player profile'), findsOneWidget);
      expect(find.text('Accounts are not available yet.'), findsOneWidget);
      expect(find.text('Sample Player'), findsNothing);
      expect(find.text('Right foot'), findsNothing);
      expect(find.textContaining('Sign out'), findsNothing);
    });
  });

  group('populated preview', () {
    testWidgets('Training shows the session; continuing says it is a sample', (
      tester,
    ) async {
      await pumpArty(tester, route: '/training');
      expect(find.text('Weak-foot finishing'), findsOneWidget);
      expect(find.text('2 of 4 drills done'), findsOneWidget);
      await _tapVisible(tester, find.text('Continue training'));
      expect(
        find.text(
          'Training sessions are not available yet. This is sample data.',
        ),
        findsOneWidget,
      );
    });

    testWidgets('Progress shows score, trend, breakdown and history', (
      tester,
    ) async {
      final handle = tester.ensureSemantics();
      await pumpArty(tester, route: '/progress');
      expect(find.text('+6'), findsOneWidget);
      expect(
        find.bySemanticsLabel(
          'Skill score over the last 4 weeks, from 68 to 74 out of 100.',
        ),
        findsOneWidget,
      );
      for (final skill in ['Shooting', 'Passing', 'First touch']) {
        expect(find.text(skill), findsWidgets);
      }
      expect(find.text('80'), findsOneWidget);
      handle.dispose();
    });
  });

  group('tap targets and labels', () {
    for (final tab in AppTab.values) {
      testWidgets('${tab.name} meets the Android tap target guidelines', (
        tester,
      ) async {
        final handle = tester.ensureSemantics();
        await pumpArty(tester, route: tab.path);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
        await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        handle.dispose();
      });
    }
  });
}
