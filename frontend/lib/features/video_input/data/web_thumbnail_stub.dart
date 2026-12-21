import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';

/// Outside the browser the platform probe makes the thumbnail; this one never does.
Future<ThumbnailRef?> captureWebThumbnail(
  String url, {
  CancelToken? cancel,
}) async => null;
