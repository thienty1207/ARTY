import 'dart:async';

import 'package:arty/features/person_selection/application/person_selection_controller.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'manual_reader.dart';

const _a = FoundPerson(left: 0.1, top: 0.3, right: 0.3, bottom: 0.9);
const _b = FoundPerson(left: 0.6, top: 0.3, right: 0.8, bottom: 0.9);

/// Variable frame rate, the first stamp not 0: frames at 0, 33, 50 and 150 ms.
const _times = <int?>[7000000, 7033000, 7050000, 7150000];

ManualReader _reader([List<int?> times = _times]) =>
    ManualReader(times, people: (_) => const [_a, _b]);

(ProviderContainer, PersonSelectionController) _start() {
  final container = ProviderContainer();
  container.listen(personSelectionControllerProvider, (_, _) {});
  addTearDown(container.dispose);
  return (
    container,
    container.read(personSelectionControllerProvider.notifier),
  );
}

/// A controller with frame 0 of [reader] on screen.
Future<(ProviderContainer, PersonSelectionController)> _opened(
  ManualReader reader,
) async {
  final (container, controller) = _start();
  unawaited(controller.open(reader));
  await pumpEventQueue();
  await reader.answer(0);
  return (container, controller);
}

extension on ProviderContainer {
  PersonSelectionState get now => read(personSelectionControllerProvider);
}

