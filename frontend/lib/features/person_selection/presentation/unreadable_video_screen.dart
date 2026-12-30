import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Step 5: which video could not be read, why, and what to do.
class UnreadableVideoScreen extends StatelessWidget {
  const UnreadableVideoScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.reason,
    required this.onReplaceVideo,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;
  final UnreadableReason reason;
  final VoidCallback onReplaceVideo;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      content: [
        const SizedBox(height: Space.xl),
        Icon(Icons.error_outline, size: 48, color: tokens.error),
        const SizedBox(height: Space.l),
        Text(
          switch (reason) {
            UnreadableReason.hdr => texts.unreadableHdr,
            UnreadableReason.other => texts.unreadableOther,
          },
          textAlign: TextAlign.center,
          style: text.bodyLarge,
        ),
      ],
      actions: [
        FilledButton(
          onPressed: onReplaceVideo,
          child: Text(texts.replaceVideo, textAlign: TextAlign.center),
        ),
      ],
    );
  }
}
