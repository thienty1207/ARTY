import 'dart:io';

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/image_picker_video_picker.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/platform/android_media_probe.dart';
import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

/// Deletes only what ARTY may delete, one file at a time. It never empties a folder and never
/// touches a path outside the app's temporary directory, whatever the clip claims.
class ArtyClipFiles implements ClipFiles {
  const ArtyClipFiles();

  @override
  Future<void> release(VideoClip clip) async {
    if (kIsWeb) return;
    await _deleteThumbnail(clip.thumbnail);
    final media = clip.media;
    if (media != null) await releaseMedia(media);
  }

  @override
  Future<void> releaseMedia(LocalMediaRef media) async {
    if (kIsWeb || !media.ownedByArty) return;
    // Second guard: the flag alone is not enough to delete something.
    for (final root in await artyOwnedRoots()) {
      if (isPathInside(root, media.path)) {
        await _deleteQuietly(media.path);
        return;
      }
    }
  }

  Future<void> _deleteThumbnail(ThumbnailRef? thumbnail) async {
    final path = thumbnail?.filePath;
    if (path == null) return;
    final dir = '${(await getTemporaryDirectory()).path}/$kArtyMediaDir';
    if (!isPathInside(dir, path)) return;
    await _deleteQuietly(path);
  }

  Future<void> _deleteQuietly(String path) async {
    try {
      final file = File(path);
      if (file.existsSync()) await file.delete();
    } on FileSystemException {
      // Already gone or locked: nothing to clean, and the path must not be logged.
    }
  }
}
