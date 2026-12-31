import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Before the first frame of a video is there: no percentage, since none is known.
class OpeningVideoScreen extends StatelessWidget {
  const OpeningVideoScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.onCancel,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;
  final VoidCallback onCancel;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) => PersonStepScaffold(
    title: texts.videoName(role),
    onBack: onBack,
    content: [
      const SizedBox(height: Space.xl),
      Semantics(
        liveRegion: true,
        child: Text(
          texts.opening,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodyLarge,
        ),
      ),
      const SizedBox(height: Space.l),
      LinearProgressIndicator(
        minHeight: Space.s,
        borderRadius: BorderRadius.circular(Space.xs),
        semanticsLabel: texts.opening,
      ),
    ],
    actions: [OutlinedButton(onPressed: onCancel, child: Text(texts.cancel))],
  );
}
