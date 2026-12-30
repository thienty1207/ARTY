import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/person_picture.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Step 1: choose the person to measure in one frame of one video.
class ChoosePersonScreen extends StatelessWidget {
  const ChoosePersonScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.frame,
    required this.aspectRatio,
    required this.people,
    required this.choice,
    required this.onChoose,
    required this.onTapNobody,
    required this.position,
    required this.duration,
    required this.onPositionChanged,
    required this.onConfirm,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;

  /// The picture of the video at [position].
  final Widget frame;
  final double aspectRatio;
  final List<FoundPerson> people;
  final PersonChoice choice;
  final ValueChanged<int> onChoose;
  final VoidCallback onTapNobody;
  final Duration position;
  final Duration duration;
  final ValueChanged<Duration> onPositionChanged;
  final VoidCallback onConfirm;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final chosen = choice.chosen;
    String time(Duration at) => texts.seconds(secondsNumber(texts, at));
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      picture: (maxHeight) => PersonPicture(
        frame: frame,
        aspectRatio: aspectRatio,
        maxHeight: maxHeight,
        people: people,
        chosen: chosen,
        chosenLabel: texts.chosenLabel(role),
        personName: texts.personName,
        onChoose: onChoose,
        onTapNobody: onTapNobody,
      ),
      content: [
        StepHeading(texts.chooseTitle(role)),
        Semantics(
          container: true,
          label: texts.moment,
          child: Slider(
            value: position.inMilliseconds.toDouble(),
            max: duration.inMilliseconds.toDouble(),
            semanticFormatterCallback: (value) =>
                time(Duration(milliseconds: value.round())),
            onChanged: (value) =>
                onPositionChanged(Duration(milliseconds: value.round())),
          ),
        ),
        Text(
          time(position),
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodySmall
              ?.copyWith(color: tokens.textSecondary),
        ),
      ],
      actions: [
        if (choice.missed)
          StepNote(
            texts.nobodyHint,
            icon: Icons.info_outline,
            iconColor: tokens.warning,
          )
        else if (chosen != null)
          StepNote(
            texts.chosenHint,
            icon: Icons.check_circle_outline,
            iconColor: tokens.success,
          ),
        FilledButton(
          onPressed: chosen == null ? null : onConfirm,
          child: Text(texts.follow, textAlign: TextAlign.center),
        ),
      ],
    );
  }
}
