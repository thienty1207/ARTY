import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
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
    required this.shown,
    required this.timeline,
    required this.selected,
    this.loading = false,
    this.readFailed = false,
    required this.aspectRatio,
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

  /// The frame on screen: the time shown and the moment marked are its own.
  final ShownFrame shown;

  /// The clip's real frames; not empty.
  final ClipTimeline timeline;

  /// The frame asked for, where the slider stands.
  final int selected;

  /// The frame asked for has not arrived: nothing can be marked.
  final bool loading;

  /// The last frame asked for could not be read; the one on screen is the one before.
  final bool readFailed;
  final double aspectRatio;

  /// The user has answered "I can't tell".
  final bool cantTell;

  /// Another frame is asked for, as an index in [timeline].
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
    final last = timeline.length - 1;
    void move(int index) {
      if (cantTell) onPickAgain();
      onFrameChanged(index);
    }

    // Two decimals, as long as they tell every frame of this clip from the next one; with
    // frames closer than a hundredth of a second (above 100 a second), the milliseconds.
    final digits = (timeline.closestGapMs ?? 10) < 10 ? 3 : 2;
    String time(FrameMoment at) => texts.seconds(
      secondsNumber(texts, Duration(milliseconds: at.timeMs), digits: digits),
    );
    return PersonStepScaffold(
      title: texts.videoName(role),
      onBack: onBack,
      picture: (maxHeight) => FrameBox(
        aspectRatio: aspectRatio,
        maxHeight: maxHeight,
        child: shown.picture,
      ),
      content: [
        StepHeading(texts.contactTitle),
        Semantics(
          container: true,
          label: texts.moment,
          child: Slider(
            value: selected.toDouble(),
            max: last.toDouble(),
            semanticFormatterCallback: (value) =>
                time(timeline.moments[value.round()]),
            onChanged: (value) => move(value.round()),
          ),
        ),
        Row(
          children: [
            IconButton.outlined(
              tooltip: texts.previousFrame,
              onPressed: selected > 0 ? () => move(selected - 1) : null,
              icon: const Icon(Icons.skip_previous),
            ),
            Expanded(
              child: Text(
                time(shown.moment),
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
            IconButton.outlined(
              tooltip: texts.nextFrame,
              onPressed: selected < last ? () => move(selected + 1) : null,
              icon: const Icon(Icons.skip_next),
            ),
          ],
        ),
        if (readFailed)
          StepNote(
            texts.frameFailed,
            icon: Icons.error_outline,
            iconColor: ArtyColors.of(context).warning,
          ),
        StepNote(
          cantTell ? texts.cantTellNote : texts.contactRelies,
          icon: Icons.info_outline,
        ),
      ],
      actions: [
        FilledButton(
          onPressed: cantTell ? onContinue : (loading ? null : onThisMoment),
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
