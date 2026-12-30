import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// Step 3: how far each of the two videos has been measured, and a way to stop.
class MeasuringScreen extends StatelessWidget {
  const MeasuringScreen({
    super.key,
    required this.texts,
    required this.ownProgress,
    required this.referenceProgress,
    required this.onCancel,
    this.onBack,
  });

  final PersonSelectionTexts texts;

  /// Shares of the work done, 0 to 1.
  final double ownProgress;
  final double referenceProgress;
  final VoidCallback onCancel;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final percent = NumberFormat.percentPattern(texts.localeName);
    Widget progress(VideoRole role, double value) {
      final name = texts.videoName(role);
      final done = percent.format(value);
      return Padding(
        padding: const EdgeInsets.only(top: Space.xl),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // The bar says both to a screen reader.
            ExcludeSemantics(
              child: Wrap(
                alignment: WrapAlignment.spaceBetween,
                spacing: Space.m,
                children: [
                  Text(name, style: text.titleMedium),
                  Text(done, style: text.titleMedium),
                ],
              ),
            ),
            const SizedBox(height: Space.s),
            LinearProgressIndicator(
              value: value,
              minHeight: Space.s,
              borderRadius: BorderRadius.circular(Space.xs),
              semanticsLabel: name,
              semanticsValue: done,
            ),
          ],
        ),
      );
    }

    return PersonStepScaffold(
      onBack: onBack,
      content: [
        StepHeading(texts.measuringTitle),
        const SizedBox(height: Space.m),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.lock_outline, size: 20, color: tokens.textSecondary),
            const SizedBox(width: Space.s),
            Expanded(
              child: Text(
                texts.staysOnPhone,
                style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
              ),
            ),
          ],
        ),
        progress(VideoRole.personal, ownProgress),
        progress(VideoRole.reference, referenceProgress),
      ],
      actions: [OutlinedButton(onPressed: onCancel, child: Text(texts.cancel))],
    );
  }
}
