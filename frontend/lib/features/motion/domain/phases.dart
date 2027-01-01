/// `kick_leg_speed` v3: experimental kick phases from the kinematic events of one leg, the same
/// heuristic as `backend/app/modules/motion/phases.py` (see its documentation). Not coach
/// validated; contact is only what the user marks; phases are never split into equal parts.
///
/// Which leg kicked is read from the movement around the contact mark (version 3, ADR-034): see
/// [kickingSide]. The dominant foot is recorded and decides nothing; versions 0 to 2 measured the
/// foot the user had named, also when the other one kicked (W36). Where the movement does not show
/// one leg, there is no kicking leg and no phase. [contactCheck] says whether the movement supports
/// the mark (W37): it looked like a kick there, not that a ball was seen to be struck.
///
/// When the ankle moves faster than in walking but not as fast as a kick seen from the side, the
/// clip alone does not say whether there is a kick (`unclear_kick_motion`): a view from the front,
/// a low frame rate or a hidden ankle can all cause it. The user's mark says that there is a kick,
/// so near a mark an ankle faster than in walking is enough.
///
/// A strike comes after the deepest knee bend: a burst from which the knee bends on is the foot
/// going back, and a deepest bend inside the strike's burst is not the top of a backswing.
///
/// The mark also says which movement is the kick: its strike is the forward swing between the last
/// knee bend before the mark and the mark, never an earlier step. When no strike is near the mark,
/// it contradicts the motion as a whole and all four phases are unknown.
///
/// The top of the backswing is the frame where the knee is bent most. With a mark it is unknown when
/// that bend is too shallow or hidden, when it lies in the fast part of the strike, when the foot goes
/// back again before the mark, or when the foot travels while the knee angle stays the same for longer
/// than [PhaseConfig.maxTurnMs] (from the front). In real kicks the foot flies through the turn, so its
/// speed there says nothing against it. A mark while the knee is still within
/// [PhaseConfig.kneeToleranceDeg] of that bend contradicts the motion.
///
/// Without a mark there is neither a leg nor a phase (`contact_not_marked`): the clip alone does not
/// say which movement is the kick. With [PhaseConfig.guessWithoutMark] the rules look
/// for it all the same, as an experiment for tests and measurements. There, a strike after which the
/// knee bends again and the foot is as fast again may be a run-up step before the kick: that is
/// unclear. Known limits of the guess: it takes a run-up step for the kick when the step is much
/// faster, when the kick has a nearly straight knee, when the strike is hidden or dropped (unless
/// both legs ran about as fast: then there is no leg), and when the foot is as fast as in the strike
/// before the knee is bent most; and it can start the swing at a deeper knee bend of the step
/// before. It needs an observed backswing for the follow-through. A strike in which the other foot
/// goes along is unclear.
///
/// The top of the backswing is unknown when the knee angle is not known shortly before it and after
/// it: the leg may have gone further back out of sight. The same holds for the start of the bend.
///
/// A follow-through in which the knee bends as in a backswing and the foot is as fast again runs into
/// another movement and is unclear: a run-up step marked by mistake is followed by the kick.
library;

import 'dart:math' as math;
import 'dart:typed_data';

import 'geometry.dart';
import 'motion_result.dart';
import 'numbers.dart';
import 'pose_landmarks.dart';
import 'pose_sequence.dart';

const phaseMethod = 'kick_leg_speed';
const phaseMethodVersion = 3;

const _markConflict = 'contact_mark_conflicts_with_motion';

/// Experimental values chosen by hand for the spike; none of them is validated.
class PhaseConfig {
  const PhaseConfig({
    this.minPeakSpeed = 10.0,
    this.maxWalkingSpeed = 6.0,
    this.backswingWindowMs = 600,
    this.maxBackswingKneeDeg = 150.0,
    this.preparationWindowMs = 1000,
    this.minFlexionChangeDeg = 15.0,
    this.kneeToleranceDeg = 5.0,
    this.settleRatio = 0.3,
    this.settleMs = 100,
    this.approachHipSpeed = 1.0,
    this.approachMs = 300,
    this.approachGapMs = 500,
    this.strongRatio = 0.7,
    this.burstGapMs = 100,
    this.carryWindowMs = 400,
    this.samePlace = 0.25,
    this.carryTolerance = 0.25,
    this.secondActionGapMs = 1000,
    this.secondActionMargin = 0.6,
    this.maxStepMs = 200,
    this.minLegRatio = 0.3,
    this.minPhaseCoverage = 0.6,
    this.maxMultipleRatio = 0.1,
    this.sideRatio = 1.5,
    this.spikeRatio = 0.35,
    this.minHipSeparation = 0.15,
    this.maxMarkOffsetMs = 500,
    this.minLeadMs = 200,
    this.edgeLeadMs = 300,
    this.edgeTailMs = 150,
    this.edgeSideRatio = 2.0,
    this.maxTopGapMs = 100,
    this.maxTurnMs = 100,
    this.guessWithoutMark = false,
  });

  final double minPeakSpeed;

  /// The most an ankle is taken to reach in walking. With markers, 6 adults at 5 km/h stayed below
  /// 5.5; at 8 km/h, where most people run, 2 of 13 went beyond 6 (tests.support.walking_speed).
  final double maxWalkingSpeed;
  final int backswingWindowMs;
  final double maxBackswingKneeDeg;
  final int preparationWindowMs;
  final double minFlexionChangeDeg;
  final double kneeToleranceDeg;
  final double settleRatio;
  final int settleMs;
  final double approachHipSpeed;
  final int approachMs;
  final int approachGapMs;
  final double strongRatio;
  final int burstGapMs;
  final int carryWindowMs;

