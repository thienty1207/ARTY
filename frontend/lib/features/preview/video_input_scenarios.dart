import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

/// Synthetic Video Input states for the debug gallery and for widget tests. They are built
/// straight from the domain (same validation, same readiness rules as production) with fake
/// metadata: no file, no picker, no network. Not reachable in release builds.
enum VideoInputScenario {
  empty,
  picking,
  validating,
  oneClipNeedsAnswers,
  invalidFile,
  unsupportedCodec,
  durationExceeded,
  sizeExceeded,
  permissionDenied,
  fullBodyWarning,
  lowLightWarning,
  missingConsent,
  ready,
}

const VideoInputLimits _limits = VideoInputLimits();
final DateTime _at = DateTime.utc(2026, 12, 18, 9);

const QualityAnswers _allYes = QualityAnswers(
  singlePerson: Answer.yes,
  fullBody: Answer.yes,
  lighting: Answer.yes,
);

VideoClip _clip(
  VideoRole role, {
  required String id,
  QualityAnswers answers = const QualityAnswers(),
  bool rights = true,
  double? luma,
  int? durationMs,
  int? sizeBytes,
  String? codec,
  DecodeSupport? decode,
  bool portrait = true,
}) {
  final metadata = syntheticMetadata(
    durationMs: durationMs ?? (role == VideoRole.personal ? 12000 : 15000),
    sizeBytes: sizeBytes ?? 4200000,
    codec: codec ?? 'h264',
    decode: decode ?? DecodeSupport.supported,
    width: portrait ? 360 : 640,
    height: portrait ? 640 : 360,
  );
  return VideoClip(
    id: id,
    role: role,
    metadata: metadata,
    validation: validateVideo(metadata, _limits),
    thumbnail: ThumbnailRef(
      width: portrait ? 90 : 160,
      height: portrait ? 160 : 90,
      synthetic: true,
    ),
    answers: answers,
    rightsAcknowledgedAt: rights ? _at : null,
    measuredMeanLuma: luma,
  );
}

VideoInputState _state({
  VideoClip? personal,
  VideoClip? reference,
  SlotState? personalSlot,
  SlotState? referenceSlot,
  DominantFoot? foot,
  Answer? angle,
  bool consent = false,
  bool showBlockers = false,
  bool withManifest = false,
}) {
  final session = VideoInputSession(
    sessionId: 'preview-session',
    dominantFoot: foot,
    personal: personal,
    reference: reference,
    processingConsentAt: consent ? _at : null,
    angleSimilar: angle,
  );
  final p = personalSlot ?? SlotState(clip: personal);
  final r = referenceSlot ?? SlotState(clip: reference);
  final checks = p.busy || r.busy;
  return VideoInputState(
    session: session,
    personal: p,
    reference: r,
    blockers: session.readiness(_limits, checksRunning: checks),
    showBlockers: showBlockers,
    manifest: withManifest
        ? VideoManifest.build(session, _limits, now: _at)
        : null,
  );
}

VideoClip _good(VideoRole role, {double? luma, QualityAnswers? answers}) =>
    _clip(
      role,
      id: '${role.name}-clip',
      answers: answers ?? _allYes,
      luma: luma,
      portrait: role == VideoRole.personal,
    );

VideoInputState videoInputScenarioState(VideoInputScenario scenario) {
  switch (scenario) {
    case VideoInputScenario.empty:
      return _state(showBlockers: false);
    case VideoInputScenario.picking:
      return _state(
        personalSlot: const SlotState(activity: SlotActivity.picking),
      );
    case VideoInputScenario.validating:
      return _state(
        personalSlot: const SlotState(activity: SlotActivity.probing),
        reference: _good(VideoRole.reference),
      );
    case VideoInputScenario.oneClipNeedsAnswers:
      return _state(
        personal: _good(VideoRole.personal, answers: const QualityAnswers()),
      );
    case VideoInputScenario.invalidFile:
      return _state(
        personalSlot: const SlotState(failure: RejectionReason.notAVideo),
        reference: _good(VideoRole.reference),
      );
    case VideoInputScenario.unsupportedCodec:
      return _state(
        personal: _clip(
          VideoRole.personal,
          id: 'p',
          codec: 'hevc',
          decode: DecodeSupport.unsupported,
        ),
        reference: _good(VideoRole.reference),
      );
    case VideoInputScenario.durationExceeded:
      return _state(
        personal: _clip(VideoRole.personal, id: 'p', durationMs: 60001),
        reference: _good(VideoRole.reference),
        showBlockers: true,
      );
    case VideoInputScenario.sizeExceeded:
      return _state(
        personal: _good(VideoRole.personal),
        reference: _clip(
          VideoRole.reference,
          id: 'r',
          sizeBytes: 100000001,
          portrait: false,
        ),
        showBlockers: true,
      );
    case VideoInputScenario.permissionDenied:
      return _state(
        personalSlot: const SlotState(failure: RejectionReason.accessDenied),
      );
    case VideoInputScenario.fullBodyWarning:
      return _state(
        personal: _good(
          VideoRole.personal,
          answers: const QualityAnswers(
            singlePerson: Answer.yes,
            fullBody: Answer.no,
            lighting: Answer.yes,
          ),
        ),
        reference: _good(VideoRole.reference),
        foot: DominantFoot.right,
        angle: Answer.yes,
        consent: true,
        showBlockers: true,
      );
    case VideoInputScenario.lowLightWarning:
      return _state(
        personal: _good(VideoRole.personal, luma: 0.05),
        reference: _good(VideoRole.reference, luma: 0.5),
        foot: DominantFoot.left,
        angle: Answer.unsure,
        consent: true,
      );
    case VideoInputScenario.missingConsent:
      return _state(
        personal: _good(VideoRole.personal),
        reference: _good(VideoRole.reference),
        foot: DominantFoot.right,
        angle: Answer.yes,
        showBlockers: true,
      );
    case VideoInputScenario.ready:
      return _state(
        personal: _good(VideoRole.personal, luma: 0.4),
        reference: _good(VideoRole.reference, luma: 0.5),
        foot: DominantFoot.right,
        angle: Answer.yes,
        consent: true,
        withManifest: true,
      );
  }
}
