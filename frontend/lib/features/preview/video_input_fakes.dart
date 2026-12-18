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

  @override
  Future<ProbeOutcome> probe(LocalMediaRef media, {required String clipId}) {
    probed.add(clipId);
    return onProbe(media, clipId);
  }

  @override
  Future<double?> measureBrightness(LocalMediaRef media) {
    measured.add(media.path);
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