  /// Torso lengths: a foot that moves less than this stays where it is.
  final double samePlace;
  final double carryTolerance;
  final int secondActionGapMs;
  final double secondActionMargin;
  final int maxStepMs;
  final double minLegRatio;
  final double minPhaseCoverage;
  final double maxMultipleRatio;
  final double sideRatio;
  final double spikeRatio;
  final double minHipSeparation;
  final int maxMarkOffsetMs;

  /// A clip that starts later than this before the strike cannot show whether the other leg just
  /// took a step as fast. Set on the 5 adults to develop on.
  final int minLeadMs;

  /// Nearer to the start or the end of the clip than this, a step of the other leg may be cut off:
  /// then the leg must be [edgeSideRatio] times as fast, not [sideRatio]. Set on the same 5 adults.
  final int edgeLeadMs;
  final int edgeTailMs;
  final double edgeSideRatio;

  /// The knee angle is known this shortly before and after the top of the backswing, or the top is
  /// unknown.
  final int maxTopGapMs;

  /// A foot that travels with a bent knee for longer than this gives no time of the turn.
  final int maxTurnMs;

  /// Look for the kick in a clip without a contact mark. The app does not.
  final bool guessWithoutMark;
}

/// Equal knee angles. Landmarks have five decimals, which moves the angle of a small leg by up to about
/// 0.04 degrees: of two frames that are as bent, rounding alone must not choose one.
const _sameDeg = 0.05;

class Kinematics {
  Kinematics({
    required this.times,
    required this.torso,
    required this.ankleSpeed,
    required this.hipSpeed,
    required this.points,
  });

  final List<int?> times;
  final double? torso;
  final Map<Side, Float64List> ankleSpeed;
  final Map<Side, Float64List> hipSpeed;

  /// Display pixels with one-frame leg jumps removed, used only to find phases.
  final Points points;
}

int _joint(Side side, String name) => landmarkIndex['${side.name}_$name']!;

/// Replace a leg joint that jumps away for one frame and straight back by the median of the
/// three frames.
Points _despike(Points points, double torso, double ratio) {
  final result = points.copy();
  final legs = [
    for (final side in Side.values)
      for (final joint in const ['knee', 'ankle']) _joint(side, joint),
  ];
  for (final j in legs) {
    for (var i = 1; i < points.frames - 1; i++) {
      final xs = [for (var k = i - 1; k <= i + 1; k++) points.x(k, j)];
      final ys = [for (var k = i - 1; k <= i + 1; k++) points.y(k, j)];
      if (xs.any((v) => !v.isFinite) || ys.any((v) => !v.isFinite)) continue;
      final mx = median(xs);
      final my = median(ys);
      final dx = points.x(i, j) - mx;
      final dy = points.y(i, j) - my;
      if (math.sqrt(dx * dx + dy * dy) > ratio * torso) {
        result.set(i, j, mx, my);
      }
    }
  }
  return result;
}

/// |step| / dt in torso lengths per second between consecutive timed frames, median of 3.
Float64List _speed(
  Float64List xs,
  Float64List ys,
  List<int?> times,
  double torso,
  int maxStepMs,
) {
  final raw = Float64List(times.length)..fillRange(0, times.length, double.nan);
  int? previous;
  int? before;
  for (var i = 0; i < times.length; i++) {
    final t = times[i];
    if (t == null) continue;
    if (previous != null) {
      final dt = t - before!;
      if (dt > 0 && dt <= maxStepMs) {
        final dx = xs[i] - xs[previous];
        final dy = ys[i] - ys[previous];
        raw[i] = math.sqrt(dx * dx + dy * dy) / dt * 1000 / torso;
      }
    }
    previous = i;
    before = t;
  }
  final smooth = Float64List.fromList(raw);
  for (var i = 0; i < raw.length; i++) {
    if (raw[i].isFinite) {
      smooth[i] = nanMedian([
        for (var k = math.max(0, i - 1); k < math.min(raw.length, i + 2); k++)
          raw[k],
      ]);
    }
  }
  return smooth;
}

Kinematics kinematics(
  PoseSequence sequence,
  Points points,
  PhaseConfig config,
) {
  final times = [for (final f in sequence.frames) f.ptsMs];
  final n = times.length;
  final lengths = <double>[];
  for (final side in Side.values) {
    final shoulder = _joint(side, 'shoulder');
    final hip = _joint(side, 'hip');
    for (var i = 0; i < n; i++) {
      final dx = points.x(i, shoulder) - points.x(i, hip);
      final dy = points.y(i, shoulder) - points.y(i, hip);
      final length = math.sqrt(dx * dx + dy * dy);
      if (length.isFinite) lengths.add(length);
    }
  }
  final torso = lengths.isNotEmpty && median(lengths) > 1
      ? median(lengths)
      : null;
  if (torso == null) {
    final empty = {
      for (final side in Side.values)
        side: Float64List(n)..fillRange(0, n, double.nan),
    };
    return Kinematics(
      times: times,
      torso: null,
      ankleSpeed: empty,
      hipSpeed: empty,
      points: points,
    );
  }
  final steady = _despike(points, torso, config.spikeRatio);
  final ankleSpeed = <Side, Float64List>{};
  final hipSpeed = <Side, Float64List>{};
  for (final side in Side.values) {
    final ankle = _joint(side, 'ankle');
    final hip = _joint(side, 'hip');
    final ax = Float64List(n);
    final ay = Float64List(n);
    final hx = Float64List(n);
    final hz = Float64List(n);
    for (var i = 0; i < n; i++) {
      ax[i] = steady.x(i, ankle) - points.x(i, hip);
      ay[i] = steady.y(i, ankle) - points.y(i, hip);
      hx[i] = points.x(i, hip);
      hz[i] = points.x(i, hip) * 0; // NaN stays NaN
    }
    ankleSpeed[side] = _speed(ax, ay, times, torso, config.maxStepMs);
    hipSpeed[side] = _speed(hx, hz, times, torso, config.maxStepMs);
  }
  return Kinematics(
    times: times,
    torso: torso,
    ankleSpeed: ankleSpeed,
    hipSpeed: hipSpeed,
    points: steady,
  );
}

