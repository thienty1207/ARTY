import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/presentation/clip_player.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// Opens the clip in a sheet so the user can watch it before answering the questions. The
/// decoder exists only while the sheet is open.
Future<void> showClipPreview(
  BuildContext context, {
  required VideoClip clip,
  required String title,
}) {
  final media = clip.media;
  // Nothing to play, or a second activation while the first sheet is already on its way.
  if (media == null || !(ModalRoute.of(context)?.isCurrent ?? true)) {
    return Future.value();
  }
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => _PreviewSheet(media: media, title: title),
  );
}

class _PreviewSheet extends ConsumerStatefulWidget {
  const _PreviewSheet({required this.media, required this.title});

  final LocalMediaRef media;
  final String title;

  @override
  ConsumerState<_PreviewSheet> createState() => _PreviewSheetState();
}

class _PreviewSheetState extends ConsumerState<_PreviewSheet>
    with WidgetsBindingObserver {
  late final ClipPlayer _player;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _player = ref.read(clipPlayerFactoryProvider)(widget.media);
    _player.addListener(_changed);
    _player.initialize();
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Never keep decoding while the app is not in front.
    if (state != AppLifecycleState.resumed) _player.pause();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _player.removeListener(_changed);
    _player.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final height = MediaQuery.sizeOf(context).height * 0.5;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(Space.l, 0, Space.l, Space.l),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(
              header: true,
              child: Text(
                l10n.viPreviewTitle(widget.title),
                style: text.titleMedium,
              ),
            ),
            const SizedBox(height: Space.m),
            ConstrainedBox(
              constraints: BoxConstraints(maxHeight: height),
              child: Center(child: _view(l10n, text)),
            ),
            const SizedBox(height: Space.m),
            Row(
              children: [
                IconButton.filled(
                  tooltip: _player.playing ? l10n.viPause : l10n.viPlay,
                  onPressed: _player.ready
                      ? () => _player.playing ? _player.pause() : _player.play()
                      : null,
                  icon: Icon(_player.playing ? Icons.pause : Icons.play_arrow),
                ),
                const Spacer(),
                TextButton(
                  // Once only: a second `pop` would close the screen under the sheet.
                  onPressed: () {
                    if (ModalRoute.of(context)?.isCurrent ?? false) {
                      Navigator.of(context).pop();
                    }
                  },
                  child: Text(l10n.viClose),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _view(AppLocalizations l10n, TextTheme text) {
    if (_player.failed) {
      return Padding(
        padding: const EdgeInsets.all(Space.l),
        child: Semantics(
          liveRegion: true,
          child: Text(l10n.viPreviewError, style: text.bodyMedium),
        ),
      );
    }
    if (!_player.ready) {
      return Padding(
        padding: const EdgeInsets.all(Space.xl),
        child: Semantics(
          label: l10n.viPreviewLoading,
          child: const CircularProgressIndicator(),
        ),
      );
    }
    return AspectRatio(
      aspectRatio: _player.aspectRatio,
      child: _player.buildView(context),
    );
  }
}
