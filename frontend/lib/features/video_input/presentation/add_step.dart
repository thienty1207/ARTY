import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/features/video_input/presentation/video_widgets.dart';
import 'package:arty/features/video_input/presentation/video_zone.dart';
import 'package:material_ui/material_ui.dart';

/// Step 1: two large zones, the limits in one line and tips that open on demand.
class AddStep extends StatelessWidget {
  const AddStep({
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
    Widget zone(VideoRole role) => VideoZone(
      role: role,
      slot: state.slot(role),
      limits: limits,
      texts: texts,
      actions: actions,
      otherSlotFree:
          state
              .slot(
                role == VideoRole.personal
                    ? VideoRole.reference
                    : VideoRole.personal,
              )
              .clip ==
          null,
    );
    final rejected = state.manifest?.status == ManifestStatus.rejected;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text(l10n.viAddHeading, style: text.headlineSmall),
        ),
        const SizedBox(height: Space.xs),
        Text(
          l10n.viAddSub,
          style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
        ),
        const SizedBox(height: Space.l),
        if (rejected) ...[
          RejectedPanel(texts: texts, state: state, limits: limits),
          const SizedBox(height: Space.l),
        ],
        if (wide)
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: zone(VideoRole.personal)),
              const SizedBox(width: Space.l),
              Expanded(child: zone(VideoRole.reference)),
            ],
          )
        else ...[
          zone(VideoRole.personal),
          const SizedBox(height: Space.m),
          zone(VideoRole.reference),
        ],
        const SizedBox(height: Space.m),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.timer_outlined, size: 18, color: tokens.textSecondary),
            const SizedBox(width: Space.s),
            Expanded(
              child: Text(
                texts.limitsLine(),
                style: text.bodySmall?.copyWith(color: tokens.textSecondary),
              ),
            ),
          ],
        ),
        const SizedBox(height: Space.s),
        _Tips(texts: texts),
      ],
    );
  }
}

class _Tips extends StatelessWidget {
  const _Tips({required this.texts});

  final VideoTexts texts;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final tips = [l10n.viTip1, l10n.viTip2, l10n.viTip3, l10n.viTip4];
    return Theme(
      // The tile draws its own dividers; the flat look is ours.
      data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        tilePadding: EdgeInsets.zero,
        childrenPadding: EdgeInsets.zero,
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        leading: Icon(Icons.lightbulb_outline, color: tokens.accentText),
        title: Text(l10n.viTipsTitle, style: text.titleSmall),
        children: [
          for (final tip in tips)
            Padding(
              padding: const EdgeInsets.only(bottom: Space.s),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.check, size: 18, color: tokens.accentText),
                  const SizedBox(width: Space.s),
                  Expanded(child: Text(tip, style: text.bodyMedium)),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// A prepared pair that was refused. It names every clip that cannot be used and why, and is
/// never mistaken for "ready": the way forward is to replace the clip, not to continue.
class RejectedPanel extends StatelessWidget {
  const RejectedPanel({
    super.key,
    required this.texts,
    required this.state,
    required this.limits,
  });

  final VideoTexts texts;
  final VideoInputState state;
  final VideoInputLimits limits;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    // Which video, in one line. The reason and the way out are written once, on the video's own
    // zone right below, where the user fixes it: repeating them here would only add height.
    final which = [
      for (final role in VideoRole.values)
        if (state.slot(role).clip?.rejected ?? false) texts.roleName(role),
    ];
    return Notice(
      tone: NoticeTone.error,
      title: l10n.viRejectedTitle,
      text: [
        l10n.viRejectedBody,
        if (which.isNotEmpty) l10n.viRejectedWhich(which.join(', ')),
      ].join(' '),
    );
  }
}