/// Why the clip cannot be read as one person, in order of priority (W11).
String? inputProblem(PoseSequence sequence, PhaseConfig config) {
  final c = sequence.coverage;
  if (c.framesAnalyzed == 0) return 'no_usable_timestamp';
  if (c.framesWithOnePose == 0 && c.framesMultiplePeople == 0) {
    return 'no_person';
  }
  if (c.framesMultiplePeople > config.maxMultipleRatio * c.framesDecoded) {
    return 'multiple_people';
  }
  if (c.framesWithOnePose == 0) return 'insufficient_coverage';
  return null;
}

double _clipPeak(Kinematics moves) =>
    moves.ankleSpeed.values.map(peakOf).reduce(math.max);

String _noKick(Kinematics moves, PhaseConfig config) =>
    _clipPeak(moves) >= config.maxWalkingSpeed
    ? 'unclear_kick_motion'
    : 'no_kick_motion';

/// How fast this ankle at least was from [since] to [until], as far as the clip goes, or null when
/// a strike may have happened there out of sight (W40).
///
/// While the ankle is lost it has no speed, and neither has the picture in which it comes back. What
/// it travelled meanwhile says how fast it must have been on average, when it comes back within
/// [PhaseConfig.maxStepMs]. When it comes back later or never, a foot can have struck and returned:
/// then less than [PhaseConfig.burstGapMs] of the time asked about may be out of sight. Between two
/// pictures with none in between it is [PhaseConfig.maxStepMs]. An ankle in no picture is not known
/// at all (W41).
double? _leastTopSpeed(
  Kinematics moves,
  Side side,
  int since,
  int until,
  PhaseConfig config,
) {
  final torso = moves.torso;
  final times = moves.times;
  final ankle = landmarkIndex['${side.name}_ankle']!;
  final hip = landmarkIndex['${side.name}_hip']!;
  (double, double) placeAt(int i) => (
    moves.points.x(i, ankle) - moves.points.x(i, hip),
    moves.points.y(i, ankle) - moves.points.y(i, hip),
  );
  final timed = [
    for (final (i, t) in times.indexed)
      if (t != null) (i, t),
  ];
  final seen = [
    for (final (k, (i, t)) in timed.indexed)
      if (placeAt(i) case (final x, final y) when x.isFinite && y.isFinite)
        (order: k, ms: t, x: x, y: y),
  ];
  if (torso == null || seen.isEmpty) return null;
  final before = seen.first.ms - math.max(since, timed.first.$2);
  final after = math.min(until, timed.last.$2) - seen.last.ms;
  if (math.max(before, after) >= config.burstGapMs) return null;
  final speed = moves.ankleSpeed[side]!;
  var top = peakOf([for (final i in _window(times, since, until)) speed[i]]);
  for (var n = 1; n < seen.length; n++) {
    final left = seen[n - 1], back = seen[n];
    if (back.ms <= since || left.ms >= until) continue;
    final ms = back.ms - left.ms;
    final lost = back.order > left.order + 1, long = ms > config.maxStepMs;
    final unseen = math.min(back.ms, until) - math.max(left.ms, since);
    if (long &&
        (unseen > config.maxStepMs || (lost && unseen >= config.burstGapMs))) {
      return null;
    }
    if (lost || long) {
      final dx = back.x - left.x, dy = back.y - left.y;
      final way = math.sqrt(dx * dx + dy * dy) / torso;
      top = math.max(top, way / math.min(ms, config.maxStepMs) * 1000);
    }
  }
  return top;
}

