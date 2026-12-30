// P17-01 and P17-12: kick phases for a kick filmed from any side, on the invented players of
// backend/tests/unit/test_motion_kick_views.py (the same movements, built again here). Expected
// answers come from how a movement is built, never from the engine.
//
// `knownDefect` is a strict expected failure: it passes only while the requirement is broken, so a
// fix fails the run and the test must become an ordinary `test`.
import 'dart:math' as math;

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

typedef Point = (double, double);
typedef Body = Map<String, Point>;
typedef Motion = Body Function(double t);

const _kickPhases = ['preparation', 'swing', 'follow_through'];
const _index = {
  'left_shoulder': 11,
  'right_shoulder': 12,
  'left_elbow': 13,
  'right_elbow': 14, //
  'left_wrist': 15, 'right_wrist': 16, 'left_hip': 23, 'right_hip': 24,
  'left_knee': 25, 'right_knee': 26, 'left_ankle': 27, 'right_ankle': 28,
};

double _smooth(double t, double start, double end) {
  final u = ((t - start) / (end - start)).clamp(0.0, 1.0);
  return (1 - math.cos(math.pi * u)) / 2;
}

double _rad(double degrees) => degrees * math.pi / 180;

(Point, Point) _leg(Point hip, double thighDeg, double kneeDeg) {
  final thigh = _rad(thighDeg);
  final knee = (hip.$1 + 110 * math.sin(thigh), hip.$2 + 110 * math.cos(thigh));
  final shank = _rad(thighDeg - (180 - kneeDeg));
  return (
    knee,
    (knee.$1 + 100 * math.sin(shank), knee.$2 + 100 * math.cos(shank)),
  );
}

Body _sideView(double hipX, (double, double) right, (double, double) left) {
  const hipY = 400.0;
  final body = <String, Point>{};
  for (final (side, angles, offset) in [
    ('right', right, 4.0),
    ('left', left, -4.0),
  ]) {
    final hip = (hipX + offset, hipY);
    final (knee, ankle) = _leg(hip, angles.$1, angles.$2);
    body['${side}_hip'] = hip;
    body['${side}_knee'] = knee;
    body['${side}_ankle'] = ankle;
    body['${side}_shoulder'] = (hipX + offset, hipY - 150);
    body['${side}_elbow'] = (hipX + offset + 20, hipY - 80);
    body['${side}_wrist'] = (hipX + offset + 60, hipY - 50);
  }
  return body;
}

Motion _turned(Motion motion, double degrees) {
  if (degrees == 0) return motion;
  final forward = math.cos(_rad(degrees));
  final across = 30 * math.sin(_rad(degrees));
  return (t) => motion(t).map(
    (name, p) => MapEntry(name, (
      640 +
          (p.$1 - 640) * forward +
          (name.startsWith('right') ? -across : across),
      p.$2,
    )),
  );
}

Motion _mirrored(Motion motion) =>
    (t) => motion(t).map((name, p) {
      final other = name.startsWith('left') ? 'right' : 'left';
      final joint = name.substring(name.indexOf('_'));
      return MapEntry('$other$joint', (1280 - p.$1, p.$2));
    });

Motion _moved(Motion motion, double scale, double dx, double dy) =>
    (t) => motion(t).map(
      (name, p) => MapEntry(name, (
        640 + (p.$1 - 640) * scale + dx,
        400 + (p.$2 - 400) * scale + dy,
      )),
    );

final Map<String, Object?> _header = {
  ...casesOf(
        loadMotionCases(),
        'cases',
      ).singleWhere((c) => c['name'] == 'single_kick_lite_python')['pose']!
      as Map<String, Object?>,
};

double _five(double v) => double.parse(v.toStringAsFixed(5));

