import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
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
    required this.shown,
    required this.timeline,
    required this.selected,
    this.loading = false,
    this.readFailed = false,
    required this.aspectRatio,
    required this.choice,
    required this.onChoose,
    required this.onTapNobody,
    required this.onFrameChanged,
    required this.onConfirm,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;

  /// The frame on screen: picture, moment and people.
  final ShownFrame shown;

  /// The clip's real frames; not empty.
  final ClipTimeline timeline;

  /// The frame asked for, where the slider stands.
  final int selected;

  /// The frame asked for has not arrived: nothing can be confirmed.
  final bool loading;

  /// The last frame asked for could not be read; the one on screen is the one before.
  final bool readFailed;
  final double aspectRatio;
  final PersonChoice choice;

  /// A tap on a person, as an index in the people of [shown].
  final ValueChanged<int> onChoose;
  final VoidCallback onTapNobody;

  /// Another frame is asked for, as an index in [timeline].
  final ValueChanged<int> onFrameChanged;
  final VoidCallback onConfirm;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final chosen = choice.chosenIn(shown);
    // Nobody to tell apart: the step is a yes or a no.
    final alone = shown.people.length == 1;
    String time(FrameMoment at) =>
        texts.seconds(secondsNumber(texts, Duration(milliseconds: at.timeMs)));
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      picture: (maxHeight) => PersonPicture(
        frame: shown.picture,
        aspectRatio: aspectRatio,
        maxHeight: maxHeight,
        people: shown.people,
        chosen: chosen,
        chosenLabel: texts.chosenLabel(role),
        personName: texts.personName,
        onChoose: onChoose,
        onTapNobody: onTapNobody,
      ),
      content: [
        StepHeading(
          alone ? texts.confirmOneTitle(role) : texts.chooseTitle(role),
        ),
        Semantics(
          container: true,
          label: texts.moment,
          child: Slider(
            value: selected.toDouble(),
            max: (timeline.length - 1).toDouble(),
            semanticFormatterCallback: (value) =>
                time(timeline.moments[value.round()]),
            onChanged: (value) => onFrameChanged(value.round()),
          ),
        ),
        Text(
          time(shown.moment),
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodySmall
              ?.copyWith(color: tokens.textSecondary),
        ),
        if (readFailed)
          StepNote(
            texts.frameFailed,
            icon: Icons.error_outline,
            iconColor: ArtyColors.of(context).warning,
          ),
        if (choice.missed)
          StepNote(
            texts.nobodyHint,
            icon: Icons.info_outline,
            iconColor: tokens.warning,
          )
        else if (chosen != null)
          StepNote(
            alone ? texts.confirmOneHint : texts.chosenHint,
            icon: alone ? Icons.info_outline : Icons.check_circle_outline,
            iconColor: alone ? null : tokens.success,
          ),
      ],
      actions: [
        FilledButton(
          onPressed: chosen == null || loading ? null : onConfirm,
          child: Text(
            alone ? texts.followOne : texts.follow,
            textAlign: TextAlign.center,
          ),
        ),
      ],
    );
  }
}
