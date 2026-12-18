import 'dart:async';
import 'dart:io' show File;

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter/foundation.dart';
import 'package:video_player/video_player.dart';

/// Cross-platform fallback probe (web, iOS and anything without a native adapter).
///
/// `video_player` can open a clip and report its duration and picture size. It cannot say which
/// container or codec it is, cannot read the frame rate, cannot measure brightness and cannot
/// cut a thumbnail, so those stay `null` (unknown) and `decodeSupport` means only "this platform
/// opened it". It also cannot tell a fake file from a damaged one: both are `unreadable`.
class VideoPlayerProbe implements MediaProbe {
  const VideoPlayerProbe({this.timeout = const Duration(seconds: 20)});

  final Duration timeout;

  @override
  Future<ProbeOutcome> probe(
    LocalMediaRef media, {
    required String clipId,
    int? maxSizeBytes,
    CancelToken? cancel,
  }) async {
    if (media.sizeBytes == 0) {
      return const ProbeFailed(RejectionReason.emptyFile);
    }
    final controller = kIsWeb
        ? VideoPlayerController.networkUrl(Uri.parse(media.path))
        : VideoPlayerController.file(File(media.path));
    try {
      await controller.initialize().timeout(timeout);
      final value = controller.value;
      final size = value.size;
      final hasVideo = size.width > 0 && size.height > 0;
      return ProbeSucceeded(
        VideoMetadata(
          sizeBytes: media.sizeBytes ?? 0,
          durationMs: value.duration.inMilliseconds == 0
              ? null
              : _ceilMs(value.duration),
          width: hasVideo ? size.width.round() : null,
          height: hasVideo ? size.height.round() : null,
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
