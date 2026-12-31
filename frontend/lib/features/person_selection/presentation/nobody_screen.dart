import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Only when it happens: the choice made at [position] met nobody, or more than one.
class NobodyScreen extends StatelessWidget {
  const NobodyScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.position,
    this.measured,
    this.total,
    required this.onChooseAgain,
    this.onUseMeasured,
    required this.onReplaceVideo,
    this.onBack,
  }) : assert((onUseMeasured == null) == (measured == null)),
       assert((measured == null) || total != null);

  final PersonSelectionTexts texts;
  final VideoRole role;

  /// The moment of the choice that could not be followed.
  final Duration position;

  /// What an earlier choice measured of the clip's [total]; null when nothing was.
  final Duration? measured;
  final Duration? total;
  final VoidCallback onChooseAgain;
  final VoidCallback? onUseMeasured;
  final VoidCallback onReplaceVideo;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final (onUseMeasured, measured, total) = (
      this.onUseMeasured,
      this.measured,
      this.total,
    );
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      content: [
        StepMessage(
          icon: Icons.person_search_outlined,
          iconColor: ArtyColors.of(context).warning,
          title: texts.nobodyTitle(secondsNumber(texts, position)),
          text: texts.nobodyAdvice,
        ),
      ],
      actions: [
        FilledButton(
          onPressed: onChooseAgain,
          child: Text(texts.chooseAgain, textAlign: TextAlign.center),
        ),
        if (onUseMeasured != null && measured != null && total != null) ...[
          const SizedBox(height: Space.s),
          OutlinedButton(
            onPressed: onUseMeasured,
            child: Text(texts.useMeasured, textAlign: TextAlign.center),
          ),
          MeasuredPart(texts: texts, measured: measured, total: total),
        ],
        const SizedBox(height: Space.xs),
        TextButton(
          onPressed: onReplaceVideo,
          child: Text(texts.replaceVideo, textAlign: TextAlign.center),
        ),
      ],
    );
  }
}
