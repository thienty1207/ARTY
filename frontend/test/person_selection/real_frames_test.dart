import 'dart:async';

import 'package:arty/features/person_selection/application/person_selection_controller.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'manual_reader.dart';
import 'person_harness.dart';

const _a = FoundPerson(left: 0.08, top: 0.30, right: 0.30, bottom: 0.95);
const _b = FoundPerson(left: 0.60, top: 0.30, right: 0.82, bottom: 0.95);

/// Variable frame rate, the first stamp not 0, one stamp missing and one that goes backwards:
/// the usable frames are at 0, 33, 50 and 150 ms.
const _uneven = <int?>[7000000, 7033000, null, 7050000, 7010000, 7150000];

/// The screens wired to the controller, as a caller of them does it.
class _Connected extends ConsumerWidget {
  const _Connected({required this.contact, required this.locale});

  final bool contact;
  final Locale locale;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(personSelectionControllerProvider);
    final controller = ref.read(personSelectionControllerProvider.notifier);
    final shown = state.shown;
    if (shown == null) return const SizedBox();
    final texts = proposedPersonSelectionTexts(locale);
    if (contact) {
      return ContactMomentScreen(
        texts: texts,
        role: VideoRole.personal,
        shown: shown,
        timeline: state.timeline,
        selected: state.selected,
        loading: state.loading,
        aspectRatio: 1,
        cantTell: state.cantTell,
        onFrameChanged: controller.show,
        onThisMoment: () => controller.confirmContact(shown),
        onCantTell: controller.cannotTell,
        onContinue: () {},
        onPickAgain: controller.pickAgain,
      );
    }
    return ChoosePersonScreen(
      texts: texts,
      role: VideoRole.personal,
      shown: shown,
      timeline: state.timeline,
      selected: state.selected,
      loading: state.loading,
      aspectRatio: 1,
      choice: state.choice,
      onChoose: (index) => controller.choose(shown, index),
      onTapNobody: controller.tapNobody,
      onFrameChanged: controller.show,
      onConfirm: () => controller.confirmPerson(shown),
    );
  }
}

/// Pumps a connected screen with the first frame of [reader] on it.
Future<ProviderContainer> _open(
  WidgetTester tester,
  ManualReader reader, {
  bool contact = true,
  Locale locale = const Locale('en'),
}) async {
  final container = ProviderContainer();
  addTearDown(container.dispose);
  await _pump(tester, container, contact: contact, locale: locale);
  unawaited(
    container.read(personSelectionControllerProvider.notifier).open(reader),
  );
  await tester.pump();
  await _answer(tester, reader, 0);
  return container;
}

Future<void> _pump(
  WidgetTester tester,
  ProviderContainer container, {
  required bool contact,
  Locale locale = const Locale('en'),
  Size size = const Size(390, 844),
  Brightness brightness = Brightness.light,
}) => pumpPersonScreen(
  tester,
  UncontrolledProviderScope(
    container: container,
    child: _Connected(contact: contact, locale: locale),
  ),
  locale: locale,
  size: size,
  brightness: brightness,
);

Future<void> _answer(
  WidgetTester tester,
  ManualReader reader,
  int index,
) async {
  await reader.answer(index);
  await tester.pumpAndSettle();
}

Future<void> _step(
  WidgetTester tester,
  ManualReader reader,
  String button,
  int to,
) async {
  await tester.tap(find.byTooltip(button));
  await tester.pump();
  expect(reader.pending.single.$1, to);
  await _answer(tester, reader, to);
}

VoidCallback? _action(WidgetTester tester, String label) => tester
    .widget<FilledButton>(find.widgetWithText(FilledButton, label))
    .onPressed;

Slider _slider(WidgetTester tester) =>
    tester.widget<Slider>(find.byType(Slider));

const _next = 'Forward one frame';
const _back = 'Back one frame';

