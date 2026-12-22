import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/presentation/clip_thumbnail.dart';
import 'package:arty/features/video_input/presentation/rights_sheet.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/features/video_input/presentation/video_widgets.dart';
import 'package:material_ui/material_ui.dart';

/// Rights acknowledgement first, picker second. The picker never opens without it.
Future<void> chooseVideo(
  BuildContext context,
  VideoRole role,
  VideoInputActions actions,
) async {
  final ok = await showRightsSheet(context, role);
  if (ok) actions.pick(role);
}

/// What to say when the last attempt to choose a video for [role] gave nothing. With a clip
/// still in the slot (usable or refused) it says so and offers both ways out, because nothing is
/// judged until the user answers; an empty slot's message can simply be dismissed.
Widget? slotFailureNotice(
  BuildContext context,
  VideoRole role,
  SlotState slot,
  VideoTexts texts,
  VideoInputActions actions,
) {
  final reason = slot.failure;
  if (reason == null) return null;
  final l10n = texts.l10n;
  if (slot.clip == null) {
    return Notice(
      tone: NoticeTone.error,
      text: texts.rejection(reason),
      onDismiss: () => actions.dismissFailure(role),
      dismissLabel: l10n.viDismiss,
    );
  }
  return Notice(
    tone: NoticeTone.error,
    text: '${texts.rejection(reason)} ${l10n.viReplaceKeptOld}',
    // While another attempt is running there is nothing to decide yet.
    actionLabel: slot.changing ? null : l10n.viTryAgain,
    onAction: slot.changing ? null : () => chooseVideo(context, role, actions),
    secondaryLabel: l10n.viKeepCurrent,
    onSecondary: () => actions.dismissFailure(role),
  );
}

/// A pick handed back after ARTY was closed: the user says which video it is, then confirms
/// the rights for it. Nothing is assumed.
Widget recoveredNotice(
  BuildContext context,
  VideoRole role, {
  required bool otherSlotFree,
  required VideoTexts texts,
  required VideoInputActions actions,
}) {
  final l10n = texts.l10n;
  Future<void> confirm(VideoRole target) async {
    final ok = await showRightsSheet(context, target);
    if (ok) actions.confirmRecovered(role, target);
  }

  String label(VideoRole r) => r == VideoRole.personal
      ? l10n.viRecoveredPersonal
      : l10n.viRecoveredReference;
  final other = role == VideoRole.personal
      ? VideoRole.reference
      : VideoRole.personal;
  return Notice(
    tone: NoticeTone.warning,
    text: l10n.viRecoveredText,
    actionLabel: label(role),
    onAction: () => confirm(role),
    secondaryLabel: otherSlotFree ? label(other) : null,
    onSecondary: otherSlotFree ? () => confirm(other) : null,
  );
}

/// One large input zone: empty (a clear place to choose a video), busy, or holding a clip.
/// It owns no logic; every decision comes from the state and every action goes out through
/// [actions].
class VideoZone extends StatelessWidget {
  const VideoZone({
    super.key,
    required this.role,
    required this.slot,
    required this.limits,
    required this.texts,
    required this.actions,
    this.otherSlotFree = false,
  });

  /// Whether a recovered pick in this zone could also be moved to the other one.
  final bool otherSlotFree;

  final VideoRole role;
  final SlotState slot;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    final name = texts.roleName(role);
    final clip = slot.clip;
    final rejected = clip?.rejected ?? false;
    // The failure belongs to this zone and is shown under the zone's own title, never above it:
    // the card keeps starting with the name of the video, so two cards side by side stay easy to
    // tell apart and the title does not jump down when an error appears.
    final failure = slotFailureNotice(context, role, slot, texts, actions);
    return Semantics(
      container: true,
      label: name,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(Space.l),
        decoration: BoxDecoration(
          color: tokens.surface,
          borderRadius: BorderRadius.circular(Radii.card),
          border: Border.all(
            color: rejected ? tokens.error : tokens.borderStrong,
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (slot.activity != SlotActivity.idle) ...[
              Semantics(
                header: true,
                child: Text(name, style: text.titleMedium),
              ),
              const SizedBox(height: Space.m),
              if (failure != null) ...[
                failure,
                const SizedBox(height: Space.m),
              ],
              BusyLine(
                label: slot.activity == SlotActivity.picking
                    ? l10n.viPicking
                    : l10n.viReading,
              ),
            ] else if (clip == null)
              _Empty(
                role: role,
                texts: texts,
                actions: actions,
                name: name,
                failure: failure,
              )
            else
              _Filled(
                clip: clip,
                slot: slot,
                limits: limits,
                texts: texts,
                actions: actions,
                name: name,
                failure: failure,
                otherSlotFree: otherSlotFree,
              ),
          ],
        ),
      ),
    );
  }
}

