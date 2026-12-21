import 'dart:async';
import 'dart:io' show File;

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/blob_url_owner.dart';
import 'package:arty/features/video_input/data/web_thumbnail.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter/foundation.dart';
import 'package:video_player/video_player.dart';

/// Cross-platform fallback probe (web, iOS and anything without a native adapter).
///
/// `video_player` can open a clip and report its duration and picture size. It cannot say which
/// container or codec it is, cannot read the frame rate and cannot measure brightness, so those
/// stay `null` (unknown) and `decodeSupport` means only "this platform opened it". It also cannot
/// tell a fake file from a damaged one: both are `unreadable`.
///
/// In a browser it also cuts one small preview frame ([captureWebThumbnail]); on other platforms
/// that fall back to this probe there is none.
class VideoPlayerProbe implements MediaProbe {
  const VideoPlayerProbe({
    this.timeout = const Duration(seconds: 20),
    this.blobs,
    this.thumbnailOf = captureWebThumbnail,
  });

  final Duration timeout;

  /// Takes ownership of the object URL of a thumbnail, so that it is revoked with its clip.
  final BlobUrlOwner? blobs;

  final Future<ThumbnailRef?> Function(String url, {CancelToken? cancel})
  thumbnailOf;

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
    // Refuse an oversized file before a decoder is asked to open it (same rule as the Android probe).
    final size = media.sizeBytes;
    if (maxSizeBytes != null && size != null && size > maxSizeBytes) {
      return const ProbeFailed(RejectionReason.sizeExceeded);
    }
    final outcome = await _open(media, cancel);
    if (outcome is! ProbeSucceeded || !outcome.metadata.hasVideoTrack) {
      return outcome;
    }
    final thumbnail = await thumbnailOf(media.path, cancel: cancel);
    final url = thumbnail?.filePath;
    if (url != null) blobs?.adopt(url);
    // Given up on while the frame was being cut: nothing may keep the picture alive.
    if (cancel?.isCancelled ?? false) {
      if (url != null) blobs?.release(url);
      return const ProbeCancelled();
    }
    return ProbeSucceeded(outcome.metadata, thumbnail: thumbnail);
  }

  Future<ProbeOutcome> _open(LocalMediaRef media, CancelToken? cancel) async {
    final controller = kIsWeb
        ? VideoPlayerController.networkUrl(Uri.parse(media.path))
        : VideoPlayerController.file(File(media.path));
    try {
      // Race the open against cancellation: a removed or replaced clip stops here at once instead
      // of the decoder working on a URL that has been revoked until the timeout.
      final opened = controller.initialize().timeout(timeout);
      final cancelled = Completer<void>();
      cancel?.onCancel(() {
        if (!cancelled.isCompleted) cancelled.complete();
      });
      final first = await Future.any<bool>([
        opened.then((_) => true),
        cancelled.future.then((_) => false),
      ]);
      if (!first) {
        unawaited(opened.then<void>((_) {}, onError: (_) {}));
        return const ProbeCancelled();
      }
      final value = controller.value;
      final pictureSize = value.size;
      final hasVideo = pictureSize.width > 0 && pictureSize.height > 0;
      return ProbeSucceeded(
        VideoMetadata(
          sizeBytes: media.sizeBytes ?? 0,
          durationMs: value.duration.inMilliseconds == 0
              ? null
              : _ceilMs(value.duration),
          width: hasVideo ? pictureSize.width.round() : null,
          height: hasVideo ? pictureSize.height.round() : null,
          hasVideoTrack: hasVideo,
          decodeSupport: hasVideo
              ? DecodeSupport.supported
              : DecodeSupport.unknown,
          source: MetadataSource.videoPlayer,
        ),
      );
    } on TimeoutException {
      return const ProbeFailed(RejectionReason.timedOut);
    } catch (_) {
      // Any plugin or platform error means "could not open it". The text could hold a path.
      return const ProbeFailed(RejectionReason.unreadable);
    } finally {
      await controller.dispose();
    }
  }

  @override
  Future<double?> measureBrightness(
    LocalMediaRef media, {
    CancelToken? cancel,
  }) async => null;

  /// Round up to the next millisecond so a clip a hair over the limit never passes.
  int _ceilMs(Duration d) => (d.inMicroseconds / 1000).ceil();
}
