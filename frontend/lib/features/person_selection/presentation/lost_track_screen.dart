import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/person_picture.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Step 4, only when it happens: ARTY is no longer sure whom it follows in one of the two videos.
class LostTrackScreen extends StatelessWidget {
  const LostTrackScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.frame,
    required this.aspectRatio,
    required this.position,
    required this.reason,
    required this.measured,
    required this.total,
    required this.onChooseAgain,
    required this.onUseMeasured,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;

  /// The picture where the track was lost, at [position].
  final Widget frame;
  final double aspectRatio;
  final Duration position;
  final LostReason reason;

  /// How much of the video was measured, of its whole length.
  final Duration measured;
  final Duration total;
  final VoidCallback onChooseAgain;
  final VoidCallback onUseMeasured;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) => PersonStepScaffold(
    title: texts.videoName(role),
    onBack: onBack,
    picture: (maxHeight) =>
        FrameBox(aspectRatio: aspectRatio, maxHeight: maxHeight, child: frame),
    content: [
      StepHeading(texts.lostTitle(role, secondsNumber(texts, position))),
      StepNote(
        switch (reason) {
          LostReason.alike => texts.lostAlike(role),
          LostReason.hidden => texts.lostHidden(role),
        },
        icon: switch (reason) {
          LostReason.alike => Icons.people_outline,
          LostReason.hidden => Icons.visibility_off_outlined,
        },
        iconColor: ArtyColors.of(context).warning,
      ),
    ],
    actions: [
      FilledButton(
        onPressed: onChooseAgain,
        child: Text(texts.chooseAgain, textAlign: TextAlign.center),
      ),
      const SizedBox(height: Space.s),
      OutlinedButton(
        onPressed: onUseMeasured,
        child: Text(texts.useMeasured, textAlign: TextAlign.center),
      ),
      MeasuredPart(texts: texts, measured: measured, total: total),
    ],
  );
}
