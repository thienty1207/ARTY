import 'dart:io' show File;

import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:video_player/video_player.dart';

/// What the preview needs from a player. The real one wraps `video_player`; the debug gallery
/// swaps in a drawn stand-in, so the same sheet is exercised in both.
abstract class ClipPlayer extends ChangeNotifier {
  Future<void> initialize();
  bool get ready;
  bool get failed;
  bool get playing;
  Duration get position;
  Duration get duration;

  /// Width over height of the picture as it is shown (rotation already applied).
  double get aspectRatio;
  Future<void> play();
  Future<void> pause();
  Future<void> seekTo(Duration position);
  Widget buildView(BuildContext context);
}

typedef ClipPlayerFactory = ClipPlayer Function(LocalMediaRef media);

final clipPlayerFactoryProvider = Provider<ClipPlayerFactory>(
  (ref) => VideoPlayerClipPlayer.new,
);

/// Plays one clip with `video_player`. Created only when the preview opens and disposed when it
/// closes, so at most one decoder is alive at a time.
class VideoPlayerClipPlayer extends ClipPlayer {
  VideoPlayerClipPlayer(this._media);

  final LocalMediaRef _media;
  VideoPlayerController? _controller;
  bool _failed = false;
  bool _disposed = false;

  @override
  Future<void> initialize() async {
    final controller = kIsWeb
        ? VideoPlayerController.networkUrl(Uri.parse(_media.path))
        : VideoPlayerController.file(File(_media.path));
    _controller = controller;
    controller.addListener(_forward);
    try {
      await controller.initialize();
    } on Object {
      _failed = true;
    }
    if (!_disposed) notifyListeners();
  }

  void _forward() {
    if (!_disposed) notifyListeners();
  }

  @override
  bool get ready => _controller?.value.isInitialized ?? false;
  @override
  bool get failed => _failed || (_controller?.value.hasError ?? false);
  @override
  bool get playing => _controller?.value.isPlaying ?? false;
  @override
  Duration get position => _controller?.value.position ?? Duration.zero;
  @override
  Duration get duration => _controller?.value.duration ?? Duration.zero;
  @override
  double get aspectRatio {
    final ratio = _controller?.value.aspectRatio ?? 0;
    return ratio > 0 ? ratio : 16 / 9;
  }

  @override
  Future<void> play() async => _controller?.play();
  @override
  Future<void> pause() async => _controller?.pause();
  @override
  Future<void> seekTo(Duration position) async => _controller?.seekTo(position);

  @override
  Widget buildView(BuildContext context) => VideoPlayer(_controller!);

  @override
  void dispose() {
    _disposed = true;
    _controller?.removeListener(_forward);
    _controller?.dispose();
    super.dispose();
  }
}
