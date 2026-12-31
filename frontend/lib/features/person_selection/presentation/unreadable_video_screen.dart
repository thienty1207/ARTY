import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Step 5: which video cannot go on, why, and what can be done: only the actions that may help for
/// this [reason].
class UnreadableVideoScreen extends StatelessWidget {
  const UnreadableVideoScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.reason,
    required this.onReplaceVideo,
    required this.onRetry,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;
  final UnreadableReason reason;
  final VoidCallback onReplaceVideo;
  final VoidCallback onRetry;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      content: [
        StepMessage(
          icon: Icons.error_outline,
          iconColor: tokens.error,
          title: texts.unreadableTitle(reason),
          text: texts.unreadableText(reason),
        ),
      ],
      actions: [
        if (reason.canRetry)
          FilledButton(
            onPressed: onRetry,
            child: Text(texts.retry, textAlign: TextAlign.center),
          ),
        if (reason.canRetry && reason.canReplace)
          const SizedBox(height: Space.s),
        if (reason.canReplace)
          if (reason.canRetry)
            OutlinedButton(
              onPressed: onReplaceVideo,
              child: Text(texts.replaceVideo, textAlign: TextAlign.center),
            )
          else
            FilledButton(
              onPressed: onReplaceVideo,
              child: Text(texts.replaceVideo, textAlign: TextAlign.center),
            ),
      ],
    );
  }
}