class _Empty extends StatelessWidget {
  const _Empty({
    required this.role,
    required this.texts,
    required this.actions,
    required this.name,
    this.failure,
  });

  final VideoRole role;
  final VideoTexts texts;
  final VideoInputActions actions;
  final String name;

  /// The error of the last attempt, drawn between the hint and the button that retries it.
  final Widget? failure;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    final hint = role == VideoRole.personal
        ? l10n.viYourVideoHint
        : l10n.viReferenceHint;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(
                color: tokens.surfaceElevated,
                shape: BoxShape.circle,
              ),
              child: Icon(
                role == VideoRole.personal
                    ? Icons.person_outline
                    : Icons.sports_soccer_outlined,
                color: tokens.accentText,
              ),
            ),
            const SizedBox(width: Space.m),
            Expanded(
              child: Semantics(
                header: true,
                child: Text(name, style: text.titleMedium),
              ),
            ),
          ],
        ),
        const SizedBox(height: Space.s),
        Text(
          hint,
          style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
        ),
        const SizedBox(height: Space.m),
        if (failure != null) ...[failure!, const SizedBox(height: Space.m)],
        SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            onPressed: () => chooseVideo(context, role, actions),
            icon: const Icon(Icons.video_library_outlined),
            label: Text(l10n.viChoose),
          ),
        ),
      ],
    );
  }
}

class _Filled extends StatelessWidget {
  const _Filled({
    required this.clip,
    required this.slot,
    required this.limits,
    required this.texts,
    required this.actions,
    required this.name,
    required this.otherSlotFree,
    this.failure,
  });

  final bool otherSlotFree;
  final VideoClip clip;
  final SlotState slot;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;
  final String name;

  /// The error of the last attempt (a failed replacement), drawn under the clip summary.
  final Widget? failure;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final meta = clip.metadata;
    final duration = texts.duration(meta.durationMs);
    final hasWarnings = clip
        .flags(limits)
        .any((f) => texts.flag(f.code) != null);
    final status = clipStatus(
      context,
      clip,
      texts,
      hasWarnings: hasWarnings,
      analyzing: slot.analyzing,
      unresolved: slot.unresolvedReplacement,
    );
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
              maxHeight: 144,
              maxWidth: 108,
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
                    [
                      duration,
                      texts.size(meta.sizeBytes),
                      ?orientation,
                    ].join(' · '),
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
                          style: text.labelLarge?.copyWith(color: status.color),
                        ),
                      ),
                    ],
                  ),
                  if (slot.analyzing) ...[
                    const SizedBox(height: Space.xs),
                    BusyLine(label: l10n.viMeasuring, small: true),
                  ],
                ],
              ),
            ),
          ],
        ),
        if (failure != null) ...[const SizedBox(height: Space.m), failure!],
        if (clip.roleUnconfirmed) ...[
          const SizedBox(height: Space.m),
          recoveredNotice(
            context,
            clip.role,
            otherSlotFree: otherSlotFree,
            texts: texts,
            actions: actions,
          ),
        ],
        for (final reason in clip.validation.rejections) ...[
          const SizedBox(height: Space.m),
          Notice(
            tone: NoticeTone.error,
            text: texts.rejection(reason),
            actionLabel: l10n.viReplaceVideo,
            onAction: () => chooseVideo(context, clip.role, actions),
          ),
        ],
        const SizedBox(height: Space.s),
        Wrap(
          spacing: Space.s,
          children: [
            if (!clip.rejected)
              TextButton.icon(
                onPressed: () => chooseVideo(context, clip.role, actions),
                icon: const Icon(Icons.swap_horiz),
                label: Text(
                  l10n.viReplace,
                  semanticsLabel: l10n.viActionFor(l10n.viReplace, name),
                ),
              ),
            TextButton.icon(
              onPressed: () => actions.remove(clip.role),
              icon: const Icon(Icons.delete_outline),
              label: Text(
                l10n.viRemove,
                semanticsLabel: l10n.viActionFor(l10n.viRemove, name),
              ),
            ),
          ],
        ),
      ],
    );
  }
}
