import 'dart:async';
import 'dart:io' show File;

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/platform/media_probe_api.g.dart';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

/// Where ARTY writes its own thumbnails, below the app's temporary directory.
const String kArtyMediaDir = 'arty_video_input';

/// Longest edge of a thumbnail, in pixels. A preview, not a copy of the frame.
const int kThumbnailMaxEdge = 480;

/// [MediaProbe] backed by the Android media APIs (see `MediaProbeHandler.kt`).
class AndroidMediaProbe implements MediaProbe {
  AndroidMediaProbe({
    MediaProbeHostApi? api,
    this.timeout = const Duration(seconds: 30),
  }) : _api = api ?? MediaProbeHostApi();

  final MediaProbeHostApi _api;
  final Duration timeout;

  @override
  Future<ProbeOutcome> probe(
    LocalMediaRef media, {
    required String clipId,
  }) async {
    if (media.sizeBytes == 0) {
      return const ProbeFailed(RejectionReason.emptyFile);
    }
    final thumbDir = '${(await getTemporaryDirectory()).path}/$kArtyMediaDir';
    final NativeProbeResult result;
    try {
      result = await _api
          .probe(media.path, thumbDir, 'thumb_$clipId', kThumbnailMaxEdge)
          .timeout(timeout);
    } on TimeoutException {
      _discardThumbnail(thumbDir, clipId);
      return const ProbeFailed(RejectionReason.timedOut);
    } on PlatformException {
      _discardThumbnail(thumbDir, clipId);
      return const ProbeFailed(RejectionReason.corruptFile);
    }
    return mapNativeProbe(result);
  }

  /// The native job cannot be cancelled, so a frame it writes after we gave up would be orphaned.
  /// Delete now and once more after the timeout window; best effort, nothing is logged.
  void _discardThumbnail(String dir, String clipId) {
    void delete() {
      try {
        final file = File('$dir/thumb_$clipId.jpg');
        if (file.existsSync()) file.deleteSync();
      } on Object {
        // Already gone or locked.
      }
    }

    delete();
    Timer(timeout, delete);
  }

  @override
  Future<double?> measureBrightness(LocalMediaRef media) async {
    try {
      final result = await _api
          .measureBrightness(media.path, 5)
          .timeout(timeout);
      return result.meanLuma;
    } on TimeoutException {
      return null;
    } on PlatformException {
      return null;
    }
  }
}

/// Turns the bridge's wire type into ARTY's own types. Pure, so it can be tested without a device.
ProbeOutcome mapNativeProbe(NativeProbeResult r) {
  switch (r.failure) {
    case NativeProbeFailure.accessDenied:
      return const ProbeFailed(RejectionReason.accessDenied);
    case NativeProbeFailure.notAVideo:
      return const ProbeFailed(RejectionReason.notAVideo);
    case NativeProbeFailure.corruptFile:
      return const ProbeFailed(RejectionReason.corruptFile);
    case null:
      break;
  }
  if (r.sizeBytes == 0) return const ProbeFailed(RejectionReason.emptyFile);
  final thumbPath = r.thumbnailPath;
  return ProbeSucceeded(
    VideoMetadata(
      sizeBytes: r.sizeBytes ?? 0,
      durationMs: r.durationMs,
      container: r.container,
      videoCodec: r.videoCodec,
      width: r.width,
      height: r.height,
      rotationDegrees: r.rotationDegrees,
      frameRate: r.frameRate,
      hasVideoTrack: r.hasVideoTrack ?? false,
      hasAudioTrack: r.hasAudioTrack,
      bitDepth: r.bitDepth,
      decodeSupport: switch (r.decodeSupport) {
        NativeDecodeSupport.supported => DecodeSupport.supported,
        NativeDecodeSupport.unsupported => DecodeSupport.unsupported,
        NativeDecodeSupport.unknown || null => DecodeSupport.unknown,
      },
      source: MetadataSource.androidNative,
    ),
    thumbnail: thumbPath == null
        ? null
        : ThumbnailRef(
            filePath: thumbPath,
            width: r.thumbnailWidth ?? 0,
            height: r.thumbnailHeight ?? 0,
          ),
  );
}
