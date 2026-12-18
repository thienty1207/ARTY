import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart'
    show Question;
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/presentation/clip_preview_sheet.dart';
import 'package:arty/features/video_input/presentation/clip_thumbnail.dart';
import 'package:arty/features/video_input/presentation/rights_sheet.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/features/video_input/presentation/video_widgets.dart';
import 'package:arty/features/video_input/presentation/video_zone.dart';
import 'package:material_ui/material_ui.dart';

/// Step 2: watch each clip and answer its three questions. The questions open in a sheet, one
/// clip at a time, so the screen never turns into a wall of choices.
class ReviewStep extends StatelessWidget {
  const ReviewStep({
    super.key,
    required this.state,
    required this.limits,
    required this.texts,
    required this.actions,
    required this.wide,
  });

  final VideoInputState state;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;
  final bool wide;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    Widget tile(VideoRole role) {
      final clip = state.slot(role).clip;
      return clip == null
          ? const SizedBox.shrink()
          : _ReviewTile(
              clip: clip,
              analyzing: state.slot(role).analyzing,
              limits: limits,
              texts: texts,
              actions: actions,
            );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text(l10n.viReviewHeading, style: text.headlineSmall),
        ),
        const SizedBox(height: Space.xs),
        Text(
          l10n.viReviewSub,
          style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
        ),
        const SizedBox(height: Space.l),
        if (wide)
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: tile(VideoRole.personal)),
              const SizedBox(width: Space.l),
              Expanded(child: tile(VideoRole.reference)),
            ],
          )
        else ...[
          tile(VideoRole.personal),
          const SizedBox(height: Space.m),
          tile(VideoRole.reference),
        ],
      ],
    );
  }
}

class _ReviewTile extends StatelessWidget {
  const _ReviewTile({
    required this.clip,
    required this.analyzing,
    required this.limits,
    required this.texts,
    required this.actions,
  });

