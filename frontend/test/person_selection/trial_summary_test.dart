// What the result screen is told of a measured clip: whole degrees, or why a value is not there.
// The results are made by hand; a missing value never turns into 0.
import 'dart:convert';
import 'dart:io';

import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_test/flutter_test.dart';

import '../motion/motion_cases.dart';

final _template =
    casesOf(
          jsonDecode(
            File('../tests/contract/motion_median_cases.v1.json')
                .readAsStringSync(),
          ) as Map<String, Object?>,
          'clips',
        ).first['pose']!
        as Map<String, Object?>;

/// A clip with one frame a second; he is in the frames marked true.
PoseSequence _sequence(List<bool> seen) {
  final frame = casesOf(_template, 'frames').first;
  final start = _template['start_source_pts_ms'] as int? ?? 0;
  final withHim = seen.where((s) => s).length;
  return PoseSequence.fromJson({
    ..._template,
    'start_source_pts_ms': seen.isEmpty ? null : start,
    'duration_ms': seen.isEmpty ? 0 : (seen.length - 1) * 1000,
    'coverage': {
      ..._template['coverage']! as Map<String, Object?>,
      'frames_decoded': seen.length,
      'frames_analyzed': seen.length,
      'frames_with_one_pose': withHim,
      'frames_no_pose': seen.length - withHim,
      'pose_ratio': seen.isEmpty
          ? null
          : double.parse((withHim / seen.length).toStringAsFixed(4)),
    },
    'frames': [
      for (final (i, him) in seen.indexed)
        {
          ...frame,
          'index': i,
          'source_pts_ms': start + i * 1000,
          'pts_ms': i * 1000,
          if (!him) ...{
            'status': 'no_pose',
            'poses_detected': 0,
            'landmarks': null,
            'unusable': null,
          },
        },
    ],
  });
}

const _knee = 'left_knee_angle';
const _hip = 'left_hip_angle';
const _lean = 'trunk_lean_image_plane';

MetricObservation _atMark(String metric, double? value, [String? reason]) =>
    MetricObservation(
      metricId: metric,
      clipId: 'a',
      phaseId: null,
      statistic: 'at_mark',
      value: value,
      method: metric == _lean ? _lean : 'angle_2d_display_pixels',
      methodVersion: metric == _lean ? 2 : 1,
      startPtsMs: 2000,
      endPtsMs: 2000,
      coverage: Coverage(value == null ? 0 : 1, 1, value == null ? 0 : 1),
      minVisibility: null,
      validity: value == null ? unknown : measured,
      uncertaintyReason: reason,
    );

PhaseInterval _phase(PhaseId id, int? start, int? end, [String? reason]) =>
    PhaseInterval(
      phaseId: id,
      clipId: 'a',
      status: start == null ? unknown : 'observed',
      startPtsMs: start,
      endPtsMs: end,
      startEvent: null,
      endEvent: null,
      method: 'kick_leg_speed',
      methodVersion: 3,
      validity: unknown,
      coverage: null,
      reason: reason,
    );

List<PhaseInterval> _noPhases(String reason) => [
  for (final id in PhaseId.values) _phase(id, null, null, reason),
];

ClipMeasurement _clip({
  List<bool> seen = const [true, true, true, false],
  Side? side = Side.left,
  String? sideReason,
  int? contact = 2000,
  List<MetricObservation>? observations,
  List<PhaseInterval>? phases,
  bool isPartial = false,
  List<String> states = const [],
  String? unsupported,
  Side? named,
  VideoRole role = VideoRole.personal,
}) => ClipMeasurement(
  reliabilityRules: 'arty.reliability/0',
  role: role,
  sequence: _sequence(seen),
  motion: ClipMotion(
    clipId: 'a',
    kickingSide: KickingSide(
      dominantFoot: named,
      side: side,
      source: null,
      imageSide: null,
      reason: sideReason,
    ),
    contact: ContactMark(
      contact,
      motionCheck: contact == null
          ? null
          : unsupported == null
          ? markSupported
          : markNotSupported,
      motionReason: contact == null ? null : unsupported,
    ),
    series: const [],
    observations:
        observations ??
        [
          if (contact != null) ...[
            _atMark(_knee, 151.5),
            _atMark(_hip, 120.4),
            _atMark('right_knee_angle', 90),
            _atMark('right_hip_angle', 90),
            _atMark(_lean, -12.4),
          ],
        ],
    phases:
        phases ??
        [
          _phase(PhaseId.approach, null, null, 'no_approach_motion_observed'),
          _phase(PhaseId.preparation, 400, 1100),
          _phase(PhaseId.swing, 1100, 2000),
          _phase(PhaseId.followThrough, 2000, 2600),
        ],
  ),
  selection: {
    'method': 'subject_select',
    'method_version': 3,
    'frames': [
      for (final (i, state) in states.indexed)
        {'index': i, 'pts_ms': i * 1000, 'state': state},
    ],
  },
  contactPtsMs: contact,
  dominantFoot: named,
  isPartial: isPartial,
);

