import 'dart:async';

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';

/// Fake adapters for tests and the debug preview gallery. They live under `features/preview`,
/// which release builds never reference, so none of this can reach production
/// (proved by scripts/check_release_build.py). Nothing here reads a file or the network.

typedef PickScript = Future<PickOutcome> Function(VideoRole role);
typedef ProbeScript = Future<ProbeOutcome> Function(
  LocalMediaRef media,
  String clipId,
);
typedef BrightnessScript = Future<double?> Function(LocalMediaRef media);

class FakeVideoPicker implements VideoPicker {
  FakeVideoPicker({required this.onPick, this.lost});

  final PickScript onPick;
  Picked? lost;
  final List<VideoRole> calls = [];

  @override
  Future<PickOutcome> pickVideo(VideoRole role) {
    calls.add(role);
    return onPick(role);
  }

  @override
  Future<Picked?> recoverLostPick() async {
    final result = lost;
    lost = null;
    return result;
  }
}

class FakeMediaProbe implements MediaProbe {
  FakeMediaProbe({required this.onProbe, BrightnessScript? onBrightness})
    : onBrightness = onBrightness ?? ((_) async => null);

  final ProbeScript onProbe;
  final BrightnessScript onBrightness;
  final List<String> probed = [];
  final List<String> measured = [];

  /// What the controller asked for, so tests can check that it passed the limit on and cancelled.
  final List<int?> probeMaxSizes = [];
  final List<CancelToken?> probeTokens = [];
  final List<CancelToken?> brightnessTokens = [];

  @override
  Future<ProbeOutcome> probe(
    LocalMediaRef media, {
    required String clipId,
    int? maxSizeBytes,
    CancelToken? cancel,
  }) {
    probed.add(clipId);
    probeMaxSizes.add(maxSizeBytes);
    probeTokens.add(cancel);
    return onProbe(media, clipId);
  }

  @override
  Future<double?> measureBrightness(
    LocalMediaRef media, {
    CancelToken? cancel,
  }) {
    measured.add(media.path);
    brightnessTokens.add(cancel);
    return onBrightness(media);
  }
}

class FakeClipFiles implements ClipFiles {
  final List<String> releasedClips = [];
  final List<String> releasedMedia = [];

  @override
  Future<void> release(VideoClip clip) async {
    releasedClips.add(clip.id);
    final media = clip.media;
    if (media != null) releasedMedia.add(media.path);
  }

  @override
  Future<void> releaseMedia(LocalMediaRef media) async =>
      releasedMedia.add(media.path);

  int sweeps = 0;

  @override
  Future<void> sweepStale() async => sweeps++;

  /// One entry for each sweep of the picker's copies: what the session held when it asked.
  final List<Set<String>> copySweeps = [];

  @override
  Future<void> sweepStaleCopies({
    required Iterable<String> Function() held,
    required bool Function() pickerBusy,
  }) async => copySweeps.add(held().toSet());
}

/// Metadata for a healthy synthetic clip, with overrides for the cases a test cares about.
VideoMetadata syntheticMetadata({
  int sizeBytes = 4000000,
  int? durationMs = 12000,
  String? container = 'mp4',
  String? codec = 'h264',
  int? width = 360,
  int? height = 640,
  int? rotation = 0,
  bool hasVideoTrack = true,
  DecodeSupport decode = DecodeSupport.supported,
}) => VideoMetadata(
  sizeBytes: sizeBytes,
  durationMs: durationMs,
  container: container,
  videoCodec: codec,
  width: width,
  height: height,
  rotationDegrees: rotation,
  frameRate: 25,
  hasVideoTrack: hasVideoTrack,
  hasAudioTrack: false,
  decodeSupport: decode,
  source: MetadataSource.synthetic,
);
