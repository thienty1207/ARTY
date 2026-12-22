import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';

/// Why a clip cannot be used. Each value is a different thing for the user to fix, so the UI can
/// say it plainly. [cancelled] is not here on purpose: choosing nothing is not an error.
enum RejectionReason {
  emptyFile,
  notAVideo,

  /// Could not be opened as a video and the platform cannot say why (not a video, damaged or
  /// an unsupported codec). Only the cross-platform fallback probe reports this.
  unreadable,
  corruptFile,
  accessDenied,
  timedOut,
  noVideoTrack,
  durationUnreadable,
  durationInvalid,
  durationExceeded,
  sizeExceeded,
  dimensionsUnreadable,
  containerUnsupported,
  codecUnsupported,

  /// The platform reported a value that cannot exist (see [VideoMetadata.hasImpossibleValues]).
  /// The adapters drop such values to "unknown", so this is the last line of defence. A manifest
  /// is never written for such a clip.
  metadataInvalid,
}

enum FlagSeverity { info, warning }

/// Where a quality statement comes from. A user answer is never shown as a detection.
enum FlagSource { measured, userReported, unknown }

enum QualityFlagCode {
  shorterThanRecommended,
  longerThanRecommended,
  decodeSupportUnknown,
  frameRateUnknown,
  lowLightMeasured,
  lowLightReported,
  lowLightUnsureReported,
  notFullBodyReported,
  fullBodyUnsureReported,
  notSinglePersonReported,
  singlePersonUnsureReported,
  angleMismatchReported,
  angleUnsureReported,
}

class QualityFlag {
  const QualityFlag(this.code, this.severity, this.source);

  final QualityFlagCode code;
  final FlagSeverity severity;
  final FlagSource source;

  @override
  bool operator ==(Object other) =>
      other is QualityFlag &&
      other.code == code &&
      other.severity == severity &&
      other.source == source;

  @override
  int get hashCode => Object.hash(code, severity, source);
}

class ValidationResult {
  const ValidationResult({this.rejections = const [], this.flags = const []});

  final List<RejectionReason> rejections;
  final List<QualityFlag> flags;

  bool get accepted => rejections.isEmpty;
}

/// Containers SPEC-002 accepts (section 3: MP4/MOV, as far as the device can decode them).
const supportedContainers = {'mp4', 'mov'};

/// Decides whether one clip is usable. Pure: the same metadata and limits always give the same
/// answer, with no I/O and no rounding before the comparison.
ValidationResult validateVideo(VideoMetadata m, VideoInputLimits limits) {
  final rejections = <RejectionReason>[];
  final flags = <QualityFlag>[];

  if (m.sizeBytes <= 0) {
    rejections.add(RejectionReason.emptyFile);
  } else if (m.sizeBytes > limits.maxSizeBytes) {
    rejections.add(RejectionReason.sizeExceeded);
  }

  if (!m.hasVideoTrack) {
    rejections.add(RejectionReason.noVideoTrack);
  }

  final duration = m.durationMs;
  if (duration == null) {
    if (m.hasVideoTrack) rejections.add(RejectionReason.durationUnreadable);
  } else if (duration <= 0) {
    rejections.add(RejectionReason.durationInvalid);
  } else if (duration > limits.maxDurationMs) {
    rejections.add(RejectionReason.durationExceeded);
  } else if (duration < limits.recommendedMinDurationMs) {
    flags.add(
      const QualityFlag(
        QualityFlagCode.shorterThanRecommended,
        FlagSeverity.info,
        FlagSource.measured,
      ),
    );
  } else if (duration > limits.recommendedMaxDurationMs) {
    flags.add(
      const QualityFlag(
        QualityFlagCode.longerThanRecommended,
        FlagSeverity.info,
        FlagSource.measured,
      ),
    );
  }

  if (m.hasVideoTrack) {
    final w = m.width;
    final h = m.height;
    if (w == null || h == null || w <= 0 || h <= 0) {
      rejections.add(RejectionReason.dimensionsUnreadable);
    }
    final container = m.container;
    if (container != null && !supportedContainers.contains(container)) {
      rejections.add(RejectionReason.containerUnsupported);
    }
    switch (m.decodeSupport) {
      case DecodeSupport.unsupported:
        rejections.add(RejectionReason.codecUnsupported);
      case DecodeSupport.unknown:
        flags.add(
          const QualityFlag(
            QualityFlagCode.decodeSupportUnknown,
            FlagSeverity.info,
            FlagSource.unknown,
          ),
        );
      case DecodeSupport.supported:
        break;
    }
    if (m.frameRate == null) {
      flags.add(
        const QualityFlag(
          QualityFlagCode.frameRateUnknown,
          FlagSeverity.info,
          FlagSource.unknown,
        ),
      );
    }
  }

  if (m.hasImpossibleValues) {
    rejections.add(RejectionReason.metadataInvalid);
  }

  return ValidationResult(rejections: rejections, flags: flags);
}

/// What can be decided from the size the picker already knows, before any byte is read.
///
/// `null` means "cannot tell yet" (unknown size) or "fine so far". This is the same limit
/// [validateVideo] applies to the probed size; checking it early only saves the work of opening
/// a file that is already known to be unusable. It never looks at the extension or a MIME type.
RejectionReason? rejectBySizeBeforeProbe(
  int? sizeBytes,
  VideoInputLimits limits,
) {
  if (sizeBytes == null) return null;
  if (sizeBytes <= 0) return RejectionReason.emptyFile;
  if (sizeBytes > limits.maxSizeBytes) return RejectionReason.sizeExceeded;
  return null;
}