PoseSequence _clip(
  Motion motion, {
  required double seconds,
  required int fps,
  List<String> Function(int frame)? hidden,
  double Function()? noise,
}) {
  final count = (seconds * fps).floor();
  final frames = <Object?>[];
  var last = 0;
  for (var i = 0; i < count; i++) {
    final time = (i * 1000 / fps).round();
    final rows = List.generate(33, (_) => [0.5, 0.5, 0.0, 0.1, 0.99]);
    final gone = hidden?.call(i) ?? const <String>[];
    motion(time / 1000).forEach((name, p) {
      final x = _five(p.$1 / 1280 + (noise == null ? 0 : noise() / 1280));
      final y = _five(p.$2 / 720 + (noise == null ? 0 : noise() / 720));
      rows[_index[name]!] = [x, y, 0.0, gone.contains(name) ? 0.1 : 0.99, 0.99];
    });
    frames.add({
      'index': i,
      'source_pts_ms': time,
      'pts_ms': time,
      'status': 'pose',
      'poses_detected': 1,
      'landmarks': rows,
      'unusable': {
        'low_visibility': [
          for (var j = 0; j < 33; j++)
            if (rows[j][3] < 0.5) j,
        ],
      },
    });
    last = time;
  }
  return PoseSequence.fromJson({
    ..._header,
    'role': 'single',
    'display_width': 1280,
    'display_height': 720,
    'start_source_pts_ms': 0,
    'duration_ms': last,
    'frames': frames,
    'coverage': {
      'frames_decoded': count,
      'frames_analyzed': count,
      'frames_with_one_pose': count,
      'frames_no_pose': 0,
      'frames_multiple_people': 0,
      'frames_without_usable_timestamp': 0,
      'sampling': 'all_frames',
      'pose_ratio': 1.0,
    },
  });
}

/// A right-footed kick; see the class of the same name in the Python test.
class Kick {
  const Kick({
    this.run = 'none',
    this.runS = 1.0,
    this.backS = 0.4,
    this.pauseS = 0.0,
    this.strikeS = 0.5,
    this.backThigh = 30,
    this.knee = 70,
    this.frontThigh = 90,
    this.kneeOpen = 0.6,
    this.stepKnee = 60,
    this.stepAfter = false,
  });

  final String run;
  final double runS, backS, pauseS, strikeS;
  final double backThigh, knee, frontThigh, kneeOpen, stepKnee;
  final bool stepAfter;

  double get strikeStart => runS + backS + pauseS;
  int get topLow => ((runS + backS) * 1000).round();
  int get topHigh => (strikeStart * 1000).round();
  double get seconds => strikeStart + strikeS + 1.2;

  Body body(double t) {
    final start = strikeStart;
    final travel = run == 'none' ? 0.0 : 300 * math.min(t, runS) / runS;
    final hipX = 200 + travel + 100 * _smooth(t, runS, start + 0.2);
    var stride = 0.0, stepBend = 0.0;
    var left = (0.0, 176.0);
    if (run == 'walk' && t < runS) stride = 8 * math.sin(2 * math.pi * 1.5 * t);
    if (run == 'run' && t < runS) {
      final phase = 2 * math.pi * 1.4 * (t - runS);
      final fade = 1 - _smooth(t, runS - 0.15, runS);
      final bend = 175 - stepKnee;
      double up(double at) => math.pow(math.max(0.0, math.cos(at)), 2) * 1.0;
      stride = 30 * math.sin(phase) * fade;
      stepBend = bend * up(phase) * fade;
      left = (
        30 * math.sin(phase + math.pi) * fade,
        176 - bend * up(phase + math.pi) * fade,
      );
    }
    final back = _smooth(t, runS, runS + backS);
    var thigh =
        stride -
        backThigh * back +
        (backThigh + frontThigh) * _smooth(t, start, start + strikeS);
    var bent =
        175 -
        stepBend -
        (175 - knee) * _smooth(t, runS + 0.05 * backS / 0.4, runS + backS) +
        (170 - knee) * _smooth(t, start, start + kneeOpen * strikeS);
    final end = start + strikeS;
    if (stepAfter && t > end) {
      final home = _smooth(t, end, end + 0.4);
      thigh *= 1 - home;
      bent += (176 - bent) * home;
      final swung = math.sin(math.pi * _smooth(t, end + 0.1, end + 0.6));
      left = (35 * swung, 176 - 80 * swung);
    }
    return _sideView(hipX, (thigh, bent), left);
  }

