import 'dart:async';

import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:material_ui/material_ui.dart';

/// A reader whose answers the test gives, one by one and in any order.
class ManualReader implements ClipFrameReader {
  ManualReader(List<int?> sourceTimesUs, {this.people = _nobody})
    : timeline = ClipTimeline.fromSourceTimes(sourceTimesUs);

  static List<FoundPerson> _nobody(int index) => const [];

  final ClipTimeline timeline;
  final List<FoundPerson> Function(int index) people;

  /// Frames asked for and not yet answered.
  final pending = <(int, Completer<ShownFrame>)>[];

  /// Every frame ever asked for.
  final asked = <int>[];
  int closed = 0;

  /// Set to make [open] wait, or fail.
  Completer<ClipTimeline>? opening;

  @override
  Future<ClipTimeline> open() => opening?.future ?? Future.value(timeline);

  @override
  Future<ShownFrame> frameAt(int index) {
    asked.add(index);
    final answer = Completer<ShownFrame>();
    pending.add((index, answer));
    return answer.future;
  }

  @override
  Future<void> close() async => closed++;

  ShownFrame frame(int index) => ShownFrame(
    moment: timeline.moments[index],
    people: people(index),
    picture: const ColoredBox(color: Colors.transparent),
    aspectRatio: 3 / 4,
  );

  Completer<ShownFrame> _take(int index) {
    final at = pending.indexWhere((request) => request.$1 == index);
    return pending.removeAt(at).$2;
  }

  /// Answers the oldest request for [index], with [as] when the reader is to answer wrongly.
  Future<void> answer(int index, {ShownFrame? as}) async {
    _take(index).complete(as ?? frame(index));
    await _takeIn();
  }

  Future<void> fail(int index, [Object? error]) async {
    _take(index).completeError(error ?? StateError('cannot decode'));
    await _takeIn();
  }
}

/// Lets an answer be taken in. Microtasks only: a widget test's clock does not run timers by
/// itself.
Future<void> _takeIn() async {
  for (var i = 0; i < 20; i++) {
    await Future<void>.value();
  }
}