/// The leg that the movement around the mark shows to have kicked, or why none does.
///
/// The faster leg is the one with the fastest ankle within [PhaseConfig.maxMarkOffsetMs] of the
/// mark. The other one is compared as far before and after that moment: a movement about as fast
/// shortly before or after is the beat of a run, not a run-up to a kick or a leg that stands. A leg
/// that was out of sight when it could have struck is no evidence for the other one (see
/// [_leastTopSpeed]), and neither is a clip that shows less than [PhaseConfig.minLeadMs] before the
/// strike. Near an edge of the clip, where a step may be cut off, the leg must be
/// [PhaseConfig.edgeSideRatio] times as fast.
(Side?, String?) _legAtMark(Kinematics moves, int markMs, PhaseConfig config) {
  final times = moves.times;
  final reach = config.maxMarkOffsetMs;
  final near = (markMs - reach, markMs + reach);
  double? leastTopSpeed(Side leg, (int, int) window) =>
      _leastTopSpeed(moves, leg, window.$1, window.$2, config);

  // The fastest moment; of equal speeds the last frame, and on the same frame the left leg.
  (double, int, Side)? strike;
  for (final side in Side.values) {
    final speed = moves.ankleSpeed[side]!;
    for (final i in _window(times, near.$1, near.$2)) {
      if (!speed[i].isFinite) continue;
      if (strike == null ||
          speed[i] > strike.$1 ||
          (speed[i] == strike.$1 && i > strike.$2)) {
        strike = (speed[i], i, side);
      }
    }
  }
  if (strike == null || strike.$1 < config.maxWalkingSpeed) {
    for (final leg in Side.values) {
      final known = leastTopSpeed(leg, near);
      if (known == null || known >= config.maxWalkingSpeed) {
        return (null, 'leg_not_seen_near_mark');
      }
    }
    if (_clipPeak(moves) >= config.minPeakSpeed) {
      return (null, _markConflict); // the kick is somewhere else
    }
    return (null, _noKick(moves, config));
  }
  final (fastest, at, side) = strike;
  final strikeMs = times[at]!;
  final leadMs = strikeMs - times.nonNulls.first;
  final tailMs = times.nonNulls.last - strikeMs;
  final around = (strikeMs - reach, strikeMs + reach);
  final other = side.other;
  final theirs = leastTopSpeed(other, around);
  if (leadMs < config.minLeadMs ||
      leastTopSpeed(other, near) == null ||
      theirs == null) {
    return (null, 'leg_not_seen_near_mark');
  }
  final atEdge = leadMs < config.edgeLeadMs || tailMs < config.edgeTailMs;
  final ratio = atEdge ? config.edgeSideRatio : config.sideRatio;
  if (fastest < ratio * theirs) return (null, 'kicking_side_ambiguous');
  return (side, null);
}

/// The guess without a mark: the leg whose ankle is clearly the fastest of the whole clip.
(Side?, String?) _legOfClip(Kinematics moves, PhaseConfig config) {
  final left = peakOf(moves.ankleSpeed[Side.left]!);
  final right = peakOf(moves.ankleSpeed[Side.right]!);
  final fastest = math.max(left, right);
  if (fastest < config.minPeakSpeed) return (null, _noKick(moves, config));
  if (fastest < config.sideRatio * math.min(left, right)) {
    return (null, 'kicking_side_ambiguous');
  }
  return (left > right ? Side.left : Side.right, null);
}

/// The leg that kicked, from the movement alone. [dominantFoot] is recorded and decides nothing:
/// whoever is left-footed may have kicked with the right (W36, ADR-034).
KickingSide kickingSide(
  Kinematics moves,
  Points points,
  Side? dominantFoot,
  PhaseConfig config, [
  String? refused,
  int? contactPtsMs,
]) {
  final (Side? side, String? reason) = switch (contactPtsMs) {
    _ when refused != null => (null, refused),
    null when !config.guessWithoutMark => (null, 'contact_not_marked'),
    _ when moves.torso == null => (null, 'landmarks_unusable'),
    null => _legOfClip(moves, config),
    final mark => _legAtMark(moves, mark, config),
  };
  return KickingSide(
    dominantFoot: dominantFoot,
    side: side,
    source: side == null ? null : motionInference,
    imageSide: side == null
        ? null
        : _imageSide(points, side, moves.torso, config),
    reason: reason,
  );
}

/// Where the leg appears in the picture; null in a side view, where the hips overlap.
Side? _imageSide(Points points, Side side, double? torso, PhaseConfig config) {
  if (torso == null) return null;
  final mine = _joint(side, 'hip');
  final theirs = _joint(side.other, 'hip');
  final offsets = [
    for (var i = 0; i < points.frames; i++)
      if ((points.x(i, mine) - points.x(i, theirs)).isFinite)
        points.x(i, mine) - points.x(i, theirs),
  ];
  if (offsets.isEmpty) return null;
  final middle = median(offsets);
  if (middle.abs() < config.minHipSeparation * torso) return null;
  return middle > 0 ? Side.right : Side.left;
}

PhaseInterval _unknownPhase(String clipId, PhaseId phase, String reason) =>
    PhaseInterval(
      phaseId: phase,
      clipId: clipId,
      status: unknown,
      startPtsMs: null,
      endPtsMs: null,
      startEvent: null,
      endEvent: null,
      method: phaseMethod,
      methodVersion: phaseMethodVersion,
      validity: unknown,
      coverage: null,
      reason: reason,
    );

List<PhaseInterval> _allUnknown(String clipId, String reason) => [
  for (final phase in PhaseId.values) _unknownPhase(clipId, phase, reason),
];

List<int> _window(List<int?> times, int low, int high) => [
  for (var i = 0; i < times.length; i++)
    if (times[i] case final t? when low <= t && t <= high) i,
];

/// The last frame within [tolerance] of the maximum (or minimum): where it is left.
int? _extreme(
  Iterable<int> frames,
  Float64List values,
  double tolerance, {
  required bool highest,
}) {
  final finite = [
    for (final i in frames)
      if (values[i].isFinite) i,
  ];
  if (finite.isEmpty) return null;
  final sign = highest ? 1.0 : -1.0;
  var best = sign * values[finite.first];
  for (final i in finite) {
    best = math.max(best, sign * values[i]);
  }
  return finite.lastWhere((i) => sign * values[i] >= best - tolerance);
}

/// Runs of frames at least [limit] fast, in time order.
List<List<int>> _bursts(
  List<int?> times,
  Float64List speed,
  double limit,
  int gapMs,
) {
  final bursts = <List<int>>[];
  int? previous;
  for (var i = 0; i < times.length; i++) {
    final t = times[i];
    if (t == null || !speed[i].isFinite || speed[i] < limit) continue;
    if (previous == null || t - previous > gapMs) bursts.add([]);
    bursts.last.add(i);
    previous = t;
  }
  return bursts;
}

