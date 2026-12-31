/// The choice and following of one person: `SelectedSubject` of backend/app/tools/subject_select.py
/// with the decisions of its version 3 (ADR-031, ADR-033).
///
/// Not here: version 7 (`alone`) and the region that stays (`fixed`), which are not in use;
/// following without the test of the shirt; the times of the stages.
library;

import 'dart:math' as math;

import 'bodies.dart';
import 'pictures.dart';
import 'regions.dart';
import 'tracks.dart';

/// Added on every side of a box, as a share of that side, before the landmarks in it are counted.
const _boxSlack = 0.15;

/// The share of his landmarks that a box has to hold, and of its longer side that he has to fill.
const _minInside = 0.9;
const _minExtent = 0.45;

/// Body lengths in sight around the person at most, however long he is unseen.
const _maxMargin = 1.0;

/// Body lengths beyond how far he can have got, so that somebody at that limit is seen whole.
const _context = 0.25;

/// Every 125 ms there is a second, wider look, only to notice the others before they reach him.
const _roundMargin = 1.25;
const _roundMs = 125;

enum SubjectState {
  beforeSelection('before_selection'),
  notStarted('not_started'),
  following('following'),

  unsure('unsure'),
  lost('lost');

  const SubjectState(this.wireName);

  final String wireName;
}

enum SubjectReason {
  beforeSelection('before_selection'),
  noFrameAtThatTime('no_frame_at_that_time'),
  nobodyThere('nobody_there'),
  moreThanOneThere('more_than_one_there'),
  notSeen('not_seen_for_${maxGapMs}_ms'),

  /// A body was seen that may be the chosen one and may be somebody else who looks like him.
  metSomebodyAlike('met_somebody_alike'),

  anotherBody('another_body'),
  torsoDiffers('torso_differs');

  const SubjectReason(this.wireName);

  final String wireName;
}

/// What was said about one picture. [reason] is null only while he is followed; [region] is where
/// he was looked for.
class SubjectStep {
  const SubjectStep(this.ptsMs, this.state, this.reason, [this.region]);

  final int ptsMs;
  final SubjectState state;
  final SubjectReason? reason;
  final Region? region;
}

typedef _Ended = (SubjectState, SubjectReason);

/// Answers for the chosen person only. Several choices, in the order of time: each starts anew at
/// its frame, and nothing of before counts any more, neither his shirt nor the others.
class SelectedSubject {
  SelectedSubject(
    Iterable<SubjectChoice> choices, {
    required this.eyes,
    required this.size,
  }) : choices = List.unmodifiable(choices) {
    if (this.choices.isEmpty) throw ArgumentError('there must be a choice');
    for (var i = 1; i < this.choices.length; i++) {
      if (this.choices[i - 1].timeMs >= this.choices[i].timeMs) {
        throw ArgumentError('each choice must be later than the one before');
      }
    }
  }

  /// Which version of the Python decides so.
  static const version = 3;

  final List<SubjectChoice> choices;
  final FrameEyes eyes;
  final PictureSize size;

  int _chosen = 0;
  late TorsoPatch _torso;
  Track? _followed;
  List<Track> _others = [];
  int? _lookedRound;
  _Ended? _ended = (
    SubjectState.beforeSelection,
    SubjectReason.beforeSelection,
  );

  final List<SubjectStep> _trace = [];

  /// One step for each picture so far.
  List<SubjectStep> get trace => List.unmodifiable(_trace);

  bool _isBusy = false;

  /// His pose in the frame that [eyes] see now, [ptsMs] after the first one of the clip; null when
  /// there is none to give, and the last step of [trace] says why. Every frame is asked for once,
  /// in the order of time and one after the other. After an error nothing more can be asked.
  Future<Pose?> detect(int ptsMs) async {
    if (_isBusy) {
      throw StateError('the last question had an error or has no answer yet');
    }
    _isBusy = true;
    final pose = await _answer(ptsMs);
    _isBusy = false;
    return pose;
  }

  Pose? _say(
    int ptsMs,
    SubjectState state,
    SubjectReason? reason, [
    Region? region,
    Pose? pose,
  ]) {
    _trace.add(SubjectStep(ptsMs, state, reason, region));
    return pose;
  }

  Pose? _unsure(int ptsMs, SubjectReason reason, Region region) =>
      _say(ptsMs, SubjectState.unsure, reason, region);

  /// Nobody is looked for any more: his body and the others are forgotten.
  Pose? _end(
    int ptsMs,
    SubjectState state,
    SubjectReason reason, [
    Region? region,
  ]) {
    _forget((state, reason));
    return _say(ptsMs, state, reason, region);
  }

