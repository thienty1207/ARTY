// S003-T01: the Dart engine must give the Python reference's answer on the shared cases: angles
// within 0.1 degrees, and everything else (measured or unknown, reasons, coverage, phase order and
// boundaries, field sets) identical.
import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/phases.dart'
    show PhaseConfig, phaseMethod, phaseMethodVersion;
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/reliability.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

Side? _side(Object? name) =>
    name == null ? null : Side.values.byName(name as String);

// P14-20: the file keeps its answers of version 1 of the trunk lean, whose summary was the ordinary
// median; this engine writes version 2, the median direction. Only the version on the trunk's rows
// and the one number below may differ from the file: how far this summary moves when the landmarks
// are nudged, where the nudged leans lie on both sides of straight down. The same exceptions are in
// backend/tests/unit/test_motion_cases.py.
const _trunk = 'trunk_lean_image_plane';
const _probeCase = 'upside_down_sway';
const _probeRecorded = 4.289;
const _probeNow = 1.14;

// P17-01: the file keeps its answers of version 0 of the phases as well. Version 1 may change the
// version on the phases, and the reason of these cases from "no kick motion" to "unclear". Later
// cases name the versions they were recorded with, which are the ones of this engine.
const _unclear = {
  'single_kick_lite_python',
  'one_or_two_frames_per_phase',
  'leg_hidden_in_swing',
};

// P17-12: the nudged copies of this case took the backswing for the strike, so its recorded probe
// shifts are of two different swings. "turned_70_with_a_mark" is the same clip and holds today's.
const _oldProbeShifts = 'front_kick_with_a_mark';

// P17-18: recorded in version 1 as "no kick motion" with ankles at 8 and 10 torso lengths a second,
// which was false. The reason is the only thing that changes.
const _nowUnclear = 'exactly_10_on_the_other_leg_with_a_mark';
// P17-AI-7: recorded before two rules changed. The phases are unknown now, with these reasons, and
// have no observations; the rest of the case still counts. _conflict: no strike is near the mark, so
// no phase is known. _topUnknown: the picture before or after the top of the backswing is more than
// 100 ms away.
const _conflict = {
  'approach': 'contact_mark_conflicts_with_motion',
  'preparation': 'contact_mark_conflicts_with_motion',
  'swing': 'contact_mark_conflicts_with_motion',
  'follow_through': 'contact_mark_conflicts_with_motion',
};
const _topUnknown = {
  'approach': 'no_approach_motion_observed',
  'preparation': 'no_knee_flexion_observed',
  'swing': 'no_backswing_observed',
};
const _andNoMark = {..._topUnknown, 'follow_through': 'no_backswing_observed'};
const _nowUnknown = {
  'contact_before_backswing': _conflict,
  'contact_after_settling': _conflict,
  'exactly_6_mark_500_ms_before': _conflict,
  'exactly_6_mark_500_ms_after': _conflict,
  'step_then_slow_kick': _conflict,
  'duplicate_timestamps': _andNoMark,
  'exactly_10_without_a_mark': _andNoMark,
  'exactly_6_with_a_mark': _topUnknown,
  'exactly_10_with_a_mark': _topUnknown,
  'exactly_a_quarter_while_bent': _topUnknown,
  'strike_then_deeper_bend': {
    'follow_through': 'unclear_kick_motion',
  }, // P17-QA-6
};

// Without a mark the engine gives no phases. The cases run with the guess, so that the rules behind
// it are still compared; a case with "guess_without_mark": false runs as the app does.
const _guess = PhaseConfig(guessWithoutMark: true);

const _versionsNow = {
  'angle_2d_display_pixels': 1,
  _trunk: 2,
  phaseMethod: phaseMethodVersion,
};

Map<String, Object?> _reasonNowUnclear(Map<String, Object?> row) {
  expect(row['reason'], 'no_kick_motion');
  return {...row, 'reason': 'unclear_kick_motion'};
}

/// A motion recorded with the versions of this engine, as it must give it.
Object? _recordedNow(Object? recorded, String name) {
  if (name != _nowUnclear) return recorded;
  final motion = recorded! as Map<String, Object?>;
  final side = motion['kicking_side']! as Map<String, Object?>;
  return {
    ...motion,
    if (side['side'] == null) 'kicking_side': _reasonNowUnclear(side),
    'phases': [
      for (final phase in casesOf(motion, 'phases')) _reasonNowUnclear(phase),
    ],
  };
}

/// The phases of [_nowUnknown] without their times and observations.
Object? _phasesNowUnknown(Object? recorded, String name) {
  final reasons = _nowUnknown[name];
  if (reasons == null) return recorded;
  final motion = recorded! as Map<String, Object?>;
  final phases = casesOf(motion, 'phases');
  expect(
    phases.any((p) => p['reason'] != (reasons[p['phase_id']] ?? p['reason'])),
    isTrue,
    reason: 'a named exception that changes nothing',
  );
  return {
    ...motion,
    'phases': [
      for (final phase in phases)
        if (reasons[phase['phase_id']] case final reason?)
          {
            ...phase,
            'status': 'unknown',
            'validity': 'unknown',
            'start_pts_ms': null,
            'end_pts_ms': null,
            'start_event': null,
            'end_event': null,
            'coverage': null,
            'reason': reason,
          }
        else
          phase,
    ],
    'observations': [
      for (final row in casesOf(motion, 'observations'))
        if (!reasons.containsKey(row['phase_id'])) row,
    ],
  };
}