/// The deepest knee bend shortly before [peak], when it is bent enough.
int? _backswing(
  List<int?> times,
  Float64List knee,
  int peak,
  PhaseConfig config,
) {
  final peakMs = times[peak]!;
  final before = _window(times, peakMs - config.backswingWindowMs, peakMs);
  final top = _extreme(
    before.where(
      (i) => i < peak,
    ), // noise can bend the knee again on the peak frame
    knee,
    config.kneeToleranceDeg,
    highest: false,
  );
  if (top == null || knee[top] > config.maxBackswingKneeDeg) return null;
  return top;
}

/// Whether the knee angle is known shortly before and shortly after [top]. At the edge of a gap, or
/// of the clip, the knee may have been bent more where it was not seen.
bool _seenToTurn(
  List<int?> times,
  Float64List knee,
  int top,
  PhaseConfig config,
) {
  final topMs = times[top]!;
  bool knownNear(Iterable<int> frames) {
    for (final i in frames) {
      final t = times[i];
      if (t == null || !knee[i].isFinite) continue;
      return (t - topMs).abs() <= config.maxTopGapMs;
    }
    return false;
  }

  return knownNear([for (var i = top - 1; i >= 0; i--) i]) &&
      knownNear([for (var i = top + 1; i < times.length; i++) i]);
}

/// How far below its hip the foot stays at its highest from [peak] on (torso lengths).
double _lowness(List<int?> times, Float64List drop, int peak, int windowMs) {
  final peakMs = times[peak]!;
  var lowest = double.infinity;
  for (final i in _window(times, peakMs, peakMs + windowMs)) {
    if (drop[i].isFinite) lowest = math.min(lowest, drop[i]);
  }
  return lowest;
}

/// Whether the burst at [peak] is the foot going back: before the [following] peak the knee bends
/// clearly deeper than up to here, and it does not open first.
bool _stillBending(
  List<int?> times,
  Float64List knee,
  int peak,
  int following,
  PhaseConfig config,
) {
  final peakMs = times[peak]!;
  var before = double.infinity;
  for (final i in _window(times, peakMs - config.backswingWindowMs, peakMs)) {
    if (knee[i].isFinite) before = math.min(before, knee[i]);
  }
  if (!before.isFinite) return false;
  var deepest = double.infinity;
  for (final i in _window(times, peakMs, peakMs + config.backswingWindowMs)) {
    if (i >= following) break;
    if (!knee[i].isFinite) continue;
    if (knee[i] > deepest + config.kneeToleranceDeg) return false;
    deepest = math.min(deepest, knee[i]);
    if (deepest < before - config.kneeToleranceDeg) return true;
  }
  return false;
}

/// The fastest frame of the strike's burst, its backswing and whether there is a second action.
(int, int?, bool) _strike(
  List<int?> times,
  Float64List speed,
  Float64List knee,
  Float64List drop,
  PhaseConfig config,
) {
  final bursts = _bursts(
    times,
    speed,
    config.strongRatio * peakOf(speed),
    config.burstGapMs,
  );
  final starts = {
    for (final burst in bursts)
      burst.reduce((best, i) => speed[i] > speed[best] ? i : best): burst.first,
  };
  final found = starts.keys.toList();
  final peaks = [
    for (var n = 0; n < found.length; n++)
      if (n + 1 == found.length ||
          !_stillBending(times, knee, found[n], found[n + 1], config))
        found[n],
  ];
  final low = {
    for (final i in peaks) i: _lowness(times, drop, i, config.carryWindowMs),
  };
  final swings = {for (final i in peaks) i: _backswing(times, knee, i, config)};
  final kicks = [
    for (final i in peaks)
      if (swings[i] != null) i,
  ];
  var peak = peaks.first;
  if (kicks.isNotEmpty) {
    final limit =
        kicks.map((i) => low[i]!).reduce(math.min) + config.carryTolerance;
    peak = kicks.firstWhere((i) => low[i]! <= limit);
  }
  final peakMs = times[peak]!;
  final second = peaks.any(
    (i) =>
        (times[i]! - peakMs).abs() >= config.secondActionGapMs &&
        low[i]! <= low[peak]! + config.secondActionMargin,
  );
  var top = swings[peak];
  // The foot turns round at the top; it is not already as fast as in the strike.
  if (top != null &&
      (top >= starts[peak]! || !_seenToTurn(times, knee, top, config))) {
    top = null;
  }
  return (peak, top, second);
}

/// Going back in time from [untilMs]: where the knee was last bent most (or least).
///
/// The search ends where the knee comes back by `minFlexionChangeDeg`: what lies before is another
/// movement. It also ends where the leg is out of sight for longer than `maxStepMs`; an extreme
/// right after such a gap was not seen to be one, and is unknown. The answer is the last frame within
/// [tolerance] (`kneeToleranceDeg`) of the extreme.
int? _lastTurn(
  List<int?> times,
  Float64List values,
  int untilMs,
  PhaseConfig config, {
  required bool highest,
  int sinceMs = 0,
  double? tolerance,
}) {
  final sign = highest ? 1.0 : -1.0;
  final seen = <int>[];
  var best = double.negativeInfinity;
  var later = untilMs;
  for (final i in _window(times, sinceMs, untilMs).reversed) {
    final t = times[i]!;
    if (!values[i].isFinite) continue;
    if (later - t > config.maxStepMs) {
      if (seen.isEmpty || sign * values[seen.last] >= best) return null;
      break;
    }
    if (sign * values[i] < best - config.minFlexionChangeDeg) break;
    seen.add(i);
    best = math.max(best, sign * values[i]);
    later = t;
  }
  return _extreme(
    seen.reversed,
    values,
    tolerance ?? config.kneeToleranceDeg,
    highest: highest,
  );
}