  void _forget(_Ended ended) {
    _ended = ended;
    _followed = null;
    _others = [];
    _lookedRound = null;
  }

  Future<Pose?> _answer(int ptsMs) async {
    SubjectChoice? choice;
    while (_chosen < choices.length && choices[_chosen].timeMs <= ptsMs) {
      choice = choices[_chosen++];
    }
    if (choice != null) {
      _forget((SubjectState.notStarted, SubjectReason.noFrameAtThatTime));
      if (choice.timeMs == ptsMs) {
        _torso = TorsoPatch(eyes, size);
        return _start(choice, ptsMs);
      }
    }
    if (_ended case (final state, final reason)) {
      return _say(ptsMs, state, reason);
    }
    return _follow(_followed!, ptsMs);
  }

  // ---- the start ----

  Future<Pose?> _start(SubjectChoice choice, int ptsMs) async {
    final found = <Body>[], others = <Body>[];
    var several = false;
    for (final bodies in await _see(choice.startRegions(size), ptsMs)) {
      final chosen = [
        for (final body in bodies)
          if (_isChosen(body, choice)) body,
      ];
      several = several || chosen.length > 1;
      found.addAll(chosen);
      others.addAll(bodies.where((body) => !chosen.contains(body)));
    }
    if (found.isEmpty) {
      return _end(ptsMs, SubjectState.notStarted, SubjectReason.nobodyThere);
    }
    // The first of equals: the closest look.
    final best = found.reduce((a, b) => b.usable > a.usable ? b : a);
    if (several ||
        !found.every((one) => mayBeTheSame(best.measured, one.measured))) {
      return _end(
        ptsMs,
        SubjectState.notStarted,
        SubjectReason.moreThanOneThere,
      );
    }
    _ended = null;
    final him = _followed = Track(best);
    return _confirm(him, best, null, onceEach(others));
  }

  bool _isChosen(Body body, SubjectChoice choice) {
    final around = body.edges;
    switch (choice) {
      case PointChoice():
        final (:x, :y) = choice.at(size);
        return around.left <= x &&
            x <= around.right &&
            around.top <= y &&
            y <= around.bottom;
      case BoxChoice():
        final box = choice.edges(size);
        final wide = box.right - box.left, high = box.bottom - box.top;
        final xSlack = _boxSlack * wide, ySlack = _boxSlack * high;
        var inside = 0, unseen = 0;
        for (var i = 0; i < Pose.landmarks; i++) {
          if (body.pose.x(i).isNaN) unseen++;
          if (body.pose.unusableReason(i) != null) continue;
          final (:x, :y) = body.pose.at(i, size);
          if (box.left - xSlack <= x &&
              x <= box.right + xSlack &&
              box.top - ySlack <= y &&
              y <= box.bottom + ySlack) {
            inside++;
          }
        }
        final extent = wide > high
            ? (around.right - around.left) / wide
            : (around.bottom - around.top) / high;
        return inside >= _minInside * (body.usable + unseen) &&
            extent >= _minExtent;
    }
  }

  // ---- from one picture to the next ----

  Future<Pose?> _follow(Track him, int ptsMs) async {
    final last = him.body.measured, unseenFor = ptsMs - last.ptsMs;
    if (unseenFor > maxGapMs) {
      return _end(ptsMs, SubjectState.lost, SubjectReason.notSeen);
    }
    final margin = math.min(_maxMargin, reachIn(unseenFor) + _context);
    final region = Region.around(him.body.edges, margin * last.height, size);
    var (around, bodies) = await _lookAtHim(him, region, ptsMs);
    // As long as somebody who is not seen could have come here, he counts.
    _others = [
      for (final other in _others)
        if (ptsMs - other.body.measured.ptsMs <= maxGapMs) other,
    ];
    final hasRivals = _others.any((other) => other.alike);
    if (bodies.isNotEmpty && !bodies.any(him.goesOn)) {
      // Of two people who are close the model often reports one only: look at his place alone.
      bodies = onceEach([...bodies, ...await _closeLook(him, ptsMs)]);
    }
    around = [
      for (final body in around)
        if (him.distanceTo(body) > jumpFloor &&
            bodies.every((near) => areApart(body, near)))
          body,
    ];
    final everybody = [...bodies, ...around];
    var fits = bodies.where(him.goesOn).toList();
    final before = _trace.last.state;
    if (fits.isEmpty && !hasRivals && before == SubjectState.following) {
      // From one frame to the next a camera may jerk, if there is nobody to take him for.
      fits = [
        for (final body in bodies)
          if (mayBeTheSame(last, body.measured) &&
              isSamePosture(him.body, body))
            body,
      ];
    }
    if (fits.isEmpty) {
      await _remember(everybody);
      return _unsure(
        ptsMs,
        bodies.isEmpty ? SubjectReason.nobodyThere : SubjectReason.anotherBody,
        region,
      );
    }
    final inHisShirt = <Body>[];
    for (final body in fits) {
      if (await _torso.isSame(body.measured)) inHisShirt.add(body);
    }
    if (inHisShirt.length != 1) {
      await _remember(everybody);
      return _unsure(
        ptsMs,
        inHisShirt.isEmpty
            ? SubjectReason.torsoDiffers
            : SubjectReason.moreThanOneThere,
        region,
      );
    }
    final found = inHisShirt.single;
    final rest = [
      for (final body in everybody)
        if (!identical(body, found)) body,
    ];
    for (final other in _others) {
      if (!other.cannotBeRuledOut(found)) continue;
      if (!other.alike) {
        // He wears something else, but it is he who was here a moment ago.
        if (other.elsewhere &&
            other.body.measured.ptsMs > last.ptsMs &&
            other.goesOn(found)) {
          await _remember(everybody);
          return _unsure(ptsMs, SubjectReason.anotherBody, region);
        }
        continue;
      }
      bool isThere(Body body) => _isThere(him, other, body, found);
      if (rest.any(isThere)) continue;
      final close = (await _closeLook(other, ptsMs)).where(isThere);
      if (close.isNotEmpty) {
        rest.add(close.first);
        continue;
      }
      return _end(
        ptsMs,
        SubjectState.lost,
        SubjectReason.metSomebodyAlike,
        region,
      );
    }
    return _confirm(him, found, region, rest);
  }

