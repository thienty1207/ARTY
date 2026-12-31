import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:material_ui/material_ui.dart';

/// The measuring was stopped because the app left the screen; the choices are kept.
class MeasuringStoppedScreen extends StatelessWidget {
  const MeasuringStoppedScreen({
    super.key,
    required this.texts,
    required this.onMeasureAgain,
    required this.onCancel,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VoidCallback onMeasureAgain;
  final VoidCallback onCancel;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) => PersonStepScaffold(
    onBack: onBack,
    content: [
      StepMessage(
        icon: Icons.pause_circle_outline,
        iconColor: ArtyColors.of(context).warning,
        title: texts.stoppedTitle,
        text: texts.stoppedText,
      ),
    ],
    actions: [
      FilledButton(
        onPressed: onMeasureAgain,
        child: Text(texts.measureAgain, textAlign: TextAlign.center),
      ),
      const SizedBox(height: Space.s),
      OutlinedButton(onPressed: onCancel, child: Text(texts.cancel)),
    ],
  );
}