Duration _ms(int ms) => Duration(milliseconds: ms);

/// The value and the reason of each angle, knee, hip and trunk.
List<(int?, MissingReason?)> _angles(ClipSummary s) => [
  for (final a in [s.knee, s.hip, s.trunk]) (a.degrees, a.missing),
];

void main() {
  test('a measured clip is told in whole degrees, with its moment, leg, phases '
      'and versions', () {
    final s = summariseClip(_clip());

    expect((s.role, s.isPartial), (VideoRole.personal, false));
    expect((s.measured, s.total), (_ms(3000), _ms(3000)));
    expect((s.framesWithPerson, s.frames), (3, 4));
    expect(s.markedAt, _ms(2000));
    expect((s.kickingLeg, s.legMissing), (BodySide.left, null));
    expect(s.otherFootThanNamed, isFalse);
    // Those of the kicking leg, the left one; the lean is positive to the right of the picture.
    expect(_angles(s), [(152, null), (120, null), (-12, null)]);
    expect(
      [for (final p in s.phases) (p.phase, p.start, p.end, p.missing)],
      [
        (TrialPhaseName.approach, null, null, MissingReason.movementNotSeen),
        (TrialPhaseName.preparation, _ms(400), _ms(1100), null),
        (TrialPhaseName.swing, _ms(1100), _ms(2000), null),
        (TrialPhaseName.followThrough, _ms(2000), _ms(2600), null),
      ],
    );
    expect(s.markMayBeWrong, isFalse);
    expect(s.methods, [
      (name: 'angle_2d_display_pixels', version: 1),
      (name: _lean, version: 2),
      (name: 'kick_leg_speed', version: 3),
      (name: 'subject_select', version: 3),
      (name: 'arty.reliability', version: 0),
    ]);
    final model = _template['model']! as Map<String, Object?>;
    expect(s.model!.id, model['model_id']);
    expect(s.model!.variant, model['variant']);
    expect(s.model!.version, model['version']);
    expect(s.model!.runtimeVersion, model['runtime_version']);
  });

  test('a refused angle gives its reason, never a 0', () {
    final s = summariseClip(
      _clip(
        observations: [
          _atMark(_knee, null, 'landmarks_unusable'),
          _atMark(_hip, null, 'unstable_value'),
          _atMark(_lean, null, 'no_frame_near_mark'),
        ],
      ),
    );
    expect(_angles(s), [
      (null, MissingReason.bodyNotSeen),
      (null, MissingReason.notSteady),
      (null, MissingReason.noFrameAtMoment),
    ]);
  });

  test('no mark: no leg is named and nothing is read at the mark', () {
    final s = summariseClip(
      _clip(
        contact: null,
        side: null,
        sideReason: 'contact_not_marked',
        named: Side.left,
        phases: _noPhases('contact_not_marked'),
      ),
    );
    expect(s.markedAt, isNull);
    expect((s.kickingLeg, s.legMissing), (null, MissingReason.notMarked));
    expect(s.otherFootThanNamed, isFalse);
    expect(_angles(s), [
      (null, MissingReason.notMarked),
      (null, MissingReason.notMarked),
      (null, MissingReason.notMarked),
    ]);
    expect([
      for (final p in s.phases) p.missing,
    ], List.filled(4, MissingReason.notMarked));
    expect(s.markMayBeWrong, isFalse);
  });

  // The engine's reason for the mark, and what the screen is told. The observations of these clips
  // still carry values, so nothing of them may come through.
  for (final (name, code, reason) in [
    ('walking', 'no_kick_motion', MissingReason.noKickSeen),
    (
      'mark elsewhere',
      'contact_mark_conflicts_with_motion',
      MissingReason.markDoesNotFit,
    ),
    ('several movements', 'multiple_actions', MissingReason.severalKicks),
    ('both legs alike', 'kicking_side_ambiguous', MissingReason.legsAlike),
    ('leg not seen', 'leg_not_seen_near_mark', MissingReason.legsNotSeen),
  ]) {
    test('$name: no leg, no angle, and the reason of the mark', () {
      final s = summariseClip(
        _clip(
          side: null,
          sideReason: code,
          unsupported: code,
          named: Side.left,
          phases: _noPhases(code),
        ),
      );
      expect((s.kickingLeg, s.legMissing), (null, reason));
      expect(_angles(s), List.filled(3, (null, reason)));
      expect(s.otherFootThanNamed, isFalse);
      expect(s.markedAt, _ms(2000));
      expect(s.markMayBeWrong, reason != MissingReason.legsNotSeen);
    });
  }

  test('a leg of an unsupported mark is not named', () {
    final s = summariseClip(
      _clip(unsupported: 'no_motion_after_peak', named: Side.right),
    );
    expect((s.kickingLeg, s.legMissing), (null, MissingReason.movementNotSeen));
    expect(_angles(s), List.filled(3, (null, MissingReason.movementNotSeen)));
    expect(s.otherFootThanNamed, isFalse);
  });

  test('no phase of a kick is timed for a mark that the movement does not '
      'support', () {
    final s = summariseClip(
      _clip(
        unsupported: 'contact_mark_conflicts_with_motion',
        phases: [
          _phase(PhaseId.approach, 0, 1000),
          _phase(PhaseId.preparation, 1000, 1500),
          _phase(
            PhaseId.swing,
            null,
            null,
            'contact_mark_conflicts_with_motion',
          ),
          _phase(PhaseId.followThrough, null, null, 'no_motion_after_peak'),
        ],
      ),
    );
    expect([
      for (final p in s.phases) (p.start, p.end, p.missing),
    ], List.filled(4, (null, null, MissingReason.markDoesNotFit)));
  });

  test('a clip that could not be read as one person keeps that reason', () {
    final s = summariseClip(
      _clip(
        side: null,
        sideReason: 'multiple_people',
        unsupported: 'multiple_people',
        phases: _noPhases('multiple_people'),
      ),
    );
    expect(s.legMissing, MissingReason.severalPeople);
    expect(_angles(s), List.filled(3, (null, MissingReason.severalPeople)));

    final unmarked = summariseClip(
      _clip(
        contact: null,
        side: null,
        sideReason: 'multiple_people',
        phases: _noPhases('multiple_people'),
      ),
    );
    expect(unmarked.legMissing, MissingReason.severalPeople);
  });

  test('the other leg than the named foot kicked: both are told', () {
    final s = summariseClip(_clip(side: Side.right, named: Side.left));
    expect((s.kickingLeg, s.otherFootThanNamed), (BodySide.right, true));
    expect(s.knee.degrees, 90);
  });

  test('the named leg kicked: nothing more to tell', () {
    final s = summariseClip(_clip(named: Side.left));
    expect((s.kickingLeg, s.otherFootThanNamed), (BodySide.left, false));
  });

  test('the reference clip has no named foot', () {
    final s = summariseClip(_clip(role: VideoRole.reference, side: Side.right));
    expect((s.kickingLeg, s.otherFootThanNamed), (BodySide.right, false));
  });
  test('a partial clip says how far it was measured', () {
    final s = summariseClip(
      _clip(
        seen: const [true, true, false, false],
        states: const ['following', 'following', 'lost', 'lost'],
        isPartial: true,
      ),
    );
    expect(s.isPartial, isTrue);
    expect((s.measured, s.total), (_ms(2000), _ms(3000)));
  });

  test('what is not known stays missing', () {
    final s = summariseClip(
      _clip(seen: const [], isPartial: true, contact: null),
    );
    expect((s.measured, s.total), (null, null));
    expect((s.framesWithPerson, s.frames), (null, null));
  });

  test(
    'each clip of a result on its own; one may be there without the other',
    () {
      final s = summariseTrial(AnalysisTrialResult(personal: _clip()));
      expect(s.personal!.kickingLeg, BodySide.left);
      expect(s.reference, isNull);
    },
  );
}
