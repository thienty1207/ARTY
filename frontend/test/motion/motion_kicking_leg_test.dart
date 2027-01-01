// ADR-034 (W36, W37): the movement around the mark says which leg kicked and whether the mark is on
// a kick; the dominant foot decides neither. backend/tests/unit/test_motion_kicking_leg.py and
// test_motion_rhythm.py ask the same of the Python engine. The answers here come from how the
// synthetic movements are built and from the limits of the rule, not from either engine.
import 'dart:convert';
import 'dart:io';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/geometry.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/numbers.dart';
import 'package:arty/features/motion/domain/phases.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/reliability.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

typedef _Cut = ({int lead, int tail, double ratio, Side? side, String? reason});

/// A right-footed kick, cut so many milliseconds before and after the strike, in which the other
/// leg takes a step of so much of its speed. At least 200 ms must be seen before the strike; within
/// 300 ms of the start or 150 ms of the end the leg must be 2 times as fast (the other one at most
/// 0.5), elsewhere 1.5 times (at most 0.67).
const _cuts = <String, _Cut>{
  'starts_150_ms_before_the_strike_other_leg_55': (
    lead: 150,
    tail: 600,
    ratio: 0.55,
    side: null,
    reason: 'leg_not_seen_near_mark',
  ),
  'starts_150_ms_before_the_strike_other_leg_40': (
    lead: 150,
    tail: 600,
    ratio: 0.4,
    side: null,
    reason: 'leg_not_seen_near_mark',
  ),
  'starts_250_ms_before_the_strike_other_leg_55': (
    lead: 250,
    tail: 600,
    ratio: 0.55,
    side: null,
    reason: 'kicking_side_ambiguous',
  ),
  'starts_250_ms_before_the_strike_other_leg_40': (
    lead: 250,
    tail: 600,
    ratio: 0.4,
    side: Side.right,
    reason: null,
  ),
  'ends_100_ms_after_the_strike_other_leg_55': (
    lead: 700,
    tail: 100,
    ratio: 0.55,
    side: null,
    reason: 'kicking_side_ambiguous',
  ),
  'ends_100_ms_after_the_strike_other_leg_40': (
    lead: 700,
    tail: 100,
    ratio: 0.4,
    side: Side.right,
    reason: null,
  ),
  'ends_170_ms_after_the_strike_other_leg_55': (
    lead: 700,
    tail: 170,
    ratio: 0.55,
    side: Side.right,
    reason: null,
  ),
  'ends_170_ms_after_the_strike_other_leg_40': (
    lead: 700,
    tail: 170,
    ratio: 0.4,
    side: Side.right,
    reason: null,
  ),
};