  /// When the ankle passes under the hip in the strike: the mark of the user.
  int get contactMs {
    for (
      var ms = (strikeStart * 1000).round();
      ms < (seconds * 1000).round();
      ms++
    ) {
      final b = body(ms / 1000);
      if (b['right_ankle']!.$1 >= b['right_hip']!.$1) return ms;
    }
    throw StateError('the ankle never passes the hip');
  }
}

ClipMotion _marked(
  Kick kick, {
  double view = 0,
  int fps = 30,
  (int, int)? hiddenMs,
  Side foot = Side.right,
}) {
  final contact = kick.contactMs;
  var motion = _turned(kick.body, view);
  if (foot == Side.left) motion = _mirrored(motion);
  final pose = _clip(
    motion,
    seconds: kick.seconds,
    fps: fps,
    hidden: (frame) {
      final from = (frame * 1000 / fps).round() - contact;
      return hiddenMs != null && from >= hiddenMs.$1 && from < hiddenMs.$2
          ? ['${foot.name}_ankle']
          : const [];
    },
  );
  return analyzeClip(pose, dominantFoot: foot, contactPtsMs: contact);
}

List<Object> _phases(ClipMotion motion) => [
  for (final p in motion.phases) (p.startPtsMs, p.endPtsMs, p.reason),
];

/// The requirement: a swing from the top of the backswing to the mark, or unknown with a reason.
void _expectSwing(Kick kick, ClipMotion motion, [String at = '']) {
  final swing = motion.phases[2];
  if (swing.startPtsMs == null) {
    expect(swing.reason, isNotNull, reason: at);
    return;
  }
  expect(
    swing.startPtsMs,
    inInclusiveRange(kick.topLow - 100, kick.topHigh + 100),
    reason: at,
  );
  expect(swing.endPtsMs, kick.contactMs, reason: at);
}

List<String> _observed(ClipMotion motion) => [
  for (var i = 0; i < motion.phases.length; i++)
    if (motion.phases[i].startPtsMs != null && i > 0) _kickPhases[i - 1],
];

void knownDefect(String name, void Function() requirement) => test(
  '$name [known defect]',
  () => expect(requirement, throwsA(isA<TestFailure>())),
);

Body _standing(double t) => _sideView(400, (0, 178), (0, 178));

Body _walk(double t) {
  final phase = 2 * math.pi * t;
  return _sideView(
    200 + 160 * t,
    (30 * math.sin(phase), 165 - 50 * math.max(0.0, math.cos(phase))),
    (-30 * math.sin(phase), 165 - 50 * math.max(0.0, -math.cos(phase))),
  );
}

Body _onTheGround(Body body, [double rise = 0]) {
  final drop =
      610 - math.max(body['right_ankle']!.$2, body['left_ankle']!.$2) - rise;
  return body.map((name, p) => MapEntry(name, (p.$1, p.$2 + drop)));
}

Motion _squat(double downS) => (t) {
  final deep =
      _smooth(t, 0.5, 0.5 + downS) - _smooth(t, 0.8 + downS, 0.8 + 2 * downS);
  final knee = 178 - 108 * deep;
  final leg = ((180 - knee) / 2, knee);
  return _onTheGround(_sideView(400, leg, leg));
};

double _flight(double t) =>
    math.sin(math.pi * ((t - 1.0) / 0.5).clamp(0.0, 1.0));

Body _jump(double t) {
  final crouch = _smooth(t, 0.5, 0.8) - _smooth(t, 0.8, 1.0);
  final land = _smooth(t, 1.5, 1.65) - _smooth(t, 1.7, 2.1);
  final knee = 178 - 88 * math.max<double>(crouch, land);
  final leg = ((180 - knee) / 2, knee);
  return _onTheGround(_sideView(400, leg, leg), 80 * _flight(t));
}

