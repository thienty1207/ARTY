import 'package:arty/core/pose_trial.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/presentation/trial_flow_screen.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/presentation/clip_thumbnail.dart';
import 'package:arty/features/video_input/presentation/quality_notices.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/features/video_input/presentation/video_widgets.dart';
import 'package:material_ui/material_ui.dart';

/// Where the fix for a blocker lives, so a missing item can send the user straight there.
enum FlowStep { add, review, confirm }

FlowStep stepForIssue(ReadinessIssue issue) => switch (issue) {
  ReadinessIssue.clipMissing || ReadinessIssue.clipRejected => FlowStep.add,
  ReadinessIssue.rightsMissing ||
  ReadinessIssue.roleUnconfirmed ||
  ReadinessIssue.replacementUnresolved ||
  ReadinessIssue.qualityAnswersMissing ||
  ReadinessIssue.singlePersonNotConfirmed ||
  ReadinessIssue.fullBodyNotConfirmed => FlowStep.review,
  _ => FlowStep.confirm,
};

/// Step 3: the summary, the last two facts (foot, angle), the quality result, the consent and a
/// plain list of anything still missing. Ready and rejected are shown for what they are.
class ConfirmStep extends StatelessWidget {
  const ConfirmStep({
    super.key,
    required this.state,
    required this.limits,
    required this.texts,
    required this.actions,
    required this.onGoTo,
    this.readyKey,
    this.missingKey,
  });

  final VideoInputState state;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;
  final ValueChanged<FlowStep> onGoTo;

  /// Let the page bring the result of "Prepare" into view (see `VideoInputView`).
  final GlobalKey? readyKey;
  final GlobalKey? missingKey;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final consent = state.session.processingConsentAt != null;
    // Statements keep the video they came from; only equal statements of both clips are merged.
    List<QualityFlag> shown(VideoRole role) =>
        state
            .slot(role)
            .clip
            ?.flags(limits)
            .where((f) => texts.flag(f.code) != null)
            .toList() ??
        const [];
    final notices = groupQualityFlags(
      personal: shown(VideoRole.personal),
      reference: shown(VideoRole.reference),
      session: state.session.sessionFlags().where(
        (f) => texts.flag(f.code) != null,
      ),
    );
    final missing = state.blockers
        .where((b) => b.issue != ReadinessIssue.checksRunning)
        .toList();
    final ready = state.manifest?.status == ManifestStatus.ready;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          header: true,
          child: Text(l10n.viConfirmHeading, style: text.headlineSmall),
        ),
        const SizedBox(height: Space.xs),
        Text(
          l10n.viConfirmSub,
          style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
        ),
        const SizedBox(height: Space.l),
        if (ready) ...[
          _ReadyPanel(key: readyKey, texts: texts),
          const SizedBox(height: Space.l),
        ],
        _Section(
          title: l10n.viSummaryTitle,
          child: Column(
            children: [
              for (final role in VideoRole.values)
                _SummaryRow(
                  role: role,
                  slot: state.slot(role),
                  limits: limits,
                  texts: texts,
                  onEdit: () => onGoTo(FlowStep.review),
                ),
            ],
          ),
        ),
        const SizedBox(height: Space.m),
        _Section(
          title: l10n.viFootLabel,
          child: SegmentedButton<DominantFoot>(
            emptySelectionAllowed: true,
            showSelectedIcon: false,
            segments: [
              ButtonSegment(
                value: DominantFoot.left,
                label: Text(l10n.viFootLeft),
              ),
              ButtonSegment(
                value: DominantFoot.right,
                label: Text(l10n.viFootRight),
              ),
            ],
            selected: {?state.session.dominantFoot},
            onSelectionChanged: (s) {
              if (s.isNotEmpty) actions.setFoot(s.first);
            },
          ),
        ),
        const SizedBox(height: Space.m),
        _Section(
          title: l10n.viQAngle,
          child: Wrap(
            spacing: Space.s,
            runSpacing: Space.xs,
            children: [
              for (final a in Answer.values)
                ConstrainedBox(
                  constraints: const BoxConstraints(minHeight: 48),
                  child: ChoiceChip(
                    label: Text(switch (a) {
                      Answer.yes => l10n.viYes,
                      Answer.no => l10n.viNo,
                      Answer.unsure => l10n.viUnsure,
                    }),
                    selected: state.session.angleSimilar == a,
                    onSelected: (_) => actions.setAngle(a),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: Space.m),
        _Section(
          title: l10n.viQualityTitle,
          child: notices.isEmpty
              ? Row(
                  children: [
                    Icon(
                      Icons.check_circle_outline,
                      size: 20,
                      color: tokens.accentText,
                    ),
                    const SizedBox(width: Space.s),
                    Expanded(
                      child: Text(l10n.viQualityNone, style: text.bodyMedium),
                    ),
                  ],
                )
              : Column(
                  spacing: Space.s,
                  children: [
                    for (final n in notices)
                      Notice(
                        tone: NoticeTone.warning,
                        title: texts.scope(n.scope),
                        text: texts.flag(
                          n.flag.code,
                          clips: n.scope == QualityScope.both ? 2 : 1,
                        )!,
                        caption: texts.source(n.flag.source),
                      ),
                  ],
                ),
        ),
        const SizedBox(height: Space.m),
        _Section(
          title: l10n.viConsentTitle,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                l10n.viConsentBody,
                style: text.bodySmall?.copyWith(color: tokens.textSecondary),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: consent,
                onChanged: actions.setConsent,
                title: Text(l10n.viConsentCheckbox, style: text.bodyMedium),
              ),
            ],
          ),
        ),
        if (missing.isNotEmpty) ...[
          const SizedBox(height: Space.m),
          _Missing(
            key: missingKey,
            missing: missing,
            texts: texts,
            emphasised: state.showBlockers,
            onFix: (b) => onGoTo(stepForIssue(b.issue)),
          ),
        ],
      ],
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    // A Material, not a coloured box: list tiles inside paint their ink on the nearest Material.
    return Material(
      color: tokens.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(Radii.card),
        side: BorderSide(color: tokens.border),
      ),
      child: Padding(
        padding: const EdgeInsets.all(Space.l),
        child: SizedBox(
          width: double.infinity,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                header: true,
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.titleSmall,
                ),
              ),
              const SizedBox(height: Space.s),
              child,
            ],
          ),
        ),
      ),
    );
  }
}

