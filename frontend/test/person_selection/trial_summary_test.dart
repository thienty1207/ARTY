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
}) => ClipMeasurement(
  reliabilityRules: 'arty.reliability/0',
  role: VideoRole.personal,
  sequence: _sequence(seen),
  motion: ClipMotion(
    clipId: 'a',
    kickingSide: KickingSide(
      dominantFoot: null,
      side: side,
      source: null,
      imageSide: null,
      reason: sideReason,
    ),
    contact: ContactMark(contact),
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
  dominantFoot: null,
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
    expect(s.otherLegFaster, isFalse);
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

  test('a clip without a marked moment has no value at the mark', () {
    final s = summariseClip(
      _clip(contact: null, phases: _noPhases('contact_not_marked')),
    );
    expect(s.markedAt, isNull);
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

  test(
    'without a kick to see, the leg is unknown and the mark may be wrong',
    () {
      final s = summariseClip(
        _clip(
          side: null,
          sideReason: 'no_kick_motion',
          phases: _noPhases('no_kick_motion'),
        ),
      );
      expect((s.kickingLeg, s.legMissing), (null, MissingReason.noKickSeen));
      expect(_angles(s), [
        (null, MissingReason.legUnknown),
        (null, MissingReason.legUnknown),
        (-12, null),
      ]);
      expect(s.markMayBeWrong, isTrue);
    },
  );

  test('a clip that could not be read as one person says so for the leg', () {
    final s = summariseClip(
      _clip(
        side: null,
        sideReason: 'multiple_people',
        observations: [
          _atMark(_knee, null, 'multiple_people'),
          _atMark(_lean, null, 'multiple_people'),
        ],
        phases: _noPhases('multiple_people'),
      ),
    );
    expect(_angles(s), List.filled(3, (null, MissingReason.severalPeople)));
  });

  test('a faster other leg is told along with the leg', () {
    final s = summariseClip(_clip(sideReason: 'other_leg_moves_faster'));
    expect((s.kickingLeg, s.otherLegFaster), (BodySide.left, true));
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