/// The frame of the deepest bend that [last], the last frame near it, belongs to.
int _bentMost(
  List<int?> times,
  Float64List knee,
  int last,
  PhaseConfig config,
) =>
    _lastTurn(
      times,
      knee,
      times[last]!,
      config,
      highest: false,
      tolerance: _sameDeg,
    ) ??
    last;

/// An ankle from the hip of its leg, in torso lengths.
class _Foot {
  _Foot(this.x, this.y);

  final Float64List x;
  final Float64List y;

  bool seen(int i) => x[i].isFinite && y[i].isFinite;

  double distance(int a, int b) {
    final dx = x[a] - x[b];
    final dy = y[a] - y[b];
    return math.sqrt(dx * dx + dy * dy);
  }
}

/// Whether the foot travels while the knee angle stays as it is at [top] for longer than
/// `maxTurnMs`. From the front the angle can stay the same into the strike; then it does not say when
/// the foot turned round. A shorter stay says it well enough, however fast the foot is.
bool _movesWhileBent(
  List<int?> times,
  Float64List knee,
  _Foot foot,
  int top,
  PhaseConfig config,
) {
  final topMs = times[top]!;
  var deepest = double.infinity;
  for (var i = top; i >= 0; i--) {
    final t = times[i];
    if (t == null || !knee[i].isFinite) continue;
    deepest = math.min(deepest, knee[i]);
    if (knee[i] > deepest + config.kneeToleranceDeg) return false;
    if (topMs - t > config.maxTurnMs &&
        foot.distance(i, top) > config.samePlace) {
      return true;
    }
  }
  return false;
}

/// Whether the foot goes back between [top] and the mark, against its way at [peak]. In one strike
/// it only goes forward; a step and the backswing after it go back.
bool _goesBack(
  List<int?> times,
  _Foot foot,
  int top,
  int peak,
  int markMs,
  PhaseConfig config,
) {
  var before = peak - 1; // a speed at the peak needs an earlier frame
  while (times[before] == null || !foot.seen(before)) {
    before--;
  }
  final wayX = foot.x[peak] - foot.x[before];
  final wayY = foot.y[peak] - foot.y[before];
  final length = foot.distance(peak, before);
  var furthest = double.negativeInfinity;
  for (final i in _window(times, times[top]!, markMs)) {
    if (!foot.seen(i)) continue;
    final along = foot.x[i] * wayX + foot.y[i] * wayY;
    furthest = math.max(furthest, along);
    if (furthest - along > config.samePlace * length) return true;
  }
  return false;
}

/// The fastest frame of the strike that the mark points at, and the last frame in which the knee is
/// still about as bent as at the top of its backswing.
///
/// The leg swings forward from its last knee bend to the ball, so what moves before that bend is an
/// earlier step, however fast. Null when nothing near the mark is faster than walking, or when the
/// foot only goes back there.
(int, int?)? _markedStrike(
  List<int?> times,
  Float64List speed,
  Float64List knee,
  _Foot foot,
  int markMs,
  PhaseConfig config,
) {
  int fastestOf(List<int> frames) =>
      frames.reduce((best, i) => speed[i] > speed[best] ? i : best);

  var top = _lastTurn(times, knee, markMs, config, highest: false);
  var since = markMs - config.maxMarkOffsetMs;
  if (top != null) since = math.max(since, times[top]!);
  final near = [
    for (final i in _window(times, since, markMs + config.burstGapMs))
      if (speed[i].isFinite) i,
  ];
  if (near.isEmpty) return null;
  final fastest = fastestOf(near);
  if (speed[fastest] < config.maxWalkingSpeed) return null;
  final burst = _bursts(
    times,
    speed,
    config.strongRatio * speed[fastest],
    config.burstGapMs,
  ).firstWhere((burst) => burst.contains(fastest));
  final peak = fastestOf(burst);
  final peakMs = times[peak]!;
  if ((markMs - peakMs).abs() > config.maxMarkOffsetMs) return null;
  if (top != null &&
      (knee[top] > config.maxBackswingKneeDeg ||
          _bentMost(times, knee, top, config) >= burst.first ||
          peakMs - times[top]! > config.backswingWindowMs ||
          _movesWhileBent(times, knee, foot, top, config) ||
          _goesBack(times, foot, top, peak, markMs, config))) {
    top = null;
  }
  if (top == null && _stillBending(times, knee, peak, times.length, config)) {
    return null; // the foot is going back at the mark: the strike comes later
  }
  if (top != null &&
      !(_seenToTurn(times, knee, top, config) &&
          _seenToTurn(
            times,
            knee,
            _bentMost(times, knee, top, config),
            config,
          ))) {
    top = null;
  }
  return (peak, top);
}

/// Whether a later burst could be the strike as well: after [peak] (and before [until]) the knee
/// bends as deep as in a backswing and then the foot is fast again. A run-up step and the kick after it look like this,
/// and so do a kick and a fast step after it.
bool _strikesAgain(
  List<int?> times,
  Float64List speed,
  Float64List knee,
  int peak,
  PhaseConfig config, {
  int? until,
}) {
  final limit = config.strongRatio * peakOf(speed);
  for (final burst in _bursts(times, speed, limit, config.burstGapMs)) {
    if (burst.first <= peak) continue;
    final fastest = burst.reduce(
      (best, i) => speed[i] > speed[best] ? i : best,
    );
    final bend = _lastTurn(
      times,
      knee,
      times[fastest]!,
      config,
      highest: false,
    );
    if (bend != null &&
        peak < bend &&
        bend < burst.first &&
        (until == null || bend < until) &&
        knee[bend] <= config.maxBackswingKneeDeg) {
      return true;
    }
  }
  return false;
}