void main() {
  test('opening shows the first frame, and nothing can be confirmed before it '
      'is there', () async {
    final reader = _reader();
    final (container, controller) = _start();
    unawaited(controller.open(reader));
    await pumpEventQueue();
    expect(container.now.status, ClipStatus.ready);
    expect(container.now.loading, isTrue);
    expect(container.now.shown, isNull);
    await reader.answer(0);
    expect(container.now.loading, isFalse);
    expect(container.now.shown!.moment, reader.timeline.moments[0]);
    expect(container.now.selected, 0);
  });

  test('a confirm tried while a frame loads gives nothing', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    final first = container.now.shown!;
    controller.choose(first, 1);
    unawaited(controller.show(1));
    expect(container.now.loading, isTrue);
    expect(controller.confirmPerson(first), isNull);
    expect(controller.confirmContact(first), isNull);
    expect(container.now.person, isNull);
    expect(container.now.contact, isNull);
  });

  test('what is confirmed is the frame on screen, and only that one', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    final first = container.now.shown!;
    unawaited(controller.show(2));
    await reader.answer(2);
    final shown = container.now.shown!;
    expect(controller.confirmContact(first), isNull);
    expect(controller.confirmContact(shown)!.timeMs, 50);
    expect(container.now.contact, shown.moment);
    controller.choose(shown, 1);
    final person = controller.confirmPerson(shown)!;
    expect((person.moment.timeMs, person.box), (50, _b));
    expect(container.now.person!.box, _b);
  });

  test('a tap on a frame that has just been replaced chooses nobody', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    final first = container.now.shown!;
    unawaited(controller.show(1));
    await reader.answer(1);
    controller.choose(first, 0);
    expect(container.now.choice.anchor, isNull);
  });

  test(
    '"nobody here" said of the frame before does not stay on the next one',
    () async {
      final reader = _reader();
      final (container, controller) = await _opened(reader);
      unawaited(controller.show(1));
      controller.tapNobody();
      await reader.answer(1);
      expect(container.now.choice.missed, isFalse);
    },
  );

  test('answers out of order: the latest request wins', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    unawaited(controller.show(1));
    unawaited(controller.show(3));
    await reader.answer(3);
    await reader.answer(1);
    expect(container.now.shown!.moment.timeMs, 150);
    expect(container.now.loading, isFalse);

    unawaited(controller.show(1));
    unawaited(controller.show(2));
    await reader.answer(1); // Too old to be shown.
    expect(container.now.shown!.moment.timeMs, 150);
    expect(container.now.loading, isTrue);
    await reader.answer(2);
    expect(container.now.shown!.moment.timeMs, 50);
  });

  test(
    'seeking back shows the choice again, seeking forward does not',
    () async {
      final reader = _reader();
      final (container, controller) = await _opened(reader);
      controller.choose(container.now.shown!, 1);
      unawaited(controller.show(3));
      await reader.answer(3);
      expect(container.now.choice.chosenIn(container.now.shown!), isNull);
      unawaited(controller.show(0));
      await reader.answer(0);
      expect(container.now.choice.chosenIn(container.now.shown!), 1);
    },
  );

  test('a request for the frame already asked for is not made twice, and one '
      'beyond the clip goes to its end', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    unawaited(controller.show(0));
    unawaited(controller.show(2));
    unawaited(controller.show(2));
    expect(reader.asked, [0, 2]);
    unawaited(controller.show(99));
    unawaited(controller.show(-4));
    expect(reader.asked, [0, 2, 3, 0]);
    expect(container.now.selected, 0);
  });

  test('a replaced clip leaves nothing behind: choice, mark and pending '
      'answers', () async {
    final old = _reader();
    final (container, controller) = await _opened(old);
    final shown = container.now.shown!;
    controller.choose(shown, 0);
    controller.confirmPerson(shown);
    controller.confirmContact(shown);
    unawaited(controller.show(2));

    final next = _reader([0, 40000]);
    unawaited(controller.open(next));
    expect(old.closed, 1);
    expect(container.now.shown, isNull);
    expect(container.now.person, isNull);
    expect(container.now.contact, isNull);
    expect(container.now.choice.anchor, isNull);
    await pumpEventQueue();
    await old.answer(2);
    expect(container.now.shown, isNull);
    expect(container.now.loading, isTrue);
    await next.answer(0);
    expect(container.now.timeline.length, 2);
  });

  test('a clip replaced while it opens is never read', () async {
    final slow = _reader()..opening = Completer<ClipTimeline>();
    final next = _reader([0]);
    final (container, controller) = _start();
    unawaited(controller.open(slow));
    unawaited(controller.open(next));
    slow.opening!.complete(slow.timeline);
    await pumpEventQueue();
    expect(slow.asked, isEmpty);
    expect(slow.closed, 1);
    expect(container.now.timeline.length, 1);
  });

  test(
    'leaving closes the reader once, and a late answer is dropped',
    () async {
      final reader = _reader();
      final (container, controller) = await _opened(reader);
      unawaited(controller.show(1));
      container.dispose();
      expect(reader.closed, 1);
      await reader.answer(1);
      final late = _reader();
      await controller.open(late);
      expect(late.closed, 1);
      expect(late.asked, isEmpty);
      expect(reader.closed, 1);
    },
  );

  test('a clip with no usable frame, or one that cannot be opened, is a state '
      'and not a crash', () async {
    final empty = _reader([null, null]);
    final (container, controller) = _start();
    await controller.open(empty);
    expect(container.now.status, ClipStatus.noFrames);
    expect(container.now.loading, isFalse);
    await controller.show(0);
    expect(empty.asked, isEmpty);

    final broken = _reader()..opening = Completer<ClipTimeline>();
    final done = controller.open(broken);
    broken.opening!.completeError(StateError('no codec'));
    await done;
    expect(container.now.status, ClipStatus.failed);
    expect(container.now.loading, isFalse);
  });

  test('why a clip did not open is kept, and nothing of an unexpected error '
      'but that it happened', () async {
    Future<PersonSelectionState> openFailing(Object error) async {
      final reader = _reader()..opening = Completer<ClipTimeline>();
      final (container, controller) = _start();
      final done = controller.open(reader);
      reader.opening!.completeError(error);
      await done;
      return container.now;
    }

    const failure = ClipReadFailure(
      'unsupported_pixel_format',
      cause: ReadCause.hdrTransfer,
    );
    expect((await openFailing(failure)).failure, failure);
    expect(
      (await openFailing(StateError('/data/user/0/clip.mp4'))).failure,
      const ClipReadFailure('unknown'),
    );
    final (container, controller) = _start();
    await controller.open(_reader([null]));
    expect(container.now.failure, const ClipReadFailure('no_frames'));
  });

  test('a cancelled opening is no error', () async {
    final reader = _reader()..opening = Completer<ClipTimeline>();
    final (container, controller) = _start();
    final done = controller.open(reader);
    reader.opening!.completeError(const ClipReadFailure('cancelled'));
    await done;
    expect(container.now.status, ClipStatus.none);
    expect(container.now.loading, isFalse);
    expect(container.now.failure, isNull);
  });

  test('a frame that cannot be read keeps its reason until another frame is '
      'asked for', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    unawaited(controller.show(2));
    await reader.fail(2, const ClipReadFailure('decode_stalled'));
    expect(container.now.status, ClipStatus.ready);
    expect(container.now.failure, const ClipReadFailure('decode_stalled'));
    unawaited(controller.show(1));
    expect(container.now.failure, isNull);
    await reader.answer(1);
    expect(container.now.failure, isNull);
  });

  test('a cancelled frame is no error: the one on screen stays', () async {
    final reader = _reader();
    final (container, controller) = await _opened(reader);
    unawaited(controller.show(2));
    await reader.fail(2, const ClipReadFailure('cancelled'));
    expect(container.now.readFailed, isFalse);
    expect(container.now.failure, isNull);
    expect(container.now.loading, isFalse);
    expect(container.now.selected, 0);
  });

  test('a first frame that cannot be read leaves nothing to choose on, so the '
      'clip has failed; cancelled, it is no error', () async {
    for (final (code, status) in [
      ('decode_failed', ClipStatus.failed),
      ('cancelled', ClipStatus.none),
    ]) {
      final reader = _reader();
      final (container, controller) = _start();
      unawaited(controller.open(reader));
      await pumpEventQueue();
      await reader.fail(0, ClipReadFailure(code));
      expect(container.now.status, status, reason: code);
      expect(container.now.loading, isFalse, reason: code);
      expect(
        container.now.failure,
        status == ClipStatus.failed ? ClipReadFailure(code) : null,
        reason: code,
      );
    }
  });

  test(
    'a frame that cannot be read leaves the one on screen selected',
    () async {
      final reader = _reader();
      final (container, controller) = await _opened(reader);
      unawaited(controller.show(2));
      await reader.fail(2);
      expect(container.now.readFailed, isTrue);
      expect(container.now.loading, isFalse);
      expect(container.now.selected, 0);
      expect(container.now.shown!.moment.timeMs, 0);
      unawaited(controller.show(2));
      expect(container.now.readFailed, isFalse);
      await reader.answer(2);
      expect(container.now.shown!.moment.timeMs, 50);
    },
  );

  test(
    'an answer with another frame than the one asked for is refused',
    () async {
      final reader = _reader();
      final (container, controller) = await _opened(reader);
      unawaited(controller.show(2));
      await reader.answer(2, as: reader.frame(1));
      expect(container.now.readFailed, isTrue);
      expect(container.now.shown!.moment.timeMs, 0);
    },
  );

  test(
    '"I can\'t tell" takes the mark back and can itself be taken back',
    () async {
      final reader = _reader();
      final (container, controller) = await _opened(reader);
      controller.confirmContact(container.now.shown!);
      controller.cannotTell();
      expect((container.now.contact, container.now.cantTell), (null, true));
      controller.pickAgain();
      expect(container.now.cantTell, isFalse);
    },
  );
}
