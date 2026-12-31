import 'dart:async';
import 'dart:math' as math;

import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// How far the clip is read. [noFrames]: no frame has a usable time. [failed]: it did not open, or
/// its first frame could not be read.
enum ClipStatus { none, opening, ready, noFrames, failed }

/// One clip on the person selection screens.
class PersonSelectionState {
  const PersonSelectionState({
    this.status = ClipStatus.none,
    this.timeline = ClipTimeline.empty,
    this.selected = 0,
    this.shown,
    this.loading = false,
    this.readFailed = false,
    this.failure,
    this.choice = const PersonChoice(),
    this.person,
    this.contact,
    this.cantTell = false,
  });

  final ClipStatus status;
  final ClipTimeline timeline;

  /// The frame asked for, as an index in the timeline: where the slider stands.
  final int selected;

  /// The frame on screen. While [loading] it is still the one before.
  final ShownFrame? shown;
  final bool loading;

  /// The last frame asked for could not be read.
  final bool readFailed;

  /// Why the clip, or the last frame asked for, could not be read; null when nothing failed.
  final ClipReadFailure? failure;
  final PersonChoice choice;

  /// The confirmed person, or null.
  final PersonAnchor? person;

  /// The confirmed moment the foot meets the ball, or null.
  final FrameMoment? contact;

  /// The user has answered "I can't tell".
  final bool cantTell;

  PersonSelectionState copyWith({
    int? selected,
    ShownFrame? shown,
    bool? loading,
    bool? readFailed,
    ClipReadFailure? failure,
    bool clearFailure = false,
    PersonChoice? choice,
    PersonAnchor? person,
    FrameMoment? contact,
    bool clearContact = false,
    bool? cantTell,
  }) => PersonSelectionState(
    status: status,
    timeline: timeline,
    selected: selected ?? this.selected,
    shown: shown ?? this.shown,
    loading: loading ?? this.loading,
    readFailed: readFailed ?? this.readFailed,
    failure: clearFailure ? null : failure ?? this.failure,
    choice: choice ?? this.choice,
    person: person ?? this.person,
    contact: clearContact ? null : contact ?? this.contact,
    cantTell: cantTell ?? this.cantTell,
  );
}

/// Auto-disposed with the screens: leaving closes the reader.
final personSelectionControllerProvider =
    NotifierProvider.autoDispose<
      PersonSelectionController,
      PersonSelectionState
    >(PersonSelectionController.new);

/// The one place that orders the reader's answers.
///
///  * The latest request wins; a late answer is dropped.
///  * Another clip forgets everything about the one before and closes its reader.
///  * A confirmation is of the frame on screen, never while another one is being read.
class PersonSelectionController extends Notifier<PersonSelectionState> {
  ClipFrameReader? _reader;

  /// Every new clip or frame request takes the next number; an answer for an older one is stale.
  int _request = 0;
  bool _alive = true;

  @override
  PersonSelectionState build() {
    _alive = true;
    ref.onDispose(() {
      _alive = false;
      final reader = _reader;
      _reader = null;
      if (reader != null) unawaited(_close(reader));
    });
    return const PersonSelectionState();
  }

  /// Takes over [reader] and shows its first frame, or the frame at [atTimeMs], with what the
  /// user had already answered there ([choice], [cantTell]).
  Future<void> open(
    ClipFrameReader reader, {
    int? atTimeMs,
    PersonChoice choice = const PersonChoice(),
    bool cantTell = false,
  }) async {
    if (!_alive) return _close(reader);
    if (identical(reader, _reader)) return;
    final old = _reader;
    _reader = reader;
    final request = ++_request;
    state = const PersonSelectionState(
      status: ClipStatus.opening,
      loading: true,
    );
    if (old != null) unawaited(_close(old));
    ClipTimeline timeline;
    try {
      timeline = await reader.open();
    } on Object catch (error) {
      if (_current(request)) state = _failed(_failureOf(error));
      return;
    }
    if (!_current(request)) return;
    if (timeline.isEmpty) {
      state = const PersonSelectionState(
        status: ClipStatus.noFrames,
        failure: ClipReadFailure('no_frames'),
      );
      return;
    }
    final start = atTimeMs == null ? 0 : _indexAt(timeline, atTimeMs);
    state = PersonSelectionState(
      status: ClipStatus.ready,
      timeline: timeline,
      selected: start,
      loading: true,
      choice: choice,
      cantTell: cantTell,
    );
    await _read(start);
  }