/// Whether the other foot goes along with the strike, as when both heels come up in a jump. In a
/// kick the other leg stands, or goes the other way.
bool _legsTogether(Kinematics moves, Side side, int peak, PhaseConfig config) {
  _Foot footOf(Side side) {
    final ankle = _joint(side, 'ankle');
    final hip = _joint(side, 'hip');
    final p = moves.points;
    return _Foot(
      Float64List.fromList([
        for (var i = 0; i < p.frames; i++) p.x(i, ankle) - p.x(i, hip),
      ]),
      Float64List.fromList([
        for (var i = 0; i < p.frames; i++) p.y(i, ankle) - p.y(i, hip),
      ]),
    );
  }

  final mine = footOf(side);
  final theirs = footOf(side.other);
  final peakMs = moves.times[peak]!;
  var along = 0.0;
  var own = 0.0;
  int? before;
  for (final i in _window(
    moves.times,
    peakMs - config.burstGapMs,
    peakMs + config.burstGapMs,
  )) {
    if (!mine.seen(i) || !theirs.seen(i)) continue;
    if (before != null) {
      final x = mine.x[i] - mine.x[before];
      final y = mine.y[i] - mine.y[before];
      along +=
          x * (theirs.x[i] - theirs.x[before]) +
          y * (theirs.y[i] - theirs.y[before]);
      own += x * x + y * y;
    }
    before = i;
  }
  return own > 0 && along * config.sideRatio >= own;
}

(int, String) _settle(
  List<int?> times,
  Float64List speed,
  int peak,
  PhaseConfig config,
) {
  final limit = config.settleRatio * speed[peak];
  (int, int)? start; // (frame, time) where the ankle first slowed down
  var last = peak;
  for (var i = peak + 1; i < times.length; i++) {
    final t = times[i];
    if (t == null) continue;
    last = i;
    if (speed[i].isFinite && speed[i] < limit) {
      start ??= (i, t);
      if (t - start.$2 >= config.settleMs) return (start.$1, 'ankle_slowed');
    } else {
      start = null;
    }
  }
  return (last, 'clip_end');
}

/// First frame of the last run of hip movement that ends shortly before the flexion onset.
int? _approachStart(
  Kinematics moves,
  Side side,
  int onsetMs,
  PhaseConfig config,
) {
  var run = <int>[];
  int? best;
  for (final i in _window(moves.times, 0, onsetMs)) {
    final speed = moves.hipSpeed[side]![i];
    if (speed.isFinite && speed >= config.approachHipSpeed) {
      run.add(i);
      continue;
    }
    if (run.isNotEmpty) {
      final first = moves.times[run.first]!;
      final last = moves.times[run.last]!;
      if (last - first >= config.approachMs &&
          onsetMs - last <= config.approachGapMs) {
        best = run.first;
      }
      run = [];
    }
  }
  if (run.isNotEmpty &&
      moves.times[run.last]! - moves.times[run.first]! >= config.approachMs) {
    best = run.first;
  }
  return best;
}

