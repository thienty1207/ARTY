import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/video_input/domain/video_role.dart';

// Made-up results for the preview of the result screen; nothing here was measured.

const _methods = [
  (name: 'angle_2d_display_pixels', version: 1),
  (name: 'trunk_lean_image_plane', version: 2),
  (name: 'kick_leg_speed', version: 3),
  (name: 'subject_select', version: 3),
];

const _model = (
  id: 'pose_landmarker',
  variant: 'full',
  version: '1',
  runtime: 'mediapipe',
  runtimeVersion: '0.0 (preview)',
);

Duration _ms(int ms) => Duration(milliseconds: ms);

List<PhaseReading> _phases({bool runUp = true, required int from}) => [
  runUp
      ? PhaseReading(
          TrialPhaseName.approach,
          start: _ms(from - 900),
          end: _ms(from),
        )
      : const PhaseReading(
          TrialPhaseName.approach,
          missing: MissingReason.movementNotSeen,
        ),
  PhaseReading(
    TrialPhaseName.preparation,
    start: _ms(from),
    end: _ms(from + 470),
  ),
  PhaseReading(
    TrialPhaseName.swing,
    start: _ms(from + 470),
    end: _ms(from + 700),
  ),
  PhaseReading(
    TrialPhaseName.followThrough,
    start: _ms(from + 700),
    end: _ms(from + 1180),
  ),
];

final _own = ClipSummary(
  role: VideoRole.personal,
  isPartial: false,
  measured: _ms(8000),
  total: _ms(8000),
  framesWithPerson: 228,
  frames: 240,
  markedAt: _ms(3230),
  kickingLeg: BodySide.right,
  legMissing: null,
  phases: _phases(from: 2530),
  knee: const AngleReading.degrees(142),
  hip: const AngleReading.degrees(128),
  trunk: const AngleReading.degrees(-11),
  methods: _methods,
  model: _model,
);

final _reference = ClipSummary(
  role: VideoRole.reference,
  isPartial: false,
  measured: _ms(5000),
  total: _ms(5000),
  framesWithPerson: 150,
  frames: 150,
  markedAt: _ms(2100),
  kickingLeg: BodySide.left,
  legMissing: null,
  phases: _phases(from: 1400, runUp: false),
  knee: const AngleReading.degrees(133),
  hip: const AngleReading.degrees(119),
  trunk: const AngleReading.degrees(6),
  methods: _methods,
  model: _model,
);

/// Lost two thirds of the way, with what had been measured kept.
final _referencePartial = ClipSummary(
  role: VideoRole.reference,
  isPartial: true,
  measured: _ms(3100),
  total: _ms(5000),
  framesWithPerson: 88,
  frames: 150,
  markedAt: _ms(2100),
  kickingLeg: BodySide.left,
  legMissing: null,
  otherLegFaster: true,
  phases: _phases(from: 1400, runUp: false),
  knee: const AngleReading.degrees(133),
  hip: const AngleReading.missing(MissingReason.bodyNotSeen),
  trunk: const AngleReading.degrees(0),
  methods: _methods,
  model: _model,
);

ClipSummary _nothingAtTheMark(VideoRole role) => ClipSummary(
  role: role,
  isPartial: false,
  measured: _ms(6000),
  total: _ms(6000),
  framesWithPerson: role == VideoRole.personal ? 41 : null,
  frames: role == VideoRole.personal ? 180 : null,
  markedAt: role == VideoRole.personal ? _ms(1870) : null,
  kickingLeg: null,
  legMissing: MissingReason.noKickSeen,
  phases: [
    for (final phase in TrialPhaseName.values)
      PhaseReading(
        phase,
        missing: role == VideoRole.personal
            ? MissingReason.noKickSeen
            : MissingReason.notMarked,
      ),
  ],
  knee: AngleReading.missing(
    role == VideoRole.personal
        ? MissingReason.legUnknown
        : MissingReason.notMarked,
  ),
  hip: AngleReading.missing(
    role == VideoRole.personal
        ? MissingReason.legUnknown
        : MissingReason.notMarked,
  ),
  trunk: AngleReading.missing(
    role == VideoRole.personal
        ? MissingReason.noFrameAtMoment
        : MissingReason.notMarked,
  ),
  methods: _methods,
  model: _model,
);

/// What the result screen shows in [scenario].
TrialSummary previewTrialResult(PersonScenario scenario) => switch (scenario) {
  PersonScenario.resultPartial => TrialSummary(
    personal: _own,
    reference: _referencePartial,
  ),
  PersonScenario.resultOneMissing => TrialSummary(reference: _reference),
  PersonScenario.resultManyMissing => TrialSummary(
    personal: _nothingAtTheMark(VideoRole.personal),
    reference: _nothingAtTheMark(VideoRole.reference),
  ),
  _ => TrialSummary(personal: _own, reference: _reference),
};