  /// The other one is seen beside the chosen one, where that one cannot be.
  bool _isThere(Track him, Track other, Body body, Body found) =>
      other.cannotBeRuledOut(body) &&
      !him.reaches(body) &&
      areApart(body, found);

  /// These bodies are not confirmed as the chosen one: whose are they?
  Future<void> _remember(List<Body> bodies) async {
    final him = _followed, tracks = [..._others], left = [...bodies];
    while (left.isNotEmpty) {
      final near = nearestPair(
        tracks.length,
        left.length,
        reach: (i, j) => tracks[i].reaches(left[j]),
        far: (i, j) => tracks[i].distanceTo(left[j]),
      );
      final Track track;
      final Body body;
      if (near case (final i, final j)) {
        (track, body) = (tracks.removeAt(i), left.removeAt(j));
      } else {
        body = left.removeLast();
        track = Track(body);
        _others.add(track);
      }
      track.sightings++;
      if (await _torso.isSame(body.measured)) track.inHisShirt++;
      if (him != null &&
          him.distanceTo(body) > jumpFloor &&
          !him.reaches(body)) {
        track.elsewhere = true;
      }
      track.see(body);
    }
  }

  Future<Pose?> _confirm(
    Track him,
    Body body,
    Region? region,
    List<Body> others,
  ) async {
    him.see(body);
    await _torso.remember(body.measured);
    await _remember(others);
    // Somebody only ever seen in his place, and not beside him now, was a mistake.
    final ptsMs = body.measured.ptsMs;
    _others = [
      for (final other in _others)
        if (other.elsewhere || other.body.measured.ptsMs == ptsMs) other,
    ];
    return _say(ptsMs, SubjectState.following, null, region, body.pose);
  }

  // ---- looks ----

  Future<List<List<Body>>> _see(List<Region> regions, int ptsMs) async {
    final answers = await eyes.look(regions);
    if (answers.length != regions.length) {
      throw StateError('one answer for each region');
    }
    return [
      for (final (i, poses) in answers.indexed)
        [
          for (final pose in poses)
            ?Body.of(pose.seenIn(regions[i], size), ptsMs, size),
        ],
    ];
  }

  /// Everybody around him, when that look is due, and everybody where he may be now.
  Future<(List<Body>, List<Body>)> _lookAtHim(
    Track him,
    Region region,
    int ptsMs,
  ) async {
    final lookedRound = _lookedRound, tall = him.body.measured.height;
    final isDue = lookedRound == null || ptsMs - lookedRound >= _roundMs;
    if (isDue) _lookedRound = ptsMs;
    final seen = [
      for (final bodies in await _see([
        if (isDue) Region.around(him.body.edges, _roundMargin * tall, size),
        region,
      ], ptsMs))
        onceEach(bodies),
    ];
    return (isDue ? seen.first : const <Body>[], seen.last);
  }

  Future<List<Body>> _closeLook(Track track, int ptsMs) async {
    final margin = _context * track.body.measured.height;
    final region = Region.around(track.body.edges, margin, size);
    return onceEach((await _see([region], ptsMs)).single);
  }
}
