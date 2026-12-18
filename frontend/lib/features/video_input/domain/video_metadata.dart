/// Whether this device can decode the clip's video stream.
enum DecodeSupport { supported, unsupported, unknown }

/// Which adapter produced the metadata. Recorded so that a value is never mistaken for a
/// measurement from a different source.
enum MetadataSource { androidNative, videoPlayer, synthetic }

/// What the platform could tell us about one clip. Every optional field is `null` when the
/// platform could not provide it. Nothing is guessed: no assumed 30 FPS, no assumed rotation.
class VideoMetadata {
  const VideoMetadata({
    required this.sizeBytes,
    required this.durationMs,
    required this.hasVideoTrack,
    required this.decodeSupport,
    required this.source,
    this.container,
    this.videoCodec,
    this.width,
    this.height,
    this.rotationDegrees,
    this.frameRate,
    this.hasAudioTrack,
    this.bitDepth,
  });

  /// Bytes on disk of the file that was picked.
  final int sizeBytes;

  /// Milliseconds, from container or stream timestamps; `null` if unreadable.
  final int? durationMs;

  /// Lower-case short name (`mp4`, `mov`, ...) or `null` when unknown.
  final String? container;

  /// Lower-case short name (`h264`, `hevc`, ...) or `null` when unknown.
  final String? videoCodec;

  /// Stored (unrotated) frame size in pixels.
  final int? width;
  final int? height;

  /// Clockwise degrees (0, 90, 180, 270) the player must apply, or `null` when not reported.
  final int? rotationDegrees;

  /// Average frames per second when the platform reports a trustworthy value, else `null`.
  /// Variable frame rate clips make this an average, never a promise.
  final double? frameRate;

  final bool hasVideoTrack;
  final bool? hasAudioTrack;

  /// 8, 10, ... when known (HEVC 10-bit shows as 10), else `null`.
  final int? bitDepth;

  final DecodeSupport decodeSupport;
  final MetadataSource source;

  bool get _quarterTurn => rotationDegrees == 90 || rotationDegrees == 270;

  /// Frame size as the viewer sees it, after the rotation is applied.
  int? get displayWidth => _quarterTurn ? height : width;
  int? get displayHeight => _quarterTurn ? width : height;

  bool get isPortrait {
    final w = displayWidth;
    final h = displayHeight;
    return w != null && h != null && h > w;
  }
}
