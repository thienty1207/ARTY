// Source of the typed bridge between Dart and the Android media APIs (SPEC-002, ADR-023).
// Regenerate with:  dart run pigeon --input pigeons/media_probe.dart
// Only paths and small values cross the bridge: never frames, never Base64, never the video.
import 'package:pigeon/pigeon.dart';

@ConfigurePigeon(
  PigeonOptions(
    dartOut: 'lib/platform/media_probe_api.g.dart',
    dartOptions: DartOptions(),
    kotlinOut: 'android/app/src/main/kotlin/app/arty/arty/MediaProbeApi.g.kt',
    kotlinOptions: KotlinOptions(package: 'app.arty.arty'),
    dartPackageName: 'arty',
  ),
)
/// Why the file could not be read as a video.
enum NativeProbeFailure {
  /// The file is missing or unreadable (permission, deleted).
  accessDenied,

  /// Not a media file at all (for example text renamed to .mp4).
  notAVideo,

  /// Looks like an MP4/MOV but cannot be read (cut off, damaged).
  corruptFile,

  /// Larger than the limit Dart passed in. Refused before the file is opened.
  sizeExceeded,
}

enum NativeDecodeSupport { supported, unsupported, unknown }

class NativeProbeResult {
  NativeProbeResult({
    this.failure,
    this.sizeBytes,
    this.durationMs,
    this.container,
    this.videoCodec,
    this.width,
    this.height,
    this.rotationDegrees,
    this.frameRate,
    this.hasVideoTrack,
    this.hasAudioTrack,
    this.bitDepth,
    this.decodeSupport,
    this.thumbnailPath,
    this.thumbnailWidth,
    this.thumbnailHeight,
    this.cancelled,
  });

  NativeProbeFailure? failure;
  int? sizeBytes;
  int? durationMs;
  String? container;
  String? videoCodec;
  int? width;
  int? height;
  int? rotationDegrees;
  double? frameRate;
  bool? hasVideoTrack;
  bool? hasAudioTrack;
  int? bitDepth;
  NativeDecodeSupport? decodeSupport;
  String? thumbnailPath;
  int? thumbnailWidth;
  int? thumbnailHeight;

  /// The task was cancelled (see `cancel`) before it finished. Nothing else in the result is valid.
  bool? cancelled;
}

class NativeBrightnessResult {
  NativeBrightnessResult({
    this.meanLuma,
    required this.sampledFrames,
    this.cancelled,
  });

  /// Mean luma in 0..1 over the sampled frames, or null when no frame could be read or the task
  /// was cancelled.
  double? meanLuma;

  /// Frames actually read. After a cancel this is how many were read before the worker stopped.
  int sampledFrames;

  /// The task was cancelled before it finished; [meanLuma] is then null.
  bool? cancelled;
}

@HostApi()
abstract class MediaProbeHostApi {
  /// Reads container and track information and writes one small JPEG into [thumbnailDirectory].
  @asyncCallback
  NativeProbeResult probe(
    String taskId,
    String path,
    String thumbnailDirectory,
    String thumbnailName,
    int thumbnailMaxEdge,
    int maxSizeBytes,
  );

  /// Mean luma of [sampleCount] frames spread over the clip. Content analysis: Dart calls it only
  /// after the user has given processing consent.
  @asyncCallback
  NativeBrightnessResult measureBrightness(
    String taskId,
    String path,
    int sampleCount,
  );

  /// Withdraws the task [taskId]. A task still waiting for the worker is dropped at once; a running
  /// one stops before it reads its next frame and answers with `cancelled: true`. Unknown ids and
  /// finished tasks are ignored, so a late cancel can never touch a newer task.
  void cancel(String taskId);
}
