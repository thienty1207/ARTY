import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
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
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// One of the two input slots: choose, show what was found, ask the guided questions.
class ClipCard extends StatelessWidget {
  const ClipCard({
    super.key,
    required this.role,
    required this.slot,
    required this.limits,
    required this.texts,
    required this.actions,
    required this.consentGiven,
  });

  final VideoRole role;
  final SlotState slot;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;
  final bool consentGiven;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    final scheme = Theme.of(context).colorScheme;
    final name = texts.roleName(role);
    final hint = role == VideoRole.personal
        ? l10n.viYourVideoHint
        : l10n.viReferenceHint;
    final clip = slot.clip;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(Space.l),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(header: true, child: Text(name, style: text.titleMedium)),
            const SizedBox(height: Space.xs),
            Text(
              hint,
              style: text.bodyMedium?.copyWith(color: scheme.onSurfaceVariant),
            ),
            const SizedBox(height: Space.m),
            if (slot.failure != null) ...[
              _Notice(
                icon: Icons.error_outline,
                text: texts.rejection(slot.failure!),
                tone: _Tone.error,
                onDismiss: () => actions.dismissFailure(role),
                dismissLabel: l10n.viDismiss,
              ),
              const SizedBox(height: Space.m),
            ],
            if (slot.activity != SlotActivity.idle)
              _Progress(
                label: slot.activity == SlotActivity.picking
                    ? l10n.viPicking
                    : l10n.viReading,
              )
            else if (clip == null)
              _chooseButton(context, l10n.viChoose)
            else
              _ClipDetails(
                clip: clip,
                slot: slot,
                limits: limits,
                texts: texts,
                actions: actions,
                name: name,
                onReplace: () => _choose(context),
              ),
          ],
        ),
      ),
    );
  }

  Widget _chooseButton(BuildContext context, String label) => Align(
    alignment: AlignmentDirectional.centerStart,
    child: FilledButton.icon(
      onPressed: () => _choose(context),
      icon: const Icon(Icons.video_library_outlined),
      label: Text(label),
    ),
  );

  Future<void> _choose(BuildContext context) async {
    final ok = await showRightsSheet(context, role);
    if (ok) actions.pick(role);
  }
}

class _ClipDetails extends StatelessWidget {
  const _ClipDetails({
    required this.clip,
    required this.slot,
    required this.limits,
    required this.texts,
    required this.actions,
    required this.name,
    required this.onReplace,
  });

  final VideoClip clip;
  final SlotState slot;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;
  final String name;
  final VoidCallback onReplace;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    final scheme = Theme.of(context).colorScheme;
    final meta = clip.metadata;
    final duration = texts.duration(meta.durationMs);
    final flags = clip.flags(limits).where((f) => texts.flag(f.code) != null);
    final warnings = flags.toList();
    final status = _status(context, l10n, warnings.isNotEmpty);
    final orientation = meta.displayWidth == null
        ? null
        : (meta.isPortrait ? l10n.viPortrait : l10n.viLandscape);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ClipThumbnail(
              thumbnail: clip.thumbnail,
              semanticLabel: l10n.viThumbnailLabel(name, duration),
              maxHeight: 120,
              fallbackAspect: meta.displayWidth == null
                  ? 9 / 16
                  : (meta.isPortrait ? 9 / 16 : 16 / 9),
            ),
            const SizedBox(width: Space.m),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    [
                      duration,
                      texts.size(meta.sizeBytes),
                      ?orientation,
                    ].join(' · '),
                    style: text.bodyLarge,
                  ),
                  const SizedBox(height: Space.xs),
                  Row(
                    children: [
                      Icon(status.icon, size: 18, color: status.color),
                      const SizedBox(width: Space.xs),
                      Flexible(
                        child: Text(
                          status.label,
                          style: text.labelLarge?.copyWith(color: status.color),
                        ),
                      ),
                    ],
                  ),
                  if (slot.analyzing) ...[
                    const SizedBox(height: Space.xs),
                    _Progress(label: l10n.viMeasuring, small: true),
                  ],
                ],
              ),
            ),
          ],
        ),
        const SizedBox(height: Space.m),
        for (final reason in clip.validation.rejections)
          Padding(
            padding: const EdgeInsets.only(bottom: Space.s),
            child: _Notice(
              icon: Icons.error_outline,
              text: texts.rejection(reason),
              tone: _Tone.error,
            ),
          ),
        if (!clip.rejected) ...[
          if (clip.rightsAcknowledgedAt == null)
            Padding(
              padding: const EdgeInsets.only(bottom: Space.s),
              child: _Notice(
                icon: Icons.gavel_outlined,
                text: l10n.viRightsMissing,
                tone: _Tone.warning,
                actionLabel: l10n.viRightsConfirmAction,
                onAction: () => _confirmRights(context),
              ),
            ),
          for (final flag in warnings)
            Padding(
              padding: const EdgeInsets.only(bottom: Space.s),
              child: _Notice(
                icon: Icons.warning_amber_outlined,
                text: texts.flag(flag.code)!,
                caption: texts.source(flag.source),
                tone: _Tone.warning,
              ),
            ),
          const SizedBox(height: Space.xs),
          Text(
            l10n.viQuestionsIntro,
            style: text.bodySmall?.copyWith(color: scheme.onSurfaceVariant),
          ),
          const SizedBox(height: Space.s),
          QualityQuestion(
            label: l10n.viQSinglePerson,
            value: clip.answers.singlePerson,
            onChanged: (a) =>
                actions.setAnswer(clip.role, Question.singlePerson, a),
            texts: texts,
          ),
          QualityQuestion(
            label: l10n.viQFullBody,
            value: clip.answers.fullBody,
            onChanged: (a) =>
                actions.setAnswer(clip.role, Question.fullBody, a),
            texts: texts,
          ),
          QualityQuestion(
            label: l10n.viQLighting,
            value: clip.answers.lighting,
            onChanged: (a) =>
                actions.setAnswer(clip.role, Question.lighting, a),
            texts: texts,
          ),
        ],
        const SizedBox(height: Space.s),
        Wrap(
          spacing: Space.s,
          runSpacing: Space.s,
          children: [
            if (clip.media != null && !clip.rejected)
              OutlinedButton.icon(
                onPressed: () =>
                    showClipPreview(context, clip: clip, title: name),
                icon: const Icon(Icons.play_circle_outline),
                label: Text(l10n.viPreview),
              ),
            OutlinedButton.icon(
              onPressed: onReplace,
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
    );
  }

  Future<void> _confirmRights(BuildContext context) async {
    final ok = await showRightsSheet(context, clip.role);
    if (ok) actions.acknowledgeRights(clip.role);
  }

  ({String label, IconData icon, Color color}) _status(
    BuildContext context,
    AppLocalizations l10n,
    bool hasWarnings,
  ) {
    final tokens = ArtyColors.of(context);
    if (clip.rejected) {
      return (
        label: l10n.viStatusRejected,
        icon: Icons.block,
        color: tokens.error,
      );
    }
    if (!clip.answers.complete || clip.rightsAcknowledgedAt == null) {
      return (
        label: l10n.viStatusNeedsAnswers,
        icon: Icons.help_outline,
        color: tokens.textSecondary,
      );
    }
    if (hasWarnings) {
      return (
        label: l10n.viStatusNeedsAttention,
        icon: Icons.warning_amber_outlined,
        color: tokens.warning,
      );
    }
    return (
      label: l10n.viStatusReadyClip,
      icon: Icons.check_circle_outline,
      color: tokens.accent,
    );
  }
}

