import 'dart:math';

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/arty_clip_files.dart';
import 'package:arty/features/video_input/data/blob_revoke.dart';
import 'package:arty/features/video_input/data/blob_url_owner.dart';
import 'package:arty/features/video_input/data/flow_history.dart';
import 'package:arty/features/video_input/data/image_picker_video_picker.dart';
import 'package:arty/features/video_input/data/video_player_probe.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/platform/android_media_probe.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// The limits every check uses. Override in one place to change them.
final videoInputLimitsProvider = Provider<VideoInputLimits>(
  (ref) => VideoInputLimits.defaults,
);

/// Real adapters. Fakes are never the default: they exist only in tests and in the debug-only
/// preview feature, which overrides these providers locally.
final videoPickerProvider = Provider<VideoPicker>(
  (ref) => ImagePickerVideoPicker(blobs: ref.read(blobUrlOwnerProvider)),
);

/// Web only: which object URLs ARTY owns and may revoke. One per app.
final blobUrlOwnerProvider = Provider<BlobUrlOwner>(
  (ref) => BlobUrlOwner(revoke: revokeObjectUrl),
);

final mediaProbeProvider = Provider<MediaProbe>(
  (ref) => !kIsWeb && defaultTargetPlatform == TargetPlatform.android
      ? AndroidMediaProbe()
      : VideoPlayerProbe(blobs: ref.read(blobUrlOwnerProvider)),
);

final clipFilesProvider = Provider<ClipFiles>(
  (ref) => ArtyClipFiles(blobs: ref.read(blobUrlOwnerProvider)),
);

/// The browser history of the flow; `null` outside the browser.
final flowHistoryProvider = Provider<FlowHistory?>(
  (ref) => createFlowHistory(),
);

typedef IdGenerator = String Function();
typedef Clock = DateTime Function();

/// Opaque random ids (UUID v4 format). They say nothing about the file.
final idGeneratorProvider = Provider<IdGenerator>((ref) {
  final random = Random.secure();
  return () {
    final bytes = List<int>.generate(16, (_) => random.nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    String hex(int from, int to) => bytes
        .sublist(from, to)
        .map((b) => b.toRadixString(16).padLeft(2, '0'))
        .join();
    return '${hex(0, 4)}-${hex(4, 6)}-${hex(6, 8)}-${hex(8, 10)}-${hex(10, 16)}';
  };
});

final clockProvider = Provider<Clock>(
  (ref) =>
      () => DateTime.now().toUtc(),
);

/// How long reading one file may take before the controller gives up and cancels it. A backstop
/// above the adapters' own timeouts, so the UI can never wait forever. Tests override it.
final probeBackstopProvider = Provider<Duration>(
  (ref) => const Duration(seconds: 45),
);
