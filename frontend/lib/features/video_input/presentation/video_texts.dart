import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/presentation/quality_notices.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Turns domain values into the words the user reads. All copy lives in the ARB files; this file
/// only chooses which key goes with which value, so the rules stay out of the widgets.
class VideoTexts {
  const VideoTexts(this.l10n, this.limits);

  final AppLocalizations l10n;
  final VideoInputLimits limits;

  factory VideoTexts.of(AppLocalizations l10n, WidgetRef ref) =>
      VideoTexts(l10n, ref.watch(videoInputLimitsProvider));

  int get _limitSeconds => limits.maxDurationMs ~/ 1000;
  int get _minSeconds => limits.recommendedMinDurationMs ~/ 1000;
  int get _maxSeconds => limits.recommendedMaxDurationMs ~/ 1000;
  int get _limitMegabytes => limits.maxSizeBytes ~/ 1000000;

  String roleName(VideoRole role) =>
      role == VideoRole.personal ? l10n.viYourVideo : l10n.viReferenceVideo;

  /// The limits in one line: the hard ones first, the advice second.
  String limitsLine() => l10n.viLimitsLine(
    _limitSeconds,
    _limitMegabytes,
    _minSeconds,
    _maxSeconds,
  );

  /// Seconds with one decimal, rounded UP so a length over the limit never reads as the limit.
  String duration(int? ms) {
    if (ms == null) return '–';
    final tenths = (ms / 100).ceil();
    return l10n.viDurationSeconds((tenths / 10).toStringAsFixed(1));
  }

  /// Decimal megabytes with two decimals, rounded up for the same reason.
  String size(int bytes) {
    final hundredths = (bytes / 10000).ceil();
    return l10n.viSizeMegabytes((hundredths / 100).toStringAsFixed(2));
  }

  String rejection(RejectionReason reason) => switch (reason) {
    RejectionReason.emptyFile => l10n.viRejEmptyFile,
    RejectionReason.notAVideo => l10n.viRejNotAVideo,
    RejectionReason.unreadable => l10n.viRejUnreadable,
    RejectionReason.corruptFile => l10n.viRejCorruptFile,
    RejectionReason.accessDenied => l10n.viRejAccessDenied,
    RejectionReason.timedOut => l10n.viRejTimedOut,
    RejectionReason.noVideoTrack => l10n.viRejNoVideoTrack,
    RejectionReason.durationUnreadable => l10n.viRejDurationUnreadable,
    RejectionReason.durationInvalid => l10n.viRejDurationInvalid,
    RejectionReason.durationExceeded => l10n.viRejDurationExceeded(
      _limitSeconds,
      _minSeconds,
      _maxSeconds,
    ),
    RejectionReason.sizeExceeded => l10n.viRejSizeExceeded(_limitMegabytes),
    RejectionReason.dimensionsUnreadable => l10n.viRejDimensionsUnreadable,
    RejectionReason.containerUnsupported => l10n.viRejContainerUnsupported,
    RejectionReason.codecUnsupported => l10n.viRejCodecUnsupported,
    RejectionReason.metadataInvalid => l10n.viRejMetadataInvalid,
  };

  /// Text for a flag, or `null` for flags that are internal facts and not advice to the user.
  /// [clips] is 2 when the sentence speaks for both videos at once.
  String? flag(QualityFlagCode code, {int clips = 1}) => switch (code) {
    QualityFlagCode.shorterThanRecommended => l10n.viFlagShorter(_minSeconds),
    QualityFlagCode.longerThanRecommended => l10n.viFlagLonger(_maxSeconds),
    QualityFlagCode.decodeSupportUnknown => l10n.viFlagDecodeUnknown(clips),
    QualityFlagCode.frameRateUnknown => null,
    QualityFlagCode.lowLightMeasured => l10n.viFlagLowLightMeasured(clips),
    QualityFlagCode.lowLightReported => l10n.viFlagLowLightReported,
    QualityFlagCode.lowLightUnsureReported => l10n.viFlagLowLightUnsure,
    QualityFlagCode.notFullBodyReported => l10n.viFlagNotFullBody(clips),
    QualityFlagCode.fullBodyUnsureReported => l10n.viFlagFullBodyUnsure(clips),
    QualityFlagCode.notSinglePersonReported => l10n.viFlagNotSinglePerson(
      clips,
    ),
    QualityFlagCode.singlePersonUnsureReported => l10n.viFlagSinglePersonUnsure(
      clips,
    ),
    QualityFlagCode.angleMismatchReported => l10n.viFlagAngleMismatch,
    QualityFlagCode.angleUnsureReported => l10n.viFlagAngleUnsure,
  };

  /// Which video a grouped statement is about, so two clips are never mixed up.
  String scope(QualityScope scope) => switch (scope) {
    QualityScope.personal => roleName(VideoRole.personal),
    QualityScope.reference => roleName(VideoRole.reference),
    QualityScope.both => l10n.viScopeBoth,
    QualityScope.session => l10n.viScopeSession,
  };

  String source(FlagSource source) => switch (source) {
    FlagSource.measured => l10n.viSourceMeasured,
    FlagSource.userReported => l10n.viSourceReported,
    FlagSource.unknown => l10n.viSourceUnknown,
  };

  String blocker(ReadinessBlocker b) {
    final clip = b.role == null ? '' : roleName(b.role!);
    return switch (b.issue) {
      ReadinessIssue.clipMissing => l10n.viBlockerClipMissing(clip),
      ReadinessIssue.clipRejected => l10n.viBlockerClipRejected(clip),
      ReadinessIssue.rightsMissing => l10n.viBlockerRights(clip),
      ReadinessIssue.qualityAnswersMissing => l10n.viBlockerAnswers(clip),
      ReadinessIssue.singlePersonNotConfirmed => l10n.viBlockerSinglePerson(
        clip,
      ),
      ReadinessIssue.fullBodyNotConfirmed => l10n.viBlockerFullBody(clip),
      ReadinessIssue.processingConsentMissing => l10n.viBlockerConsent,
      ReadinessIssue.dominantFootMissing => l10n.viBlockerFoot,
      ReadinessIssue.angleAnswerMissing => l10n.viBlockerAngle,
      ReadinessIssue.checksRunning => l10n.viBlockerChecks,
      ReadinessIssue.replacementUnresolved => l10n.viBlockerReplacement(clip),
      ReadinessIssue.roleUnconfirmed => l10n.viBlockerRole(clip),
    };
  }
}
