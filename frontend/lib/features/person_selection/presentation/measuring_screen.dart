import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// What the measuring screen shows of one video.
class MeasuringClip {
  const MeasuringClip({
    this.phase = TrialPhase.ready,
    this.progress,
    this.still,
  });

  final TrialPhase phase;

  /// Frames done of the frames the file lists, once a first one is done.
  final (int, int)? progress;

  /// A picture of the chosen person, filling a box 3 wide and 4 high; null when there is none.
  final Widget? still;
}

/// Step 3: what happens to each of the two videos, and a way to stop.
class MeasuringScreen extends StatelessWidget {
  const MeasuringScreen({
    super.key,
    required this.texts,
    this.own,
    this.reference,
    required this.onCancel,
    this.onBack,
  });

  final PersonSelectionTexts texts;

  /// Null for a video that is not part of this run.
  final MeasuringClip? own;
  final MeasuringClip? reference;
  final VoidCallback onCancel;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final own = this.own;
    final reference = this.reference;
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
        if (own != null) ...[
          const SizedBox(height: Space.xl),
          _ClipCard(
            texts: texts,
            name: texts.videoName(VideoRole.personal),
            clip: own,
          ),
        ],
        if (reference != null) ...[
          const SizedBox(height: Space.l),
          _ClipCard(
            texts: texts,
            name: texts.videoName(VideoRole.reference),
            clip: reference,
          ),
        ],
      ],
      actions: [OutlinedButton(onPressed: onCancel, child: Text(texts.cancel))],
    );
  }
}

/// One video: who is followed in it, what happens now and how far it has come.
class _ClipCard extends StatelessWidget {
  const _ClipCard({
    required this.texts,
    required this.name,
    required this.clip,
  });

  final PersonSelectionTexts texts;
  final String name;
  final MeasuringClip clip;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final (phase, progress) = (clip.phase, clip.progress);
    final share = progress == null || progress.$2 <= 0
        ? null
        : (progress.$1 / progress.$2).clamp(0.0, 1.0);
    final (words, double? bar, icon, iconColor) = switch (phase) {
      TrialPhase.ready => (
        texts.measuringWaiting,
        0.0,
        Icons.schedule,
        tokens.textSecondary,
      ),
      // No share is shown that is not known: the bar only moves.
      TrialPhase.measuring => (
        texts.measuringFollowing,
        share,
        Icons.directions_run,
        tokens.textSecondary,
      ),
      TrialPhase.analysing => (
        texts.measuringAngles,
        null,
        Icons.straighten,
        tokens.textSecondary,
      ),
      TrialPhase.done => (
        texts.measuringDone,
        1.0,
        Icons.check_circle_outline,
        tokens.success,
      ),
      TrialPhase.lost ||
      TrialPhase.nobody ||
      TrialPhase.failed ||
      TrialPhase.cancelled => (
        texts.measuringStopped,
        share ?? 0.0,
        Icons.stop_circle_outlined,
        tokens.warning,
      ),
    };
    final frames = progress != null && phase == TrialPhase.measuring
        ? texts.measuringFrames(progress.$1, progress.$2)
        : null;

    // The height, not the room left: the column that holds this asks what it needs beforehand.
    final stillHeight = (MediaQuery.sizeOf(context).height * 0.18).clamp(
      96.0,
      176.0,
    );
    final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
    final stacked = scale > 1.3;
    final still = SizedBox(
      width: stillHeight * 3 / 4,
      height: stillHeight,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(Radii.control),
        child:
            clip.still ??
            ColoredBox(
              color: tokens.background,
              child: Icon(
                Icons.person_outline,
                size: math.min(48, stillHeight / 2),
                color: tokens.textSecondary,
              ),
            ),
      ),
    );
    final state = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(name, style: text.titleMedium),
        const SizedBox(height: Space.s),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: 20, color: iconColor),
            const SizedBox(width: Space.s),
            Expanded(child: Text(words, style: text.bodyMedium)),
          ],
        ),
        if (frames != null) ...[
          const SizedBox(height: Space.xs),
          Text(
            frames,
            style: text.bodySmall?.copyWith(color: tokens.textSecondary),
          ),
        ],
      ],
    );
    final indicator = LinearProgressIndicator(
      value: bar,
      minHeight: Space.s,
      borderRadius: BorderRadius.circular(Space.xs),
    );
    // One thing to a screen reader: read out again when what happens changes, not at every frame.
    return Semantics(
      container: true,
      liveRegion: true,
      label: '$name: $words',
      value: frames ?? '',
      child: ExcludeSemantics(
        child: Card(
          margin: EdgeInsets.zero,
          child: Padding(
            padding: const EdgeInsets.all(Space.m),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (stacked) ...[
                  Align(alignment: Alignment.centerLeft, child: still),
                  const SizedBox(height: Space.m),
                  state,
                ] else
                  Row(
                    children: [
                      still,
                      const SizedBox(width: Space.m),
                      Expanded(child: state),
                    ],
                  ),
                const SizedBox(height: Space.m),
                indicator,
              ],
            ),
          ),
        ),
      ),
    );
  }
}