void main() {
  testWidgets('each step is one real frame, with its own time, and what is '
      'confirmed is what is on screen', (tester) async {
    final reader = ManualReader(_uneven);
    final container = await _open(tester, reader);
    expect(find.text('0.00 s'), findsOneWidget);
    await _step(tester, reader, _next, 1);
    expect(find.text('0.03 s'), findsOneWidget);
    await _step(tester, reader, _next, 2);
    expect(find.text('0.05 s'), findsOneWidget);
    await _step(tester, reader, _next, 3);
    expect(find.text('0.15 s'), findsOneWidget);
    expect(find.byTooltip(_next), findsOneWidget);
    await _step(tester, reader, _back, 2);
    await tester.tap(find.text('This moment'));
    final contact = container.read(personSelectionControllerProvider).contact!;
    // The third usable frame is the fourth the decoder gives.
    expect((contact.timeMs, contact.frameIndex), (50, 3));
    expect(find.text('0.05 s'), findsOneWidget);
  });

  testWidgets('while a frame loads the time is still of the frame on screen '
      'and nothing can be confirmed', (tester) async {
    final reader = ManualReader(_uneven);
    await _open(tester, reader);
    await tester.tap(find.byTooltip(_next));
    await tester.pump();
    await tester.tap(find.byTooltip(_next));
    await tester.pump();
    expect(_slider(tester).value, 2);
    expect(find.text('0.00 s'), findsOneWidget);
    expect(_action(tester, 'This moment'), isNull);
    await _answer(tester, reader, 2);
    expect(find.text('0.05 s'), findsOneWidget);
    expect(_action(tester, 'This moment'), isNotNull);
    await _answer(tester, reader, 1); // Late: it changes nothing.
    expect(find.text('0.05 s'), findsOneWidget);
  });

  for (final (language, first, second) in [
    ('en', '0.000 s', '0.004 s'),
    ('vi', '0,000 giây', '0,004 giây'),
  ]) {
    testWidgets('at 240 frames a second neighbouring frames have different '
        'times in $language, by eye and by ear', (tester) async {
      final reader = ManualReader([0, 4167, 8333, 12500]);
      await _open(tester, reader, locale: Locale(language));
      expect(find.text(first), findsOneWidget);
      expect(_slider(tester).semanticFormatterCallback!(1), second);
      await _step(
        tester,
        reader,
        language == 'en' ? _next : 'Tiến một khung',
        1,
      );
      expect(find.text(second), findsOneWidget);
    });
  }

  testWidgets('a clip of one frame can be confirmed and not stepped', (
    tester,
  ) async {
    final container = await _open(tester, ManualReader([123456]));
    for (final button in [_back, _next]) {
      expect(
        tester
            .widget<IconButton>(
              find.ancestor(
                of: find.byTooltip(button),
                matching: find.byType(IconButton),
              ),
            )
            .onPressed,
        isNull,
      );
    }
    await tester.tap(find.text('This moment'));
    expect(
      container.read(personSelectionControllerProvider).contact!.timeMs,
      0,
    );
  });

  testWidgets('the choice stays on its own frame and body, whatever order the '
      'people come in, through a rebuild', (tester) async {
    final handle = tester.ensureSemantics();
    var readings = 0;
    // Each reading of a frame orders the people the other way round.
    final reader = ManualReader(
      _uneven,
      people: (_) {
        readings += 1;
        return readings.isOdd ? const [_a, _b] : const [_b, _a];
      },
    );
    final container = await _open(tester, reader, contact: false);
    expect(_action(tester, 'Follow this person'), isNull);
    final picture = tester.getRect(find.byKey(const Key('person-frame')));
    await tester.tapAt(
      picture.topLeft + Offset(picture.width * 0.71, picture.height * 0.6),
    );
    await tester.pumpAndSettle();
    expect(find.text('You'), findsOneWidget);

    _slider(tester).onChanged!(1);
    await tester.pump();
    expect(_action(tester, 'Follow this person'), isNull);
    await _answer(tester, reader, 1);
    expect(find.text('You'), findsNothing);
    expect(_action(tester, 'Follow this person'), isNull);

    _slider(tester).onChanged!(0);
    await tester.pump();
    await _answer(tester, reader, 0);
    await _pump(
      tester,
      container,
      contact: false,
      size: const Size(844, 390),
      brightness: Brightness.dark,
    );
    expect(find.text('You'), findsOneWidget);
    await tester.ensureVisible(find.text('Follow this person'));
    await tester.tap(find.text('Follow this person'));
    final person = container.read(personSelectionControllerProvider).person!;
    expect((person.box, person.moment.timeMs), (_b, 0));
    handle.dispose();
  });
}
