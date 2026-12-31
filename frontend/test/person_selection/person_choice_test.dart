import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter_test/flutter_test.dart';

const _a = FoundPerson(left: 0.1, top: 0.3, right: 0.3, bottom: 0.9);
const _b = FoundPerson(left: 0.6, top: 0.3, right: 0.8, bottom: 0.9);

FramePeople _frame(int index, List<FoundPerson> people) => FramePeople(
  moment: FrameMoment(frameIndex: index, timeMs: index * 40),
  people: people,
);

/// The user chose [_b] in frame 10.
final _chosen = const PersonChoice().chose(_frame(10, [_a, _b]), 1);

void main() {
  test('people found in another order: the same body stays chosen', () {
    // A box of equal values, not the same object, as a second reading gives.
    final again = FoundPerson(
      left: _b.left,
      top: _b.top,
      right: _b.right,
      bottom: _b.bottom,
    );
    final frame = _frame(10, [again, _a]);
    expect(_chosen.chosenIn(frame), 0);
    expect(_chosen.personIn(frame)!.box, _b);
  });

  test('the chosen body is no longer found: nobody is chosen', () {
    const c = FoundPerson(left: 0.4, top: 0.3, right: 0.5, bottom: 0.9);
    final frame = _frame(10, [_a, c]);
    expect(_chosen.chosenIn(frame), isNull);
    expect(_chosen.personIn(frame), isNull);
  });

  test('another frame shows nobody chosen, coming back shows the choice', () {
    expect(_chosen.chosenIn(_frame(11, [_a, _b])), isNull);
    expect(_chosen.moved().chosenIn(_frame(10, [_a, _b])), 1);
  });

  test('two people who swap places are not followed by their place', () {
    expect(_chosen.chosenIn(_frame(20, [_b, _a])), isNull);
  });

  test('one person becomes several: nobody is chosen for the user', () {
    const choice = PersonChoice();
    expect(choice.chosenIn(_frame(0, [_a])), 0);
    expect(choice.chosenIn(_frame(1, [_a, _b])), isNull);
  });

  test('several become one: he is chosen beforehand, and what the user chose '
      'earlier is still there on its own frame', () {
    final alone = _frame(30, [_a]);
    expect(_chosen.chosenIn(alone), 0);
    expect(_chosen.personIn(alone)!.moment, alone.moment);
    expect(_chosen.chosenIn(_frame(10, [_a, _b])), 1);
  });

  test('an empty frame has nobody', () {
    expect(_chosen.chosenIn(_frame(40, [])), isNull);
  });
}
