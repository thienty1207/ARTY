import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:material_ui/material_ui.dart';

enum NoticeTone { error, warning, info }

/// A message with an icon, so meaning never rests on colour alone. Announced to screen readers
/// when it appears. The only decoration is a thin edge in the tone colour: no nested card.
class Notice extends StatelessWidget {
  const Notice({
    super.key,
    required this.text,
    required this.tone,
    this.title,
    this.caption,
    this.onDismiss,
    this.dismissLabel,
    this.actionLabel,
    this.onAction,
    this.secondaryLabel,
    this.onSecondary,
  });

  final String text;
  final String? title;
  final String? caption;
  final NoticeTone tone;
  final VoidCallback? onDismiss;
  final String? dismissLabel;
  final String? actionLabel;
  final VoidCallback? onAction;
  final String? secondaryLabel;
  final VoidCallback? onSecondary;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final color = switch (tone) {
      NoticeTone.error => tokens.error,
      NoticeTone.warning => tokens.warning,
      NoticeTone.info => tokens.accentText,
    };
    final icon = switch (tone) {
      NoticeTone.error => Icons.error_outline,
      NoticeTone.warning => Icons.warning_amber_outlined,
      NoticeTone.info => Icons.info_outline,
    };
    final style = Theme.of(context).textTheme;
    return Semantics(
      container: true,
      liveRegion: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(Space.m),
        decoration: BoxDecoration(
          color: tokens.surfaceElevated,
          border: Border.all(color: color),
          borderRadius: BorderRadius.circular(Radii.control),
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
                  if (title != null) Text(title!, style: style.titleSmall),
                  Text(text, style: style.bodyMedium),
                  if (onAction != null)
                    Wrap(
                      spacing: Space.s,
                      children: [
                        TextButton(
                          onPressed: onAction,
                          child: Text(actionLabel!),
                        ),
                        if (onSecondary != null)
                          TextButton(
                            onPressed: onSecondary,
                            child: Text(secondaryLabel!),
                          ),
                      ],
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

/// A spinner with words, announced politely. Used while a file is picked or read.
class BusyLine extends StatelessWidget {
  const BusyLine({super.key, required this.label, this.small = false});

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

/// What to say about a clip right now: icon, words and colour together (never colour alone).
typedef ClipStatus = ({String label, IconData icon, Color color});

/// Five states, never mixed: refused, being checked, something the user must do, ready with
/// suggestions (nothing blocks), and ready.
ClipStatus clipStatus(
  BuildContext context,
  VideoClip clip,
  VideoTexts texts, {
  required bool hasWarnings,
  bool analyzing = false,
  bool unresolved = false,
}) {
  final l10n = texts.l10n;
  final tokens = ArtyColors.of(context);
  if (clip.rejected) {
    return (
      label: l10n.viStatusRejected,
      icon: Icons.block,
      color: tokens.error,
    );
  }
  final a = clip.answers;
  final refusedAnswer =
      (a.singlePerson != null && a.singlePerson != Answer.yes) ||
      (a.fullBody != null && a.fullBody != Answer.yes);
  if (unresolved ||
      clip.roleUnconfirmed ||
      clip.rightsAcknowledgedAt == null ||
      refusedAnswer) {
    return (
      label: l10n.viStatusActionRequired,
      icon: Icons.error_outline,
      color: tokens.warning,
    );
  }
  if (analyzing) {
    return (
      label: l10n.viStatusProcessing,
      icon: Icons.hourglass_empty,
      color: tokens.textSecondary,
    );
  }
  if (!clip.answers.complete) {
    return (
      label: l10n.viStatusNeedsAnswers,
      icon: Icons.help_outline,
      color: tokens.textSecondary,
    );
  }
  if (hasWarnings) {
    return (
      label: l10n.viStatusSuggestions,
      icon: Icons.tips_and_updates_outlined,
      color: tokens.accentText,
    );
  }
  return (
    label: l10n.viStatusReadyClip,
    icon: Icons.check_circle_outline,
    color: tokens.accentText,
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
