import 'dart:io' show Directory, FileSystemException, Platform;

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/blob_url_owner.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';

/// The system video picker (`image_picker`, gallery only: S002 never opens a camera).
///
/// On Android 13+ and iOS the system picker hands over only the chosen file, so ARTY asks for no
/// storage or media-library permission.
class ImagePickerVideoPicker implements VideoPicker {
  ImagePickerVideoPicker({ImagePicker? picker, this._blobs})
    : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  /// Web only: takes ownership of the object URL the plugin creates for the chosen file.
  final BlobUrlOwner? _blobs;

  @override
  Future<PickOutcome> pickVideo(VideoRole role) async {
    try {
      final file = await _picker.pickVideo(source: ImageSource.gallery);
      if (file == null) return const PickCancelled();
      return Picked(await _toMedia(file));
    } on PlatformException {
      // The plugin reports a refused or revoked access this way. The code is not user-facing.
      return const PickFailed(RejectionReason.accessDenied);
    } on FileSystemException {
      // The copy the plugin made vanished (or the disk is full) before we could read its size.
      return const PickFailed(RejectionReason.accessDenied);
    }
  }

  @override
  Future<Picked?> recoverLostPick() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return null;
    try {
      final lost = await _picker.retrieveLostData();
      if (lost.isEmpty) return null;
      final file = lost.file ?? lost.files?.firstOrNull;
      if (file == null || lost.type == RetrieveType.image) return null;
      return Picked(await _toMedia(file));
    } on PlatformException {
      return null;
    }
  }

  Future<LocalMediaRef> _toMedia(XFile file) async {
    if (kIsWeb) {
      // The plugin made a `blob:` URL for this file. It is ARTY's to free, and only ARTY's.
      final isBlob = file.path.startsWith('blob:');
      if (isBlob) _blobs?.adopt(file.path);
      try {
        return LocalMediaRef(
          path: file.path,
          ownedByArty: isBlob,
          sizeBytes: await file.length(),
        );
      } on Object {
        if (isBlob) _blobs?.release(file.path);
        rethrow;
      }
    }
    final size = await file.length();
    return LocalMediaRef(
      path: file.path,
      ownedByArty: await _isInsideTemp(file.path),
      sizeBytes: size,
    );
  }

  /// The plugin copies the chosen video into the app's temporary directory. That copy is ARTY's
  /// to delete; anything else (a path in the user's library) is not.
  Future<bool> _isInsideTemp(String path) async {
    for (final root in await artyOwnedRoots()) {
      if (isPathInside(root, path)) return true;
    }
    return false;
  }
}

/// Folders whose files ARTY may delete: the app temporary directory and, on iOS, the process
/// temporary directory (`NSTemporaryDirectory()`), where the iOS picker writes its copy while
/// `path_provider` reports the Caches folder. The iOS part is unverified (no Mac available).
///
/// Nowhere else: on a computer, where the tests run, every program shares the temporary folder.
Future<List<String>> artyOwnedRoots() async {
  if (kIsWeb || !(Platform.isAndroid || Platform.isIOS)) return const [];
  return [
    (await getTemporaryDirectory()).path,
    if (defaultTargetPlatform == TargetPlatform.iOS) Directory.systemTemp.path,
  ];
}

/// True when [child] is strictly inside [parent]. String based on purpose: no file is opened.
bool isPathInside(String parent, String child) {
  String norm(String p) => p.replaceAll('\\', '/');
  final base = norm(parent).endsWith('/') ? norm(parent) : '${norm(parent)}/';
  final target = norm(child);
  if (target.contains('/../') || target.endsWith('/..')) return false;
  return target.startsWith(base) && target.length > base.length;
}
