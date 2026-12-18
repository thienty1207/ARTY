import 'dart:io' show File;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

/// The still frame of a clip. A real thumbnail is a JPEG that ARTY wrote in its own temporary
/// directory; where there is none (web, synthetic preview data, undecodable video) a drawn
/// stand-in with the clip's shape is shown, never a made-up frame.
class ClipThumbnail extends StatelessWidget {
  const ClipThumbnail({
    super.key,
    required this.thumbnail,
    required this.semanticLabel,
    this.maxHeight = 160,
    this.maxWidth = 200,
    this.fallbackAspect = 9 / 16,
    this.overlay,
  });

  final ThumbnailRef? thumbnail;
  final String semanticLabel;
  final double maxHeight;
  final double maxWidth;

  /// Drawn on top of the picture (a play badge, a duration), already described by [semanticLabel].
  final Widget? overlay;
  final double fallbackAspect;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final ref = thumbnail;
    final aspect = ref == null || ref.height == 0
        ? fallbackAspect
        : ref.width / ref.height;
    final path = ref?.filePath;
    final Widget content = (path != null && !kIsWeb)
        ? Image.file(
            File(path),
            fit: BoxFit.cover,
            // Decode small: this is a thumbnail, not the video.
            cacheHeight: 320,
            excludeFromSemantics: true,
            errorBuilder: (_, _, _) => _standIn(tokens),
          )
        : _standIn(tokens);
    return Semantics(
      image: true,
      label: semanticLabel,
      child: ExcludeSemantics(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: maxHeight, maxWidth: maxWidth),
          child: AspectRatio(
            aspectRatio: aspect,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: overlay == null
                  ? content
                  : Stack(fit: StackFit.expand, children: [content, overlay!]),
            ),
          ),
        ),
      ),
    );
  }

  Widget _standIn(ArtyColors tokens) => ColoredBox(
    color: tokens.surfaceElevated,
    child: Center(
      child: Icon(Icons.movie_outlined, color: tokens.textSecondary, size: 32),
    ),
  );
}
