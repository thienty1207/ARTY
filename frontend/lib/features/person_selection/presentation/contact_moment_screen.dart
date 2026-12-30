import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/person_picture.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Step 2: the frame where the foot meets the ball. "I can't tell" is a valid answer: it can be
/// carried on with, or taken back by the button or by moving to another frame.
class ContactMomentScreen extends StatelessWidget {
  const ContactMomentScreen({
    super.key,
    required this.texts,
    required this.role,
    required this.frame,
    required this.aspectRatio,
    required this.frameIndex,
    required this.frameCount,
    required this.framesPerSecond,
    required this.cantTell,
    required this.onFrameChanged,
    required this.onThisMoment,
    required this.onCantTell,
    required this.onContinue,
    required this.onPickAgain,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;

  /// The picture at [frameIndex].
  final Widget frame;
  final double aspectRatio;
  final int frameIndex;
  final int frameCount;
  final double framesPerSecond;

  /// The user has answered "I can't tell".
  final bool cantTell;
  final ValueChanged<int> onFrameChanged;
  final VoidCallback onThisMoment;
  final VoidCallback onCantTell;

  /// Carry on without a marked moment, after "I can't tell".
  final VoidCallback onContinue;

  /// "I can't tell" is taken back.
  final VoidCallback onPickAgain;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final last = frameCount - 1;
    void move(int index) {
      if (cantTell) onPickAgain();
      onFrameChanged(index);
    }

    // Two decimals: one frame is about three hundredths of a second.
    String time(int index) => texts.seconds(
      secondsNumber(
        texts,
        Duration(
          microseconds:
              (index * Duration.microsecondsPerSecond / framesPerSecond)
                  .round(),
        ),
        digits: 2,
      ),
    );
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      picture: (maxHeight) => FrameBox(
        aspectRatio: aspectRatio,
        maxHeight: maxHeight,
        child: frame,
      ),
      content: [
        StepHeading(texts.contactTitle),
        Semantics(
          container: true,
          label: texts.moment,
          child: Slider(
            value: frameIndex.toDouble(),
            max: last.toDouble(),
            semanticFormatterCallback: (value) => time(value.round()),
            onChanged: (value) => move(value.round()),
          ),
        ),
        Row(
          children: [
            IconButton.outlined(
              tooltip: texts.previousFrame,
              onPressed: frameIndex > 0 ? () => move(frameIndex - 1) : null,
              icon: const Icon(Icons.skip_previous),
            ),
            Expanded(
              child: Text(
                time(frameIndex),
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
            IconButton.outlined(
              tooltip: texts.nextFrame,
              onPressed: frameIndex < last ? () => move(frameIndex + 1) : null,
              icon: const Icon(Icons.skip_next),
            ),
          ],
        ),
      ],
      actions: [
        if (cantTell) StepNote(texts.cantTellNote, icon: Icons.info_outline),
        FilledButton(
          onPressed: cantTell ? onContinue : onThisMoment,
          child: Text(
            cantTell ? texts.carryOn : texts.thisMoment,
            textAlign: TextAlign.center,
          ),
        ),
        const SizedBox(height: Space.s),
        OutlinedButton(
          onPressed: cantTell ? onPickAgain : onCantTell,
          child: Text(
            cantTell ? texts.pickAgain : texts.cantTell,
            textAlign: TextAlign.center,
          ),
        ),
      ],
    );
  }
}