  /// Asks for the last frame at or before [timeMs], or the first one.
  Future<void> showTime(int timeMs) => show(_indexAt(state.timeline, timeMs));

  static int _indexAt(ClipTimeline timeline, int timeMs) =>
      math.max(0, timeline.moments.lastIndexWhere((m) => m.timeMs <= timeMs));

  /// Closes the reader and forgets the clip; an answer still to come is dropped.
  void close() {
    if (!_alive) return;
    ++_request;
    final reader = _reader;
    _reader = null;
    state = const PersonSelectionState();
    if (reader != null) unawaited(_close(reader));
  }

  /// Asks for the frame at [index] of the timeline.
  Future<void> show(int index) async {
    if (!_alive || state.status != ClipStatus.ready) return;
    final target = index.clamp(0, state.timeline.length - 1);
    if (target == state.selected &&
        (state.loading ||
            state.shown?.moment == state.timeline.moments[target])) {
      return;
    }
    state = state.copyWith(
      selected: target,
      loading: true,
      readFailed: false,
      clearFailure: true,
      choice: state.choice.moved(),
    );
    await _read(target);
  }

  /// A tap on person [index] of the frame [on].
  void choose(ShownFrame on, int index) {
    if (!_alive || !identical(on, state.shown)) return;
    state = state.copyWith(choice: state.choice.chose(on, index));
  }

  void tapNobody() {
    if (!_alive) return;
    state = state.copyWith(choice: state.choice.tappedNobody());
  }

  /// The person chosen in [displayed], or null when nothing can be confirmed.
  PersonAnchor? confirmPerson(ShownFrame displayed) {
    if (!_onScreen(displayed)) return null;
    final person = state.choice.personIn(displayed);
    if (person != null) state = state.copyWith(person: person);
    return person;
  }

  /// Marks the moment of [displayed] as the contact, or null when nothing can be confirmed.
  FrameMoment? confirmContact(ShownFrame displayed) {
    if (!_onScreen(displayed)) return null;
    state = state.copyWith(contact: displayed.moment, cantTell: false);
    return displayed.moment;
  }

  void cannotTell() {
    if (!_alive) return;
    state = state.copyWith(cantTell: true, clearContact: true);
  }

  void pickAgain() {
    if (!_alive) return;
    state = state.copyWith(cantTell: false);
  }

  bool _onScreen(ShownFrame frame) =>
      _alive && !state.loading && identical(frame, state.shown);

  bool _current(int request) => _alive && request == _request;

  Future<void> _read(int index) async {
    final reader = _reader!;
    final request = ++_request;
    ShownFrame? frame;
    ClipReadFailure? failure;
    try {
      frame = await reader.frameAt(index);
    } on Object catch (error) {
      failure = _failureOf(error);
    }
    if (!_current(request)) return;
    if (frame == null || frame.moment != state.timeline.moments[index]) {
      failure ??= const ClipReadFailure(_unknown);
      final shown = state.shown;
      // With no frame yet there is nothing to stay on.
      if (shown == null) {
        state = _failed(failure);
        return;
      }
      final error = unreadableReasonFor(failure) != null;
      // What is selected is again what is on screen.
      state = state.copyWith(
        selected: state.timeline.moments.indexOf(shown.moment),
        loading: false,
        readFailed: error,
        failure: error ? failure : null,
      );
      return;
    }
    // A tap on the frame before may have met nobody; that says nothing about this one.
    state = state.copyWith(
      shown: frame,
      loading: false,
      choice: state.choice.moved(),
    );
  }

  static const _unknown = 'unknown';

  /// The reader's own failure, or one that says only that something failed: raw exception text is
  /// never kept, it may carry a path.
  static ClipReadFailure _failureOf(Object error) =>
      error is ClipReadFailure ? error : const ClipReadFailure(_unknown);

  /// The clip cannot be used. A cancelled reading is no error: nothing is open.
  static PersonSelectionState _failed(ClipReadFailure failure) =>
      unreadableReasonFor(failure) == null
      ? const PersonSelectionState()
      : PersonSelectionState(status: ClipStatus.failed, failure: failure);

  Future<void> _close(ClipFrameReader reader) async {
    try {
      await reader.close();
    } on Object {
      // Nothing can be done for a reader that fails to close, and nothing waits for it.
    }
  }
}
