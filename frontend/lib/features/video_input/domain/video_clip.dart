import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

/// A small preview image. Only a path travels: the picture is a file, never bytes in memory.
class ThumbnailRef {
  const ThumbnailRef({
    this.filePath,
    required this.width,
    required this.height,
    this.synthetic = false,
  });

  /// JPEG written by ARTY into its own temporary directory. `null` for synthetic previews.
  final String? filePath;
  final int width;
  final int height;

  /// True for a drawn placeholder used by the debug gallery (never a frame of a real video).
  final bool synthetic;
}

/// Runtime-only handle to the picked file. It is never serialised (a path can identify the
/// user), and it is how S003 finds the file again during the same session.
class LocalMediaRef {
  const LocalMediaRef({
    required this.path,
    required this.ownedByArty,
    this.sizeBytes,
  });

  /// Size known when the file was picked (cheap to read there), or `null`.
  final int? sizeBytes;

  /// File path (or a `blob:` URL on the web). Never log it.
  final String path;

  /// True only for a file inside ARTY's own temporary directory: one ARTY made, or the copy the
  /// picker plugin made for ARTY. The user's own video is never owned, so it is never deleted.
  final bool ownedByArty;
}

/// One clip in a slot: what was picked, what was found out about it and what the user said.
class VideoClip {
  const VideoClip({
    required this.id,
    required this.role,
    required this.metadata,
    required this.validation,
    this.thumbnail,
    this.media,
    this.answers = const QualityAnswers(),
    this.rightsAcknowledgedAt,
    this.measuredMeanLuma,
    this.roleUnconfirmed = false,
  });

  /// Opaque id. Carries no information about the file.
  final String id;
  final VideoRole role;
  final VideoMetadata metadata;
  final ValidationResult validation;
  final ThumbnailRef? thumbnail;
  final LocalMediaRef? media;
  final QualityAnswers answers;

  /// When the user confirmed the right to use this clip (UTC). `null` = not confirmed.
  final DateTime? rightsAcknowledgedAt;

  /// Measured brightness, mean luma 0..1 over a few sampled frames; `null` = not measured.
  final double? measuredMeanLuma;

  /// True for a pick the system handed back after it had killed ARTY: the file is real, but
  /// which video it is meant to be is not known until the user says so. No manifest and no
  /// analysis happen while this is set.
  final bool roleUnconfirmed;

  /// The verdict when the clip was admitted. Code that is given [VideoInputLimits] uses
  /// [validationUnder] instead, so that it never mixes two sets of limits.
  bool get rejected => !validation.accepted;

  /// The verdict of [limits] on this clip's metadata.
  ValidationResult validationUnder(VideoInputLimits limits) =>
      validateVideo(metadata, limits);

  VideoClip copyWith({
    VideoRole? role,
    bool? roleUnconfirmed,
    QualityAnswers? answers,
    double? measuredMeanLuma,
    bool clearMeasuredMeanLuma = false,
    DateTime? rightsAcknowledgedAt,
    bool clearMedia = false,
  }) => VideoClip(
    id: id,
    role: role ?? this.role,
    roleUnconfirmed: roleUnconfirmed ?? this.roleUnconfirmed,
    metadata: metadata,
    validation: validation,
    thumbnail: thumbnail,
    media: clearMedia ? null : media,
    answers: answers ?? this.answers,
    rightsAcknowledgedAt: rightsAcknowledgedAt ?? this.rightsAcknowledgedAt,
    measuredMeanLuma: clearMeasuredMeanLuma
        ? null
        : (measuredMeanLuma ?? this.measuredMeanLuma),
  );

  /// Every statement about this clip's quality under [limits], each with its source.
  List<QualityFlag> flags(VideoInputLimits limits) => clipQualityFlags(
    metadata,
    limits,
    answers: answers,
    measuredMeanLuma: measuredMeanLuma,
  );
}

/// The one rule that turns facts about a clip into quality statements. The manifest writer and
/// the manifest reader both use it, so a flag that the facts do not support cannot be written
/// or read.
List<QualityFlag> clipQualityFlags(
  VideoMetadata metadata,
  VideoInputLimits limits, {
  required QualityAnswers answers,
  double? measuredMeanLuma,
}) {
  final result = <QualityFlag>[...validateVideo(metadata, limits).flags];
  if (measuredMeanLuma != null && measuredMeanLuma < limits.lowLightMeanLuma) {
    result.add(
      const QualityFlag(
        QualityFlagCode.lowLightMeasured,
        FlagSeverity.warning,
        FlagSource.measured,
      ),
    );
  }
  void add(QualityFlagCode code) => result.add(
    QualityFlag(code, FlagSeverity.warning, FlagSource.userReported),
  );
  switch (answers.singlePerson) {
    case Answer.no:
      add(QualityFlagCode.notSinglePersonReported);
    case Answer.unsure:
      add(QualityFlagCode.singlePersonUnsureReported);
    case Answer.yes || null:
      break;
  }
  switch (answers.fullBody) {
    case Answer.no:
      add(QualityFlagCode.notFullBodyReported);
    case Answer.unsure:
      add(QualityFlagCode.fullBodyUnsureReported);
    case Answer.yes || null:
      break;
  }
  switch (answers.lighting) {
    case Answer.no:
      add(QualityFlagCode.lowLightReported);
    case Answer.unsure:
      add(QualityFlagCode.lowLightUnsureReported);
    case Answer.yes || null:
      break;
  }
  return result;
}