void main() {
  final cases = casesOf(loadMotionCases(), 'cases');
  PoseSequence poseOf(String name) => PoseSequence.fromJson(
    cases.singleWhere((c) => c['name'] == name)['pose'],
  );

  group('at the edge of a clip a step of the other leg may be cut off:', () {
    for (final MapEntry(key: name, value: cut) in _cuts.entries) {
      test(name, () {
        final pose = poseOf(name);
        final moves = kinematics(pose, pixelPoints(pose), const PhaseConfig());
        final right = moves.ankleSpeed[Side.right]!;
        final strikeMs = moves.times[right.indexOf(peakOf(right))]!;
        expect((strikeMs, pose.durationMs - strikeMs), (cut.lead, cut.tail));
        expect(
          peakOf(moves.ankleSpeed[Side.left]!) / peakOf(right),
          closeTo(cut.ratio, 0.01),
        );
        for (final foot in [null, ...Side.values]) {
          final side = analyzeClip(
            pose,
            dominantFoot: foot,
            contactPtsMs: strikeMs,
          ).kickingSide;
          expect((side.side, side.reason), (cut.side, cut.reason));
        }
      });
    }
  });

  test('the dominant foot changes nothing but itself, in any shared case', () {
    for (final shared in cases.where((c) => c['kind'] != 'geometry')) {
      final pose = PoseSequence.fromJson(shared['pose']);
      for (final config in const [
        PhaseConfig(),
        PhaseConfig(guessWithoutMark: true),
      ]) {
        Map<String, Object?> answer(Side? foot) {
          final motion = analyzeClip(
            pose,
            dominantFoot: foot,
            contactPtsMs: shared['contact_pts_ms'] as int?,
            config: config,
          ).toJson();
          final side = motion['kicking_side']! as Map<String, Object?>;
          expect(side.remove('dominant_foot'), foot?.name);
          return motion;
        }

        final unnamed = jsonEncode(answer(null));
        for (final foot in Side.values) {
          expect(
            jsonEncode(answer(foot)),
            unnamed,
            reason: '${shared['name']} ${foot.name}',
          );
        }
      }
    }
  });

  group('the values at a mark', () {
    Map<String, MetricObservation> atMark(ClipMotion motion) => {
      for (final o in motion.observations)
        if (o.statistic == 'at_mark') o.metricId: o,
    };

    test('on a kick are kept: 145 degrees, whatever foot was named', () {
      // synthetic.kick at 1600 ms: 175 - 105 + 100 * 0.75, and 176 for the standing leg.
      final pose = poseOf('foot_left_kick_right');
      final motion = analyzeClip(
        pose,
        dominantFoot: Side.left,
        contactPtsMs: 1600,
      );
      expect(motion.contact.motionCheck, markSupported);
      expect(motion.contact.motionReason, isNull);
      final kept = atMark(gate(motion, assess(pose, motion)));
      expect(kept['right_knee_angle']!.value, closeTo(145, 0.1));
      expect(kept['left_knee_angle']!.value, closeTo(176, 0.1));
    });

    for (final (name, mark) in [
      ('mark_off_the_kick', 0),
      ('mark_on_a_walk', 1600),
    ]) {
      test('are unknown with the reason of the mark: $name', () {
        final pose = poseOf(name);
        final motion = analyzeClip(pose, contactPtsMs: mark);
        expect(motion.contact.motionCheck, markNotSupported);
        final reason = motion.contact.motionReason;
        expect(reason, isNotEmpty);
        final before = atMark(motion);
        expect(before.values.any((o) => o.value != null), isTrue);
        final after = atMark(gate(motion, assess(pose, motion)));
        expect(after.keys, before.keys);
        for (final o in after.values) {
          expect((o.value, o.validity), (null, unknown));
          if (before[o.metricId]!.value != null) {
            expect(o.uncertaintyReason, reason);
          }
        }
      });
    }

    test('that nobody checked are refused too', () {
      final pose = poseOf('foot_left_kick_right');
      final motion = _with(
        analyzeClip(pose, contactPtsMs: 1600),
        contact: const ContactMark(1600),
      );
      final verdicts = assess(pose, motion);
      final marks = verdicts.where((v) => v.statistic == 'at_mark');
      expect(marks, isNotEmpty);
      expect({for (final v in marks) v.reasons.first}, {'contact_not_checked'});
      expect(
        verdicts
            .where((v) => v.statistic != 'at_mark')
            .expand((v) => v.reasons),
        isNot(contains('contact_not_checked')),
      );
    });
  });

  group('the document', () {
    final kick = poseOf('foot_left_kick_right');
    final walk = poseOf('mark_on_a_walk');
    final onKick = analyzeClip(kick, contactPtsMs: 1600);
    final onWalk = analyzeClip(walk, contactPtsMs: 1600);

    test('of the shared version 2 example is written the same', () {
      final example = jsonDecode(
        File('../tests/contract/pose_motion.v2.example.json')
            .readAsStringSync(),
      ) as Map<String, Object?>;
      final clips = [
        for (final clip in casesOf(example, 'clips'))
          (
            PoseSequence.fromJson(clip['pose']),
            clip['motion']! as Map<String, Object?>,
          ),
      ];
      Object? part(Map<String, Object?> motion, String of, String name) =>
          (motion[of]! as Map<String, Object?>)[name];
      final written = poseMotionDocument([
        for (final (pose, motion) in clips)
          (
            pose,
            analyzeClip(
              pose,
              dominantFoot: switch (part(
                motion,
                'kicking_side',
                'dominant_foot',
              )) {
                final String foot => Side.values.byName(foot),
                _ => null,
              },
              contactPtsMs: part(motion, 'contact', 'pts_ms') as int?,
            ),
          ),
      ], sessionId: example['session_id'] as String?);
      expect(
        differences(jsonDecode(jsonEncode(written)), example, 'example'),
        isEmpty,
      );
    });

    KickingSide side({Side? of, String? source, Side? image, String? reason}) =>
        KickingSide(
          dominantFoot: of,
          side: of,
          source: source,
          imageSide: image,
          reason: reason,
        );

    // The Python reader refuses each of these (test_motion_kicking_leg.py, CONTRADICTIONS).
    final contradictions = <String, (PoseSequence, ClipMotion, String)>{
      'the source of version 1': (
        kick,
        _with(
          onKick,
          side: side(of: Side.right, source: 'user_dominant_foot'),
        ),
        'side_inconsistent',
      ),
      'a leg and a reason': (
        kick,
        _with(
          onKick,
          side: side(of: Side.right, source: motionInference, reason: 'x'),
        ),
        'side_inconsistent',
      ),
      'no leg and no reason': (
        kick,
        _with(onKick, side: side()),
        'side_inconsistent',
      ),
      'no leg at a side of the picture': (
        walk,
        _with(
          onWalk,
          side: side(image: Side.left, reason: 'x'),
        ),
        'side_inconsistent',
      ),
      'a mark that nobody checked': (
        kick,
        _with(onKick, contact: const ContactMark(1600)),
        'contact_inconsistent',
      ),
      'supported with a reason': (
        kick,
        _with(
          onKick,
          contact: const ContactMark(
            1600,
            motionCheck: markSupported,
            motionReason: 'x',
          ),
        ),
        'contact_inconsistent',
      ),
      'refused without a reason': (
        walk,
        _with(
          onWalk,
          contact: const ContactMark(1600, motionCheck: markNotSupported),
        ),
        'contact_inconsistent',
      ),
      'supported without a swing': (
        walk,
        _with(
          onWalk,
          contact: const ContactMark(1600, motionCheck: markSupported),
        ),
        'contact_inconsistent',
      ),
      'refused with a swing': (
        kick,
        _with(
          onKick,
          contact: const ContactMark(
            1600,
            motionCheck: markNotSupported,
            motionReason: 'x',
          ),
        ),
        'contact_inconsistent',
      ),
      'checked without a mark': (
        kick,
        _with(
          analyzeClip(kick),
          contact: const ContactMark(null, motionCheck: markSupported),
        ),
        'contact_inconsistent',
      ),
    };
    for (final MapEntry(key: name, value: (pose, motion, code))
        in contradictions.entries) {
      test('that contradicts itself is not written: $name', () {
        expect(
          () => poseMotionDocument([(pose, motion)]),
          throwsA(
            isA<MotionInputException>().having((e) => e.code, 'code', code),
          ),
        );
      });
    }

    test('is version 2, with a mark on a kick, off it or none', () {
      for (final (pose, motion) in [
        (kick, onKick),
        (walk, onWalk),
        (kick, analyzeClip(kick)),
      ]) {
        expect(poseMotionDocument([(pose, motion)])['schema_version'], 2);
      }
    });
  });
}

ClipMotion _with(ClipMotion m, {KickingSide? side, ContactMark? contact}) =>
    ClipMotion(
      clipId: m.clipId,
      kickingSide: side ?? m.kickingSide,
      contact: contact ?? m.contact,
      series: m.series,
      observations: m.observations,
      phases: m.phases,
    );