/// A recorded motion as this engine must give it.
Map<String, Object?> _inVersion2(Object? recorded, String name) {
  final motion = recorded! as Map<String, Object?>;
  final side = motion['kicking_side']! as Map<String, Object?>;
  List<Object?> rows(String key) => [
    for (final row in casesOf(motion, key))
      if (row['metric_id'] == _trunk)
        () {
          expect(row['method_version'], 1);
          return {...row, 'method_version': 2};
        }()
      else
        row,
  ];
  return {
    ...motion,
    if (_unclear.contains(name) && side['side'] == null)
      'kicking_side': _reasonNowUnclear(side),
    'phases': [
      for (final phase in casesOf(motion, 'phases'))
        () {
          expect(phase['method_version'], 0);
          return {
            ...(_unclear.contains(name) ? _reasonNowUnclear(phase) : phase),
            'method_version': 1,
          };
        }(),
    ],
    'series': rows('series'),
    'observations': rows('observations'),
  };
}

List<Object?> _verdictsInVersion2(List<Object?> recorded, String name) {
  if (name != _probeCase) return recorded;
  final rows = recorded.cast<Map<String, Object?>>();
  final at = rows.indexWhere(
    (r) =>
        r['metric_id'] == _trunk &&
        r['phase_id'] == null &&
        r['statistic'] == 'median',
  );
  expect(rows[at]['probe_shift_degrees'], _probeRecorded);
  expect(rows[at]['reasons'], isEmpty);
  return [...rows]..[at] = {...rows[at], 'probe_shift_degrees': _probeNow};
}

void main() {
  final document = loadMotionCases();
  var widest = 0.0;
  var compared = 0;
  void largest(double difference) {
    compared++;
    if (difference > widest) widest = difference;
  }

  tearDownAll(() {
    // ignore: avoid_print
    print('motion parity: $compared angle numbers, widest difference $widest');
  });

  test('the shared file is the expected format', () {
    expect(document['schema'], 'arty.motion_cases/1');
    expect(casesOf(document, 'cases').length, greaterThanOrEqualTo(104));
  });

  for (final shared in casesOf(document, 'cases')) {
    final name = shared['name']! as String;
    test('case $name', () {
      final pose = PoseSequence.fromJson(shared['pose']);
      // The defaults themselves, so that a change of a default is seen here.
      final config = shared['guess_without_mark'] == false
          ? const PhaseConfig()
          : _guess;
      final motion = analyzeClip(
        pose,
        dominantFoot: _side(shared['dominant_foot']),
        contactPtsMs: shared['contact_pts_ms'] as int?,
        config: config,
      );
      if (shared['kind'] == 'geometry') {
        final knee = motion.series.firstWhere(
          (s) => s.metricId == 'right_knee_angle',
        );
        final truth = shared['right_knee_angle_degrees'] as num?;
        if (truth == null) {
          expect(knee.values, everyElement(isNull));
        } else {
          for (final value in knee.values) {
            expect(value, isNotNull);
            expect(value!, closeTo(truth.toDouble(), angleTolerance));
          }
        }
        return;
      }
      final versions = shared['recorded_with'];
      if (versions != null) expect(versions, _versionsNow);
      expect(
        differences(
          motion.toJson(),
          _phasesNowUnknown(
            versions != null
                ? _recordedNow(shared['expected'], name)
                : _inVersion2(shared['expected'], name),
            name,
          ),
          name,
          largest: largest,
        ),
        isEmpty,
      );
      final reliability = shared['expected_reliability'] as List<Object?>?;
      if (reliability != null) {
        final verdicts = [
          for (final v in assess(pose, motion, config: config)) v.toJson(),
        ];
        if (name == _probeCase) {
          final trunk = verdicts.singleWhere((v) => v['metric_id'] == _trunk);
          expect(trunk['probe_shift_degrees'], _probeNow);
          expect(trunk['reasons'], isEmpty);
        }
        final recorded = _verdictsInVersion2(reliability, name);
        if (name == _oldProbeShifts) {
          for (final row in [
            ...verdicts,
            ...casesOf({'rows': recorded}, 'rows'),
          ]) {
            expect(row.containsKey('probe_shift_degrees'), isTrue);
            row.remove('probe_shift_degrees');
          }
        }
        expect(
          differences(
            verdicts,
            recorded,
            '$name.reliability',
            largest: largest,
          ),
          isEmpty,
        );
      }
    });
  }

  for (final shared in casesOf(document, 'sessions')) {
    final name = shared['name']! as String;
    test('session $name: two clips, one after the other', () {
      final results = analyzeSession(
        personal: PoseSequence.fromJson(shared['personal']),
        reference: PoseSequence.fromJson(shared['reference']),
        dominantFoot: _side(shared['dominant_foot']),
        contacts: (shared['contacts']! as Map<String, Object?>).map(
          (id, ms) => MapEntry(id, ms! as int),
        ),
        config: _guess,
      );
      expect(
        differences(
          [for (final r in results) r.toJson()],
          [
            for (final motion in shared['expected']! as List<Object?>)
              _inVersion2(motion, name),
          ],
          name,
          largest: largest,
        ),
        isEmpty,
      );
    });
  }

  for (final shared in casesOf(document, 'refusals')) {
    test('refused like the reference: ${shared['name']}', () {
      expect(
        () => analyzeClip(
          PoseSequence.fromJson(shared['pose']),
          dominantFoot: Side.right,
          contactPtsMs: shared['contact_pts_ms']! as int,
        ),
        throwsA(
          isA<MotionInputException>().having(
            (e) => e.code,
            'code',
            shared['code'],
          ),
        ),
      );
    });
  }
}