  final VideoClip clip;
  final bool analyzing;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final name = texts.roleName(clip.role);
    final meta = clip.metadata;
    final duration = texts.duration(meta.durationMs);
    final warnings = clip
        .flags(limits)
        .where((f) => texts.flag(f.code) != null)
        .toList();
    final answered = [
      clip.answers.singlePerson,
      clip.answers.fullBody,
      clip.answers.lighting,
    ].where((a) => a != null).length;
    final done = clip.answers.complete;
    final status = clipStatus(
      context,
      clip,
      texts,
      hasWarnings: warnings.isNotEmpty,
    );
    final orientation = meta.displayWidth == null
        ? null
        : (meta.isPortrait ? l10n.viPortrait : l10n.viLandscape);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(Space.l),
      decoration: BoxDecoration(
        color: tokens.surface,
        borderRadius: BorderRadius.circular(Radii.card),
        border: Border.all(color: tokens.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ClipThumbnail(
                thumbnail: clip.thumbnail,
                semanticLabel: l10n.viThumbnailLabel(name, duration),
                maxHeight: 132,
                maxWidth: 104,
                fallbackAspect: meta.displayWidth == null
                    ? 9 / 16
                    : (meta.isPortrait ? 9 / 16 : 16 / 9),
              ),
              const SizedBox(width: Space.m),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Semantics(
                      header: true,
                      child: Text(name, style: text.titleMedium),
                    ),
                    const SizedBox(height: Space.xs),
                    Text(
                      [duration, ?orientation].join(' · '),
                      style: text.bodyMedium?.copyWith(
                        color: tokens.textSecondary,
                      ),
                    ),
                    const SizedBox(height: Space.s),
                    Row(
                      children: [
                        Icon(status.icon, size: 18, color: status.color),
                        const SizedBox(width: Space.xs),
                        Flexible(
                          child: Text(
                            status.label,
                            style: text.labelLarge?.copyWith(
                              color: status.color,
                            ),
                          ),
                        ),
                      ],
                    ),
                    if (analyzing) ...[
                      const SizedBox(height: Space.xs),
                      BusyLine(label: l10n.viMeasuring, small: true),
                    ],
                    if (clip.media != null && !clip.rejected) ...[
                      const SizedBox(height: Space.s),
                      OutlinedButton.icon(
                        onPressed: () =>
                            showClipPreview(context, clip: clip, title: name),
                        icon: const Icon(Icons.play_circle_outline),
                        label: Text(l10n.viPreview),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ),
          if (clip.rightsAcknowledgedAt == null) ...[
            const SizedBox(height: Space.m),
            Notice(
              tone: NoticeTone.warning,
              text: l10n.viRightsMissing,
              actionLabel: l10n.viRightsConfirmAction,
              onAction: () async {
                final ok = await showRightsSheet(context, clip.role);
                if (ok) actions.acknowledgeRights(clip.role);
              },
            ),
          ],
          for (final flag in warnings) ...[
            const SizedBox(height: Space.m),
            Notice(
              tone: NoticeTone.warning,
              text: texts.flag(flag.code)!,
              caption: texts.source(flag.source),
            ),
          ],
          const SizedBox(height: Space.m),
          Wrap(
            spacing: Space.m,
            runSpacing: Space.xs,
            crossAxisAlignment: WrapCrossAlignment.center,
            alignment: WrapAlignment.spaceBetween,
            children: [
              Text(
                done
                    ? l10n.viStatusChecked
                    : l10n.viQuestionsProgress(answered, 3),
                style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
              ),
              OutlinedButton(
                onPressed: () => showQuestionsSheet(
                  context,
                  clip: clip,
                  texts: texts,
                  actions: actions,
                ),
                child: Text(done ? l10n.viEditAnswers : l10n.viAnswerQuestions),
              ),
            ],
          ),
          const SizedBox(height: Space.xs),
          Wrap(
            spacing: Space.s,
            children: [
              TextButton.icon(
                onPressed: () => chooseVideo(context, clip.role, actions),
                icon: const Icon(Icons.swap_horiz),
                label: Text(l10n.viReplace),
              ),
              TextButton.icon(
                onPressed: () => actions.remove(clip.role),
                icon: const Icon(Icons.delete_outline),
                label: Text(l10n.viRemove),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// The three quality questions for one clip, in a bottom sheet. The sheet keeps its own copy of
/// the answers so the selection shows at once; every tap also goes out through [actions].
Future<void> showQuestionsSheet(
  BuildContext context, {
  required VideoClip clip,
  required VideoTexts texts,
  required VideoInputActions actions,
}) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  builder: (context) =>
      _QuestionsSheet(clip: clip, texts: texts, actions: actions),
);

class _QuestionsSheet extends StatefulWidget {
  const _QuestionsSheet({
    required this.clip,
    required this.texts,
    required this.actions,
  });

  final VideoClip clip;
  final VideoTexts texts;
  final VideoInputActions actions;

  @override
  State<_QuestionsSheet> createState() => _QuestionsSheetState();
}

class _QuestionsSheetState extends State<_QuestionsSheet> {
  late QualityAnswers _answers = widget.clip.answers;

  void _set(Question question, Answer answer) {
    widget.actions.setAnswer(widget.clip.role, question, answer);
    setState(() {
      _answers = switch (question) {
        Question.singlePerson => _answers.copyWith(singlePerson: answer),
        Question.fullBody => _answers.copyWith(fullBody: answer),
        Question.lighting => _answers.copyWith(lighting: answer),
      };
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(Space.l, 0, Space.l, Space.l),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(
              header: true,
              child: Text(
                l10n.viQuestionsTitle(widget.texts.roleName(widget.clip.role)),
                style: text.titleLarge,
              ),
            ),
            const SizedBox(height: Space.xs),
            Text(
              l10n.viQuestionsIntro,
              style: text.bodySmall?.copyWith(color: tokens.textSecondary),
            ),
            const SizedBox(height: Space.l),
            QualityQuestion(
              label: l10n.viQSinglePerson,
              value: _answers.singlePerson,
              onChanged: (a) => _set(Question.singlePerson, a),
              texts: widget.texts,
            ),
            QualityQuestion(
              label: l10n.viQFullBody,
              value: _answers.fullBody,
              onChanged: (a) => _set(Question.fullBody, a),
              texts: widget.texts,
            ),
            QualityQuestion(
              label: l10n.viQLighting,
              value: _answers.lighting,
              onChanged: (a) => _set(Question.lighting, a),
              texts: widget.texts,
            ),
            const SizedBox(height: Space.s),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: () => Navigator.of(context).pop(),
                child: Text(l10n.viDone),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