class _SummaryRow extends StatelessWidget {
  const _SummaryRow({
    required this.role,
    required this.slot,
    required this.limits,
    required this.texts,
    required this.onEdit,
  });

  final VideoRole role;
  final SlotState slot;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    final tokens = ArtyColors.of(context);
    final clip = slot.clip;
    final name = texts.roleName(role);
    if (clip == null) {
      return Padding(
        padding: const EdgeInsets.only(bottom: Space.s),
        child: Text(
          l10n.viBlockerClipMissing(name),
          style: text.bodyMedium?.copyWith(color: tokens.error),
        ),
      );
    }
    final duration = texts.duration(clip.metadata.durationMs);
    final status = clipStatus(
      context,
      clip,
      texts,
      hasWarnings: clip.flags(limits).any((f) => texts.flag(f.code) != null),
      analyzing: slot.analyzing,
      unresolved: slot.unresolvedReplacement,
    );
    return Padding(
      padding: const EdgeInsets.only(bottom: Space.s),
      child: Row(
        children: [
          ClipThumbnail(
            thumbnail: clip.thumbnail,
            semanticLabel: l10n.viThumbnailLabel(name, duration),
            maxHeight: 56,
            maxWidth: 44,
            fallbackAspect: clip.metadata.isPortrait ? 9 / 16 : 16 / 9,
          ),
          const SizedBox(width: Space.m),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(name, style: text.titleSmall),
                Text(
                  duration,
                  style: text.bodySmall?.copyWith(color: tokens.textSecondary),
                ),
                Row(
                  children: [
                    Icon(status.icon, size: 16, color: status.color),
                    const SizedBox(width: Space.xs),
                    Flexible(
                      child: Text(
                        status.label,
                        style: text.labelMedium?.copyWith(color: status.color),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          TextButton(
            onPressed: onEdit,
            child: Text(
              l10n.viEdit,
              semanticsLabel: l10n.viActionFor(l10n.viEdit, name),
            ),
          ),
        ],
      ),
    );
  }
}

class _Missing extends StatelessWidget {
  const _Missing({
    super.key,
    required this.missing,
    required this.texts,
    required this.emphasised,
    required this.onFix,
  });

  final List<ReadinessBlocker> missing;
  final VideoTexts texts;
  final bool emphasised;
  final ValueChanged<ReadinessBlocker> onFix;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    return Semantics(
      container: true,
      // Read out as the answer to "Prepare", not on every change while the user works.
      liveRegion: emphasised,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(Space.l),
        decoration: BoxDecoration(
          color: tokens.surfaceElevated,
          borderRadius: BorderRadius.circular(Radii.card),
          border: Border.all(
            color: emphasised ? tokens.warning : tokens.border,
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.info_outline, color: tokens.warning, size: 20),
                const SizedBox(width: Space.s),
                Flexible(
                  child: Semantics(
                    header: true,
                    child: Text(l10n.viBlockersTitle, style: text.titleSmall),
                  ),
                ),
              ],
            ),
            const SizedBox(height: Space.s),
            for (final b in missing)
              Padding(
                padding: const EdgeInsets.only(bottom: Space.xs),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    Expanded(
                      child: Text(texts.blocker(b), style: text.bodyMedium),
                    ),
                    if (stepForIssue(b.issue) != FlowStep.confirm)
                      TextButton(
                        onPressed: () => onFix(b),
                        child: Text(
                          l10n.viFix,
                          semanticsLabel: l10n.viActionFor(
                            l10n.viFix,
                            texts.blocker(b),
                          ),
                        ),
                      ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _ReadyPanel extends StatelessWidget {
  const _ReadyPanel({super.key, required this.texts});

  final VideoTexts texts;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    return Semantics(
      container: true,
      liveRegion: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(Space.l),
        decoration: BoxDecoration(
          color: tokens.surfaceElevated,
          border: Border.all(color: tokens.success),
          borderRadius: BorderRadius.circular(Radii.card),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.check_circle_outline, color: tokens.success, size: 22),
            const SizedBox(width: Space.m),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(texts.l10n.viReadyTitle, style: text.titleMedium),
                  const SizedBox(height: Space.xs),
                  // The trial says something else here, and offers its way in below.
                  // Neither does anything unless it is on, and a release has neither.
                  if (kTrialCanExist)
                    TrialReadyBody(otherwise: texts.l10n.viReadyBody)
                  else
                    Text(texts.l10n.viReadyBody, style: text.bodyMedium),
                  if (kTrialCanExist) const TrialEntry(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
