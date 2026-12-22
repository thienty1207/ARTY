import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

enum DominantFoot { left, right }

/// The only skill in the PoC.
const String kSkillShootingBasic = 'shooting_basic';

/// Why the session cannot be `ready` yet. Each one maps to one thing the user can do.
enum ReadinessIssue {
  clipMissing,
  clipRejected,
  rightsMissing,
  processingConsentMissing,
  dominantFootMissing,
  qualityAnswersMissing,
  singlePersonNotConfirmed,
  fullBodyNotConfirmed,
  angleAnswerMissing,
  checksRunning,

  /// A new video was asked for and could not be used; the previous one is still in place and
  /// the user has not yet chosen between trying again and keeping it.
  replacementUnresolved,

  /// A recovered pick: the user has not yet said which video it is.
  roleUnconfirmed,
}

class ReadinessBlocker {
  const ReadinessBlocker(this.issue, [this.role]);

  final ReadinessIssue issue;

  /// The clip it is about, or `null` when it concerns the whole session.
  final VideoRole? role;

  @override
  bool operator ==(Object other) =>
      other is ReadinessBlocker && other.issue == issue && other.role == role;

  @override
  int get hashCode => Object.hash(issue, role);
}

/// Everything the user decided and ARTY found out about the two clips, for one session.
/// Immutable: every change makes a new value, so a stale async result can never edit it.
class VideoInputSession {
  const VideoInputSession({
    required this.sessionId,
    this.skill = kSkillShootingBasic,
    this.dominantFoot,
    this.personal,
    this.reference,
    this.processingConsentAt,
    this.angleSimilar,
  });

  final String sessionId;
  final String skill;
  final DominantFoot? dominantFoot;
  final VideoClip? personal;
  final VideoClip? reference;

  /// When the user allowed ARTY to analyse the clips on this device (UTC). `null` = not allowed.
  final DateTime? processingConsentAt;

  /// Do the two clips share a similar camera angle? User statement.
  final Answer? angleSimilar;

  VideoClip? clipFor(VideoRole role) =>
      role == VideoRole.personal ? personal : reference;

  VideoInputSession copyWith({
    DominantFoot? dominantFoot,
    VideoClip? personal,
    VideoClip? reference,
    DateTime? processingConsentAt,
    Answer? angleSimilar,
    bool clearPersonal = false,
    bool clearReference = false,
    bool clearProcessingConsent = false,
    bool clearAngle = false,
  }) => VideoInputSession(
    sessionId: sessionId,
    skill: skill,
    dominantFoot: dominantFoot ?? this.dominantFoot,
    personal: clearPersonal ? null : (personal ?? this.personal),
    reference: clearReference ? null : (reference ?? this.reference),
    processingConsentAt: clearProcessingConsent
        ? null
        : (processingConsentAt ?? this.processingConsentAt),
    angleSimilar: clearAngle ? null : (angleSimilar ?? this.angleSimilar),
  );

  VideoInputSession withClip(VideoRole role, VideoClip? clip) =>
      role == VideoRole.personal
      ? copyWith(personal: clip, clearPersonal: clip == null)
      : copyWith(reference: clip, clearReference: clip == null);

  /// All conditions that still prevent `ready`. Empty means ready.
  List<ReadinessBlocker> readiness(
    VideoInputLimits limits, {
    bool checksRunning = false,
    Set<VideoRole> unresolvedReplacements = const {},
  }) {
    final blockers = <ReadinessBlocker>[];
    for (final role in VideoRole.values) {
      final clip = clipFor(role);
      if (clip == null) {
        blockers.add(ReadinessBlocker(ReadinessIssue.clipMissing, role));
        continue;
      }
      // First, also for a refused clip: what the user decides about the new attempt changes
      // which videos these are.
      if (unresolvedReplacements.contains(role)) {
        blockers.add(
          ReadinessBlocker(ReadinessIssue.replacementUnresolved, role),
        );
      }
      if (!clip.validationUnder(limits).accepted) {
        blockers.add(ReadinessBlocker(ReadinessIssue.clipRejected, role));
        continue;
      }
      if (clip.roleUnconfirmed) {
        // Confirming the role goes through the rights sheet, so one action settles both.
        blockers.add(ReadinessBlocker(ReadinessIssue.roleUnconfirmed, role));
      } else if (clip.rightsAcknowledgedAt == null) {
        blockers.add(ReadinessBlocker(ReadinessIssue.rightsMissing, role));
      }
      if (!clip.answers.complete) {
        blockers.add(
          ReadinessBlocker(ReadinessIssue.qualityAnswersMissing, role),
        );
      }
      if (clip.answers.singlePerson != null &&
          clip.answers.singlePerson != Answer.yes) {
        blockers.add(
          ReadinessBlocker(ReadinessIssue.singlePersonNotConfirmed, role),
        );
      }
      if (clip.answers.fullBody != null &&
          clip.answers.fullBody != Answer.yes) {
        blockers.add(
          ReadinessBlocker(ReadinessIssue.fullBodyNotConfirmed, role),
        );
      }
    }
    if (processingConsentAt == null) {
      blockers.add(
        const ReadinessBlocker(ReadinessIssue.processingConsentMissing),
      );
    }
    if (dominantFoot == null) {
      blockers.add(const ReadinessBlocker(ReadinessIssue.dominantFootMissing));
    }
    if (angleSimilar == null) {
      blockers.add(const ReadinessBlocker(ReadinessIssue.angleAnswerMissing));
    }
    if (checksRunning) {
      blockers.add(const ReadinessBlocker(ReadinessIssue.checksRunning));
    }
    return blockers;
  }

  bool isReady(VideoInputLimits limits, {bool checksRunning = false}) =>
      readiness(limits, checksRunning: checksRunning).isEmpty;

  /// Flags that concern both clips together (not one clip).
  List<QualityFlag> sessionFlags() => [
    if (angleSimilar == Answer.no)
      const QualityFlag(
        QualityFlagCode.angleMismatchReported,
        FlagSeverity.warning,
        FlagSource.userReported,
      ),
    if (angleSimilar == Answer.unsure)
      const QualityFlag(
        QualityFlagCode.angleUnsureReported,
        FlagSeverity.warning,
        FlagSource.userReported,
      ),
  ];
}