List<PhaseInterval> segment(
  PoseSequence sequence,
  KickingSide side,
  Kinematics moves,
  int? contactPtsMs,
  PhaseConfig config, [
  String? refused,
]) {
  final clip = sequence.clipId;
  if (refused != null) return _allUnknown(clip, refused);
  if (moves.torso == null) return _allUnknown(clip, 'landmarks_unusable');
  final leg = side.side;
  if (leg == null) {
    return _allUnknown(clip, side.reason ?? 'kicking_side_unknown');
  }
  final points = moves.points;
  final n = sequence.frames.length;
  final hip = _joint(leg, 'hip');
  final knee = _joint(leg, 'knee');
  final ankle = _joint(leg, 'ankle');
  final legSeen = [
    for (var i = 0; i < n; i++)
      points.x(i, hip).isFinite &&
          points.x(i, knee).isFinite &&
          points.x(i, ankle).isFinite,
  ];
  final kneeAngles = Float64List(n);
  for (var i = 0; i < n; i++) {
    kneeAngles[i] = angleAt(
      points.x(i, hip),
      points.y(i, hip),
      points.x(i, knee),
      points.y(i, knee),
      points.x(i, ankle),
      points.y(i, ankle),
    );
  }
  if (legSeen.where((seen) => seen).length < config.minLegRatio * n) {
    return _allUnknown(clip, 'insufficient_coverage');
  }
  final speed = moves.ankleSpeed[leg]!;
  final times = moves.times;
  final foot = _Foot(Float64List(n), Float64List(n));
  for (var i = 0; i < n; i++) {
    foot.x[i] = (points.x(i, ankle) - points.x(i, hip)) / moves.torso!;
    foot.y[i] = (points.y(i, ankle) - points.y(i, hip)) / moves.torso!;
  }
  var (peak, top, second) = _strike(times, speed, kneeAngles, foot.y, config);
  if (second) return _allUnknown(clip, 'multiple_actions');
  if (contactPtsMs == null &&
      _strikesAgain(times, speed, kneeAngles, peak, config)) {
    return _allUnknown(clip, 'unclear_kick_motion');
  }
  (int, int?)? marked;
  if (contactPtsMs != null) {
    marked = _markedStrike(
      times,
      speed,
      kneeAngles,
      foot,
      contactPtsMs,
      config,
    );
    if (marked != null) (peak, top) = marked;
  }
  if (_legsTogether(moves, leg, peak, config)) {
    return _allUnknown(clip, 'unclear_kick_motion');
  }
  if (contactPtsMs != null && marked == null) {
    // No strike is near the mark: nothing says which movement is the kick.
    return _allUnknown(clip, _markConflict);
  }
  final peakMs = times[peak]!;

  int? onset;
  if (top != null) {
    final topMs = times[top]!;
    onset = _lastTurn(
      times,
      kneeAngles,
      topMs,
      config,
      highest: true,
      sinceMs: topMs - config.preparationWindowMs,
    );
    if (onset != null &&
        (kneeAngles[onset] - kneeAngles[top] < config.minFlexionChangeDeg ||
            times[onset] == topMs ||
            !_seenToTurn(times, kneeAngles, onset, config))) {
      onset = null;
    }
  }
  final (settle, settleEvent) = _settle(times, speed, peak, config);
  final boundaryMs = contactPtsMs ?? peakMs;
  final boundaryEvent = contactPtsMs != null
      ? 'user_contact_mark'
      : 'peak_ankle_speed';
  final approach = onset == null
      ? null
      : _approachStart(moves, leg, times[onset]!, config);

  int? at(int? i) => i == null ? null : times[i];

  final turn = top == null ? null : _bentMost(times, kneeAngles, top, config);
  final spans = <(PhaseId, int?, int?, String, String, String)>[
    (
      PhaseId.approach,
      at(approach),
      at(onset),
      'hips_moving',
      'knee_flexion_onset',
      'no_approach_motion_observed',
    ),
    (
      PhaseId.preparation,
      at(onset),
      at(turn),
      'knee_flexion_onset',
      'max_knee_flexion',
      'no_knee_flexion_observed',
    ),
    (
      PhaseId.swing,
      at(turn),
      boundaryMs,
      'max_knee_flexion',
      boundaryEvent,
      'no_backswing_observed',
    ),
    (
      PhaseId.followThrough,
      boundaryMs,
      at(settle),
      boundaryEvent,
      settleEvent,
      'no_motion_after_peak',
    ),
  ];
  final topMs = at(top);
  final settleMs = at(settle);
  final runsOn = _strikesAgain(
    times,
    speed,
    kneeAngles,
    peak,
    config,
    until: settle,
  );
  // A ball cannot be struck while the leg still swings back or is still as bent ([top]), long after
  // that, nor after the foot has slowed.
  final markConflicts =
      contactPtsMs != null &&
      ((topMs != null && contactPtsMs <= topMs) ||
          (topMs != null && contactPtsMs - topMs > config.backswingWindowMs) ||
          (settleEvent == 'ankle_slowed' &&
              settleMs != null &&
              contactPtsMs >= settleMs));
  final result = <PhaseInterval>[];
  for (final (phase, start, end, startEvent, endEvent, missing) in spans) {
    final byMark =
        contactPtsMs != null &&
        (phase == PhaseId.swing || phase == PhaseId.followThrough);
    if (phase == PhaseId.followThrough && contactPtsMs == null && top == null) {
      result.add(_unknownPhase(clip, phase, 'no_backswing_observed'));
      continue;
    }
    if (byMark &&
        (markConflicts || (start != null && end != null && start >= end))) {
      result.add(_unknownPhase(clip, phase, _markConflict));
      continue;
    }
    if (start == null || end == null || start >= end) {
      result.add(_unknownPhase(clip, phase, missing));
      continue;
    }
    if (phase == PhaseId.followThrough && runsOn) {
      result.add(_unknownPhase(clip, phase, 'unclear_kick_motion'));
      continue;
    }
    final inside = _window(times, start, end);
    final usable = inside.where((i) => legSeen[i]).length;
    final ratio = inside.isEmpty
        ? null
        : roundHalfEven(usable / inside.length, 4);
    final covered = Coverage(usable, inside.length, ratio);
    if (ratio == null || inside.length < 2 || ratio < config.minPhaseCoverage) {
      result.add(_unknownPhase(clip, phase, 'insufficient_coverage'));
      continue;
    }
    result.add(
      PhaseInterval(
        phaseId: phase,
        clipId: clip,
        status: 'observed',
        startPtsMs: start,
        endPtsMs: end,
        startEvent: startEvent,
        endEvent: endEvent,
        method: phaseMethod,
        methodVersion: phaseMethodVersion,
        validity: 'experimental_not_coach_validated',
        coverage: covered,
        reason: null,
      ),
    );
  }
  return result;
}

/// The mark, and whether the movement around it looks like a kick: its swing or its follow-through
/// was found. Otherwise the reason that says most.
ContactMark contactCheck(
  KickingSide side,
  List<PhaseInterval> phases,
  int? contactPtsMs,
) {
  if (contactPtsMs == null) return const ContactMark(null);
  final swing = phases.firstWhere((p) => p.phaseId == PhaseId.swing);
  final after = phases.firstWhere((p) => p.phaseId == PhaseId.followThrough);
  if (swing.observed || after.observed) {
    return ContactMark(contactPtsMs, motionCheck: markSupported);
  }
  final against = [swing.reason, after.reason].contains(_markConflict)
      ? _markConflict
      : null;
  return ContactMark(
    contactPtsMs,
    motionCheck: markNotSupported,
    motionReason: side.reason ?? against ?? after.reason ?? swing.reason,
  );
}