enum _Tone { error, warning }

/// A message with an icon, so meaning never rests on colour alone. Announced to screen readers
/// when it appears.
class _Notice extends StatelessWidget {
  const _Notice({
    required this.icon,
    required this.text,
    required this.tone,
    this.caption,
    this.onDismiss,
    this.dismissLabel,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final String text;
  final String? caption;
  final _Tone tone;
  final VoidCallback? onDismiss;
  final String? dismissLabel;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final color = tone == _Tone.error ? tokens.error : tokens.warning;
    final style = Theme.of(context).textTheme;
    return Semantics(
      container: true,
      liveRegion: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(Space.m),
        decoration: BoxDecoration(
          border: Border.all(color: color),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: color, size: 20),
            const SizedBox(width: Space.s),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (caption != null)
                    Text(
                      caption!,
                      style: style.labelSmall?.copyWith(
                        color: tokens.textSecondary,
                      ),
                    ),
                  Text(text, style: style.bodyMedium),
                  if (onAction != null)
                    Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: TextButton(
                        onPressed: onAction,
                        child: Text(actionLabel!),
                      ),
                    ),
                ],
              ),
            ),
            if (onDismiss != null)
              IconButton(
                tooltip: dismissLabel,
                onPressed: onDismiss,
                icon: const Icon(Icons.close),
              ),
          ],
        ),
      ),
    );
  }
}

class _Progress extends StatelessWidget {
  const _Progress({required this.label, this.small = false});

  final String label;
  final bool small;

  @override
  Widget build(BuildContext context) => Semantics(
    liveRegion: true,
    label: label,
    child: ExcludeSemantics(
      child: Row(
        children: [
          SizedBox(
            width: small ? 14 : 20,
            height: small ? 14 : 20,
            child: const CircularProgressIndicator(strokeWidth: 2),
          ),
          const SizedBox(width: Space.s),
          Flexible(
            child: Text(
              label,
              style: small
                  ? Theme.of(context).textTheme.bodySmall
                  : Theme.of(context).textTheme.bodyMedium,
            ),
          ),
        ],
      ),
    ),
  );
}

/// One guided question with Yes / No / Not sure. "Not sure" is a real answer and is never
/// treated as yes.
class QualityQuestion extends StatelessWidget {
  const QualityQuestion({
    super.key,
    required this.label,
    required this.value,
    required this.onChanged,
    required this.texts,
  });

  final String label;
  final Answer? value;
  final ValueChanged<Answer> onChanged;
  final VideoTexts texts;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    String name(Answer a) => switch (a) {
      Answer.yes => l10n.viYes,
      Answer.no => l10n.viNo,
      Answer.unsure => l10n.viUnsure,
    };
    return Semantics(
      container: true,
      child: Padding(
        padding: const EdgeInsets.only(bottom: Space.m),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: Space.xs),
            Wrap(
              spacing: Space.s,
              runSpacing: Space.xs,
              children: [
                for (final a in Answer.values)
                  ConstrainedBox(
                    constraints: const BoxConstraints(minHeight: 48),
                    child: ChoiceChip(
                      label: Text(name(a)),
                      selected: value == a,
                      onSelected: (_) => onChanged(a),
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
