import 'dart:io';

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/blob_url_owner.dart';
import 'package:arty/features/video_input/data/image_picker_video_picker.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/platform/android_media_probe.dart';
import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

/// Where ARTY keeps its own thumbnails: `<temporary directory>/arty_video_input`.
Future<String> defaultThumbnailDirectory() async =>
    '${(await getTemporaryDirectory()).path}/$kArtyMediaDir';

/// Thumbnails are named `thumb_<clip id>.jpg` by the native probe. Nothing else is ARTY's here.
final RegExp _thumbnailName = RegExp(r'^thumb_[A-Za-z0-9-]+\.jpg$');

/// Deletes only what ARTY may delete, one file at a time.
///
/// A file is deleted only when all of these hold: it is a regular file (not a link, not a
/// directory), the real location of its folder (symbolic links and junctions resolved) is inside
/// a folder ARTY owns, and, for ARTY's own thumbnails, its name is `thumb_<id>.jpg` in ARTY's
/// thumbnail folder. It never empties a folder, never deletes recursively and never touches a
/// path because of its age alone: the age only narrows which of ARTY's own thumbnails, and which
/// of the picker's copies, are leftovers of an earlier run. A leftover copy also has the shape
/// `isPickerCopy`, is the only thing in its folder when it has a folder of its own, and is not a
/// file this session was handed.
///
/// On the web the resources are object URLs (the picked file and its preview frame); they are
/// revoked through [BlobUrlOwner], which refuses URLs ARTY did not adopt.
class ArtyClipFiles implements ClipFiles {
  const ArtyClipFiles({
    this.blobs,
    this.ownedRoots = artyOwnedRoots,
    this.thumbnailDirectory = defaultThumbnailDirectory,
    this.clock = DateTime.now,
    this.staleAfter = const Duration(minutes: 10),
    this.isPickerCopy = isImagePickerCopy,
  });

  final BlobUrlOwner? blobs;
  final Future<List<String>> Function() ownedRoots;
  final Future<String> Function() thumbnailDirectory;
  final DateTime Function() clock;

  /// A thumbnail or picker copy older than this, with no clip holding it, is a leftover of an
  /// earlier run.
  final Duration staleAfter;

  /// Is this file shaped like a copy `image_picker` made (see [isImagePickerCopy])? Being inside
  /// the temporary folder is not enough: that folder is shared with other code.
  final bool Function(String root, String parent, String name) isPickerCopy;

  @override
  Future<void> release(VideoClip clip) async {
    if (kIsWeb) {
      final picture = clip.thumbnail?.filePath;
      if (picture != null) blobs?.release(picture);
      final media = clip.media;
      if (media != null) await releaseMedia(media);
      return;
    }
    await _deleteThumbnail(clip.thumbnail);
    final media = clip.media;
    if (media != null) await releaseMedia(media);
  }

  @override
  Future<void> releaseMedia(LocalMediaRef media) async {
    if (kIsWeb) {
      if (media.ownedByArty) blobs?.release(media.path);
      return;
    }
    if (!media.ownedByArty) return;
    // Second guard: the flag alone is not enough to delete something.
    await _deleteWithin(
      await ownedRoots(),
      media.path,
      requirePickerShape: true,
    );
  }

  @override
  Future<void> sweepStale() async {
    if (kIsWeb) return;
    try {
      final dir = await thumbnailDirectory();
      final canonicalDir = await _canonical(Directory(dir));
      if (canonicalDir == null) return;
      if (!await _isInsideAnyRoot(await ownedRoots(), canonicalDir, '')) return;
      final cutoff = clock().subtract(staleAfter);
      await for (final entity in Directory(
        canonicalDir,
      ).list(followLinks: false)) {
        final name = entity.uri.pathSegments.last;
        if (!_thumbnailName.hasMatch(name)) continue;
        if (FileSystemEntity.typeSync(entity.path, followLinks: false) !=
            FileSystemEntityType.file) {
          continue;
        }
        if ((await File(entity.path).lastModified()).isAfter(cutoff)) continue;
        await _deleteQuietly(entity.path);
      }
    } on Object {
      // Housekeeping only: never an error for the user, and nothing to log (a path may be in it).
    }
  }

  @override
  Future<void> sweepStaleCopies({
    required Iterable<String> Function() held,
    required bool Function() pickerBusy,
  }) async {
    if (kIsWeb) return;
    try {
      final cutoff = clock().subtract(staleAfter);
      // Asked with no `await` before the deletion starts, so the answer cannot go out of date.
      bool stays(String path) =>
          File(path).lastModifiedSync().isAfter(cutoff) ||
          pickerBusy() ||
          held().any(
            (other) =>
                File(other).existsSync() &&
                FileSystemEntity.identicalSync(path, other),
          );
      final roots = await ownedRoots();
      for (final root in roots) {
        final canonicalRoot = await _canonical(Directory(root));
        if (canonicalRoot == null) continue;
        await for (final entity in Directory(
          canonicalRoot,
        ).list(followLinks: false)) {
          try {
            final path = await _copyAt(canonicalRoot, entity.path);
            if (path == null) continue;
            await _deleteWithin(
              roots,
              path,
              requirePickerShape: true,
              unless: stays,
            );
          } on Object {
            // This one stays; the next is still looked at.
          }
        }
      }
    } on Object {
      // Housekeeping only, as above.
    }
  }

