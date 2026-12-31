import 'dart:async';

import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// How far the clip is read. [noFrames]: no frame has a usable time. [failed]: it did not open.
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

  /// Takes over [reader] and shows its first frame.
  Future<void> open(ClipFrameReader reader) async {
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
    ClipTimeline? timeline;
    try {
      timeline = await reader.open();
    } on Object {
      // Never show raw exception text: it may carry a path.
      timeline = null;
    }
    if (!_current(request)) return;
    if (timeline == null || timeline.isEmpty) {
      state = PersonSelectionState(
        status: timeline == null ? ClipStatus.failed : ClipStatus.noFrames,
      );
      return;
    }
    state = PersonSelectionState(
      status: ClipStatus.ready,
      timeline: timeline,
      loading: true,
    );
    await _read(0);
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
    try {
      frame = await reader.frameAt(index);
    } on Object {
      frame = null;
    }
    if (!_current(request)) return;
    if (frame == null || frame.moment != state.timeline.moments[index]) {
      // What is selected is again what is on screen.
      final shown = state.shown;
      state = state.copyWith(
        selected: shown == null
            ? 0
            : state.timeline.moments.indexOf(shown.moment),
        loading: false,
        readFailed: true,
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

  Future<void> _close(ClipFrameReader reader) async {
    try {
      await reader.close();
    } on Object {
      // Nothing can be done for a reader that fails to close, and nothing waits for it.
    }
  }
}
