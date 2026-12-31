import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

/// A big figure on the left, a middle one, and a small one far away on the right.
const _three = [
  FoundPerson(left: 0.08, top: 0.30, right: 0.30, bottom: 0.95),
  FoundPerson(left: 0.42, top: 0.35, right: 0.56, bottom: 0.80),
  FoundPerson(left: 0.80, top: 0.20, right: 0.84, bottom: 0.30),
];

/// Keeps the choice the way a caller of the screen does.
class _Host extends StatefulWidget {
  const _Host({this.people = _three, this.role = VideoRole.personal});

  final List<FoundPerson> people;
  final VideoRole role;

  @override
  State<_Host> createState() => _HostState();
}

class _HostState extends State<_Host> {
  PersonChoice choice = const PersonChoice();
  int confirmed = 0;

  /// Frames at 0 and 2 s; the second one is on screen.
  final timeline = ClipTimeline.fromSourceTimes([0, 2000000]);
  late final shown = ShownFrame(
    moment: timeline.moments[1],
    people: widget.people,
    picture: const ColoredBox(color: Colors.transparent),
    aspectRatio: 3 / 4,
  );

  @override
  Widget build(BuildContext context) => ChoosePersonScreen(
    texts: proposedPersonSelectionTexts(const Locale('en')),
    role: widget.role,
    shown: shown,
    timeline: timeline,
    selected: 1,
    aspectRatio: 1,
    choice: choice,
    onChoose: (i) => setState(() => choice = choice.chose(shown, i)),
    onTapNobody: () => setState(() => choice = choice.tappedNobody()),
    onFrameChanged: (_) {},
    onConfirm: () => confirmed++,
  );
}

Finder get _frame => find.byKey(const Key('person-frame'));

Offset _at(WidgetTester tester, double x, double y) {
  final rect = tester.getRect(_frame);
  return rect.topLeft + Offset(rect.width * x, rect.height * y);
}

SemanticsNode _person(WidgetTester tester, int number) =>
    tester.getSemantics(find.bySemanticsLabel('Person $number'));

bool _selected(SemanticsNode node) =>
    node.flagsCollection.isSelected.toBoolOrNull() ?? false;

bool _enabled(WidgetTester tester) =>
    tester
        .widget<FilledButton>(
          find.widgetWithText(FilledButton, 'Follow this person'),
        )
        .onPressed !=
    null;

const _chosenText =
    'ARTY will follow this person. Not right? Tap someone else.';
const _oneHint = 'Not this person? Move to another moment.';
const _nobodyText =
    'No one found here. Tap the body, or move to a clearer moment.';

void main() {
  testWidgets('nobody is chosen among several and the button is off', (
    tester,
  ) async {
    await pumpPersonScreen(tester, const _Host());
    expect(find.text('Tap yourself in the video'), findsOneWidget);
    expect(_enabled(tester), isFalse);
    expect(find.text('You'), findsNothing);
    expect(find.text(_chosenText), findsNothing);
  });

  testWidgets('a tap beside a small far figure chooses it', (tester) async {
    final handle = tester.ensureSemantics();
    await pumpPersonScreen(tester, const _Host());
    // 20 dp to the right of the middle of a figure about 14 dp wide.
    await tester.tapAt(_at(tester, 0.82, 0.25) + const Offset(20, 0));
    await tester.pumpAndSettle();
    expect(_selected(_person(tester, 3)), isTrue);
    expect(_selected(_person(tester, 1)), isFalse);
    expect(find.text('You'), findsOneWidget);
    expect(find.text(_chosenText), findsOneWidget);
    expect(_enabled(tester), isTrue);
    handle.dispose();
  });

  testWidgets('the nearest of two close figures wins', (tester) async {
    final handle = tester.ensureSemantics();
    await pumpPersonScreen(
      tester,
      const _Host(
        people: [
          FoundPerson(left: 0.40, top: 0.40, right: 0.44, bottom: 0.60),
          FoundPerson(left: 0.50, top: 0.40, right: 0.54, bottom: 0.60),
        ],
      ),
    );
    await tester.tapAt(_at(tester, 0.485, 0.5));
    await tester.pumpAndSettle();
    expect(_selected(_person(tester, 2)), isTrue);
    expect(_selected(_person(tester, 1)), isFalse);
    handle.dispose();
  });

  testWidgets('a tap on nobody says so and keeps the choice', (tester) async {
    final handle = tester.ensureSemantics();
    await pumpPersonScreen(tester, const _Host());
    await tester.tapAt(_at(tester, 0.19, 0.6));
    await tester.pumpAndSettle();
    await tester.tapAt(_at(tester, 0.72, 0.75));
    await tester.pumpAndSettle();
    expect(find.text(_nobodyText), findsOneWidget);
    expect(_selected(_person(tester, 1)), isTrue);
    expect(_enabled(tester), isTrue);
    handle.dispose();
  });

  testWidgets('the choice changes with a tap on somebody else', (tester) async {
    final handle = tester.ensureSemantics();
    await pumpPersonScreen(tester, const _Host());
    await tester.tapAt(_at(tester, 0.19, 0.6));
    await tester.pumpAndSettle();
    await tester.tapAt(_at(tester, 0.49, 0.6));
    await tester.pumpAndSettle();
    expect(_selected(_person(tester, 2)), isTrue);
    expect(_selected(_person(tester, 1)), isFalse);
    expect(find.text('You'), findsOneWidget);
    handle.dispose();
  });

  for (final (role, question) in [
    (VideoRole.personal, 'Is this you?'),
    (VideoRole.reference, 'Is this the player to compare with?'),
  ]) {
    testWidgets('one person alone, ${role.name}: the question is whether this '
        'is the one, and one tap confirms', (tester) async {
      await pumpPersonScreen(
        tester,
        _Host(
          role: role,
          people: const [
            FoundPerson(left: 0.3, top: 0.2, right: 0.7, bottom: 0.9),
          ],
        ),
      );
      expect(find.text(question), findsOneWidget);
      expect(find.text(_oneHint), findsOneWidget);
      // Nobody else to tap: no word of it.
      expect(find.text(_chosenText), findsNothing);
      final host = tester.state<_HostState>(find.byType(_Host));
      expect(host.confirmed, 0);
      await tester.tap(find.text('Yes, follow this person'));
      expect(host.confirmed, 1);
    });
  }

  testWidgets('the reference video has its own title and label', (
    tester,
  ) async {
    await pumpPersonScreen(tester, const _Host(role: VideoRole.reference));
    expect(find.text('Tap the player to compare with'), findsOneWidget);
    await tester.tapAt(_at(tester, 0.19, 0.6));
    await tester.pumpAndSettle();
    expect(find.text('Idol'), findsOneWidget);
    expect(find.text('You'), findsNothing);
  });

  testWidgets('every person can be chosen by a screen reader, 48 dp or more', (
    tester,
  ) async {
    final handle = tester.ensureSemantics();
    await pumpPersonScreen(tester, const _Host(), size: const Size(320, 568));
    for (var number = 1; number <= 3; number++) {
      final node = _person(tester, number);
      expect(node.flagsCollection.isButton, isTrue);
      expect(node.rect.width, greaterThanOrEqualTo(48));
      expect(node.rect.height, greaterThanOrEqualTo(48));
    }
    tester.platformDispatcher.onSemanticsActionEvent!(
      SemanticsActionEvent(
        type: SemanticsAction.tap,
        nodeId: _person(tester, 3).id,
        viewId: tester.view.viewId,
      ),
    );
    await tester.pumpAndSettle();
    expect(_selected(_person(tester, 3)), isTrue);
    handle.dispose();
  });
}