  /// The one file that an entry of [root] may stand for: the entry itself, or the only thing in a
  /// folder that the picker named. A folder with more in it is not the picker's alone, and no
  /// folder below the first level is opened.
  Future<String?> _copyAt(String root, String path) async {
    switch (FileSystemEntity.typeSync(path, followLinks: false)) {
      case FileSystemEntityType.file:
        return path;
      case FileSystemEntityType.directory when _isUuidChildOf(root, path):
        final inside = await Directory(path)
            .list(followLinks: false)
            .take(2)
            .toList();
        return inside.length == 1 ? inside.single.path : null;
      default:
        return null;
    }
  }

  Future<void> _deleteThumbnail(ThumbnailRef? thumbnail) async {
    final path = thumbnail?.filePath;
    if (path == null) return;
    final name = path.replaceAll('\\', '/').split('/').last;
    if (!_thumbnailName.hasMatch(name)) return;
    await _deleteWithin([await thumbnailDirectory()], path);
  }

  /// Deletes [path] if it is a regular file whose real folder is inside one of [roots], and
  /// [unless] does not keep it.
  Future<void> _deleteWithin(
    List<String> roots,
    String path, {
    bool requirePickerShape = false,
    bool Function(String path)? unless,
  }) async {
    if (FileSystemEntity.typeSync(path, followLinks: false) !=
        FileSystemEntityType.file) {
      return; // missing, a link or a directory: not ours to delete
    }
    final parent = await _canonical(File(path).parent);
    if (parent == null) return;
    final name = path.replaceAll('\\', '/').split('/').last;
    final root = await _rootContaining(roots, parent, name);
    if (root == null) return;
    if (requirePickerShape && !isPickerCopy(root, parent, name)) return;
    final real = '$parent${Platform.pathSeparator}$name';
    if (unless != null && unless(real)) return;
    await _deleteQuietly(real);
    if (requirePickerShape) await _removeEmptyPickerFolder(root, parent);
  }

  /// `image_picker` on Android copies into `<cache>/<uuid>/<name>`. Once the copy is gone its folder
  /// is empty; remove it, but only that one level, only when it is empty and only when its name is
  /// a uuid directly below the root. `Directory.delete` without `recursive` refuses a non-empty one.
  Future<void> _removeEmptyPickerFolder(String root, String parent) async {
    if (!_isUuidChildOf(root, parent)) return;
    try {
      await Directory(parent).delete();
    } on FileSystemException {
      // Not empty or already gone: leave it.
    }
  }

  Future<String?> _rootContaining(
    List<String> roots,
    String canonicalParent,
    String name,
  ) async {
    final target = name.isEmpty ? canonicalParent : '$canonicalParent/$name';
    for (final root in roots) {
      final canonicalRoot = await _canonical(Directory(root));
      if (canonicalRoot != null && isPathInside(canonicalRoot, target)) {
        return canonicalRoot;
      }
    }
    return null;
  }

  Future<bool> _isInsideAnyRoot(
    List<String> roots,
    String canonicalParent,
    String name,
  ) async {
    final target = name.isEmpty ? canonicalParent : '$canonicalParent/$name';
    for (final root in roots) {
      final canonicalRoot = await _canonical(Directory(root));
      if (canonicalRoot != null && isPathInside(canonicalRoot, target)) {
        return true;
      }
    }
    return false;
  }

  /// The real location of a folder, with every link resolved. `null` if it does not exist.
  Future<String?> _canonical(Directory dir) async {
    try {
      return await dir.resolveSymbolicLinks();
    } on FileSystemException {
      return null;
    }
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

final RegExp _uuidName = RegExp(
  r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$',
);

bool _isUuidChildOf(String root, String parent) {
  final r = root.replaceAll('\\', '/');
  final p = parent.replaceAll('\\', '/');
  final base = r.endsWith('/') ? r : '$r/';
  if (!p.startsWith(base)) return false;
  return _uuidName.hasMatch(p.substring(base.length));
}

/// The two shapes `image_picker` gives its copy of a video, as read in the locked plugin sources
/// (`image_picker_android` 0.8.13+25, `image_picker_ios` 0.8.13+16):
///  * Android: `<cache>/<uuid>/<file name>` (FileUtils.getPathFromCopyOfFileFromUri);
///  * iOS: `<NSTemporaryDirectory>/image_picker_<guid><file name>` (ImagePickerPhotoAssetUtil).
/// A file that has neither shape is not a picker copy, whatever folder it is in. The iOS shape is
/// unverified on a device (no Mac available).
bool isImagePickerCopy(String root, String parent, String name) {
  final r = root.replaceAll('\\', '/');
  final p = parent.replaceAll('\\', '/');
  if (name.startsWith('image_picker_') && p == r) return true;
  return _isUuidChildOf(root, parent);
}
