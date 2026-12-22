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
///
/// Every call gets a task id. When the [CancelToken] is cancelled the id is sent to the native
/// side, which drops the task if it is still waiting or stops it before the next frame. The
/// result of a cancelled task is thrown away here as well, so even a native reply that was
/// already on its way cannot be used.
class AndroidMediaProbe implements MediaProbe {
  AndroidMediaProbe({
    MediaProbeHostApi? api,
    this.timeout = const Duration(seconds: 30),
    this._temporaryDirectory = _appTemporaryDirectory,
  }) : _api = api ?? MediaProbeHostApi();

  final MediaProbeHostApi _api;
  final Future<String> Function() _temporaryDirectory;
  final Duration timeout;
  int _taskCounter = 0;

  String _newTaskId(String kind) => '$kind-${_taskCounter++}';

  /// Tells the native side to stop [taskId]. Never throws: a failed cancel only means the task
  /// ends by itself, and its result is ignored anyway.
  void _cancelNative(String taskId) {
    unawaited(_api.cancel(taskId).then<void>((_) {}, onError: (Object _) {}));
  }

  @override
  Future<ProbeOutcome> probe(
    LocalMediaRef media, {
    required String clipId,
    int? maxSizeBytes,
    CancelToken? cancel,
  }) async {
    if (cancel?.isCancelled ?? false) return const ProbeCancelled();
    if (media.sizeBytes == 0) {
      return const ProbeFailed(RejectionReason.emptyFile);
    }
    final thumbDir = '${await _temporaryDirectory()}/$kArtyMediaDir';
    final taskId = _newTaskId('probe');
    cancel?.onCancel(() => _cancelNative(taskId));
    final NativeProbeResult result;
    try {
      result = await _api
          .probe(
            taskId,
            media.path,
            thumbDir,
            'thumb_$clipId',
            kThumbnailMaxEdge,
            maxSizeBytes ?? kUnlimitedBytes,
          )
          .timeout(timeout);
    } on TimeoutException {
      _cancelNative(taskId);
      _discardThumbnail(thumbDir, clipId);
      return const ProbeFailed(RejectionReason.timedOut);
    } on PlatformException {
      _discardThumbnail(thumbDir, clipId);
      return const ProbeFailed(RejectionReason.corruptFile);
    }
    if (result.cancelled == true || (cancel?.isCancelled ?? false)) {
      _discardThumbnail(thumbDir, clipId);
      return const ProbeCancelled();
    }
    return mapNativeProbe(result);
  }

  /// A frame the native job wrote after we gave up would be orphaned. Delete now and once more
  /// after the timeout window; best effort, nothing is logged.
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
  Future<double?> measureBrightness(
    LocalMediaRef media, {
    CancelToken? cancel,
  }) async {
    if (cancel?.isCancelled ?? false) return null;
    final taskId = _newTaskId('luma');
    cancel?.onCancel(() => _cancelNative(taskId));
    try {
      final result = await _api
          .measureBrightness(taskId, media.path, 5)
          .timeout(timeout);
      if (result.cancelled == true || (cancel?.isCancelled ?? false)) {
        return null;
      }
      return result.meanLuma;
    } on TimeoutException {
      _cancelNative(taskId);
      return null;
    } on PlatformException {
      return null;
    }
  }
}

Future<String> _appTemporaryDirectory() async =>
    (await getTemporaryDirectory()).path;

/// Sent when the caller gave no limit: effectively none (the real limit lives in the domain).
const int kUnlimitedBytes = 1 << 62;

/// Turns the bridge's wire type into ARTY's own types. Pure, so it can be tested without a device.
ProbeOutcome mapNativeProbe(NativeProbeResult r) {
  switch (r.failure) {
    case NativeProbeFailure.accessDenied:
      return const ProbeFailed(RejectionReason.accessDenied);
    case NativeProbeFailure.notAVideo:
      return const ProbeFailed(RejectionReason.notAVideo);
    case NativeProbeFailure.corruptFile:
      return const ProbeFailed(RejectionReason.corruptFile);
    case NativeProbeFailure.sizeExceeded:
      return const ProbeFailed(RejectionReason.sizeExceeded);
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
      // A value the file cannot really have is "unknown", never passed on or guessed.
      rotationDegrees: normalizedRotation(r.rotationDegrees),
      frameRate: normalizedFrameRate(r.frameRate),
      hasVideoTrack: r.hasVideoTrack ?? false,
      hasAudioTrack: r.hasAudioTrack,
      bitDepth: normalizedBitDepth(r.bitDepth),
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