Body _heelsToSeat(double t) {
  final tuck = _smooth(t, 1.05, 1.25) - _smooth(t, 1.25, 1.45);
  if (tuck == 0) return _jump(t);
  final crouch = _smooth(t, 0.5, 0.8) - _smooth(t, 0.8, 1.0);
  final knee = 178 - 88 * crouch;
  final leg = ((180 - knee) / 2, knee - 110 * tuck);
  final straight = _sideView(
    400,
    ((180 - knee) / 2, knee),
    ((180 - knee) / 2, knee),
  );
  final drop = 610 - straight['right_ankle']!.$2 - 80 * _flight(t);
  return _sideView(
    400,
    leg,
    leg,
  ).map((name, p) => MapEntry(name, (p.$1, p.$2 + drop)));
}

Body _turnRound(double t) {
  final angle = _rad(180 * _smooth(t, 0.5, 1.5));
  return _standing(t).map(
    (name, p) => MapEntry(name, (
      400 +
          (p.$1 - 400) * math.cos(angle) +
          (name.startsWith('left') ? 30 : -30) * math.sin(angle),
      p.$2,
    )),
  );
}

void main() {
  for (final view in [0.0, 30.0, 60.0, 75.0]) {
    test('a marked kick has the right swing or none, view $view', () {
      var observed = 0, total = 0;
      for (final run in ['none', 'walk']) {
        for (final backS in [0.25, 0.4]) {
          for (final knee in [70.0, 100.0, 135.0]) {
            for (final fps in [30, 60]) {
              final kick = Kick(run: run, backS: backS, knee: knee);
              final motion = _marked(kick, view: view, fps: fps);
              total++;
              if (motion.phases[2].startPtsMs != null) observed++;
              _expectSwing(kick, motion, '$run $backS $knee $fps');
            }
          }
        }
      }
      expect(observed, greaterThanOrEqualTo(total ~/ 3));
    });
  }

  const shapes = {
    'short': Kick(backS: 0.15, knee: 100),
    'pause': Kick(pauseS: 0.5),
    'step_after': Kick(stepAfter: true),
    'punt': Kick(backThigh: 60, knee: 45, frontThigh: 110, strikeS: 0.3),
    'pass': Kick(backThigh: 10, frontThigh: 30),
    'running': Kick(run: 'run', stepKnee: 90),
  };
  for (final MapEntry(key: name, value: kick) in shapes.entries) {
    for (final foot in Side.values) {
      test('$name kick, ${foot.name} foot', () {
        for (final view in [0.0, 45.0]) {
          for (final fps in [24, 30, 120]) {
            final motion = _marked(kick, view: view, fps: fps, foot: foot);
            _expectSwing(kick, motion, '$view $fps');
          }
        }
      });
    }
  }

  for (final hidden in [(-50, 50), (-100, 100), (-200, 100), (0, 200)]) {
    test('ankle hidden $hidden ms around the contact', () {
      for (final view in [0.0, 60.0, 90.0]) {
        for (final backS in [0.25, 0.4]) {
          for (final knee in [70.0, 100.0]) {
            for (final fps in [30, 60]) {
              final kick = Kick(run: 'walk', backS: backS, knee: knee);
              final motion = _marked(
                kick,
                view: view,
                fps: fps,
                hiddenMs: hidden,
              );
              _expectSwing(kick, motion, '$view $backS $knee $fps');
            }
          }
        }
      }
    });
  }

  final noKick = <String, Motion>{
    'standing': _standing,
    'walking': _walk,
    'squat': _squat(0.8),
    'fast squat': _squat(0.35),
    'jump': _jump,
    'turning round': _turnRound,
  };
  for (final MapEntry(key: name, value: motion) in noKick.entries) {
    test('$name has no kick phases', () {
      for (final view in [0.0, 45.0, 90.0]) {
        for (final fps in [15, 30, 60]) {
          final pose = _clip(_turned(motion, view), seconds: 2.4, fps: fps);
          for (final foot in [null, Side.right]) {
            for (final mark in [null, 0, 600, 900, 1200, 1800]) {
              final result = analyzeClip(
                pose,
                dominantFoot: foot,
                contactPtsMs: mark,
              );
              expect(
                _observed(result),
                isEmpty,
                reason: '$view $fps $foot $mark',
              );
            }
          }
        }
      }
    });
  }

  for (final view in [0.0, 45.0, 90.0]) {
    test('place, size and side do not change the phases, view $view', () {
      for (final run in ['walk', 'run']) {
        for (final backS in [0.25, 0.4]) {
          for (final fps in [30, 120]) {
            final kick = Kick(run: run, backS: backS);
            final motion = _turned(kick.body, view);
            List<Object> answer(Motion body, Side foot) => _phases(
              analyzeClip(
                _clip(body, seconds: kick.seconds, fps: fps),
                dominantFoot: foot,
                contactPtsMs: kick.contactMs,
              ),
            );
            final base = answer(motion, Side.right);
            final at = '$run $backS $fps';
            expect(
              answer(_moved(motion, 1, 113, -57), Side.right),
              base,
              reason: at,
            );
            expect(
              answer(_moved(motion, 0.37, 0, 0), Side.right),
              base,
              reason: at,
            );
            expect(answer(_mirrored(motion), Side.left), base, reason: at);
          }
        }
      }
    });
  }

  // QA-1: a running step is taken for the kick.
  const afterRunning = {
    'pass after a run': Kick(
      run: 'run',
      runS: 0.6,
      backS: 0.25,
      strikeS: 0.3,
      backThigh: 10,
      frontThigh: 20,
    ),
    'pass after a run of 1 s': Kick(
      run: 'run',
      backS: 0.25,
      knee: 100,
      frontThigh: 20,
    ),
    'straight knee after a run': Kick(
      run: 'run',
      runS: 0.6,
      backS: 0.25,
      strikeS: 0.3,
      knee: 155,
      frontThigh: 60,
    ),
  };
  for (final MapEntry(key: name, value: kick) in afterRunning.entries) {
    knownDefect(
      'QA-1 $name: the swing does not start at a running step',
      () => _expectSwing(kick, _marked(kick)),
    );
  }

  knownDefect('QA-2 a strike hidden at 15 fps', () {
    const kick = Kick(
      run: 'walk',
      runS: 0.6,
      backS: 0.15,
      strikeS: 0.3,
      backThigh: 60,
      knee: 155,
      frontThigh: 60,
    );
    final motion = _marked(
      kick,
      view: 30,
      fps: 15,
      hiddenMs: (-50, 50),
      foot: Side.left,
    );
    _expectSwing(kick, motion);
  });

  knownDefect('QA-3 a short backswing seen from the front', () {
    const kick = Kick(backS: 0.15, knee: 40, backThigh: 60);
    _expectSwing(kick, _marked(kick, view: 90));
  });

  knownDefect('QA-4 jitter on a standing player gives no kick phases', () {
    // 120 frames a second, normal noise of 3 px (2% of the trunk), no mark.
    for (var seed = 0; seed < 20; seed++) {
      final random = math.Random(seed);
      double noise() =>
          3 *
          math.sqrt(-2 * math.log(1 - random.nextDouble())) *
          math.cos(2 * math.pi * random.nextDouble());
      final pose = _clip(_standing, seconds: 2, fps: 120, noise: noise);
      expect(
        _observed(analyzeClip(pose, dominantFoot: Side.right)),
        isEmpty,
        reason: 'seed $seed',
      );
    }
  });

  knownDefect('QA-5 a jump with the heels up is not a kick', () {
    final pose = _clip(_heelsToSeat, seconds: 2.4, fps: 120);
    expect(_observed(analyzeClip(pose, dominantFoot: Side.right)), isEmpty);
  });

  knownDefect('QA-6 a marked kick is not called "no kick motion"', () {
    const kick = Kick(run: 'run', knee: 135);
    final motion = _marked(kick, fps: 15);
    expect(motion.phases[2].reason, isNot('no_kick_motion'));
  });
}
