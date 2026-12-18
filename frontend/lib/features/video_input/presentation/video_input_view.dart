import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/presentation/clip_card.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// The whole Video Input page, drawn from a [VideoInputState]. It owns no session: the real
/// screen feeds it from the controller and the debug gallery feeds it synthetic states.
class VideoInputView extends StatelessWidget {
  const VideoInputView({
    super.key,
    required this.state,
    required this.limits,
    required this.actions,
  });

  final VideoInputState state;
  final VideoInputLimits limits;
  final VideoInputActions actions;

  /// Width from which the two clips sit side by side.
  static const double wideBreakpoint = 720;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final texts = VideoTexts(l10n, limits);
    final text = Theme.of(context).textTheme;
    final scheme = Theme.of(context).colorScheme;
    final consent = state.session.processingConsentAt != null;

    Widget card(VideoRole role) => ClipCard(
      role: role,
      slot: state.slot(role),
      limits: limits,
      texts: texts,
      actions: actions,
      consentGiven: consent,
    );

    return Scaffold(
      appBar: AppBar(title: Text(l10n.viTitle)),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(Space.l),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 960),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final wide = constraints.maxWidth >= wideBreakpoint;
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(l10n.viGuideTitle, style: text.titleMedium),
                      const SizedBox(height: Space.xs),
                      Text(
                        texts.guideBody(),
                        style: text.bodyMedium?.copyWith(
                          color: scheme.onSurfaceVariant,
                        ),
                      ),
                      const SizedBox(height: Space.l),
                      _SkillAndFoot(
                        state: state,
                        texts: texts,
                        actions: actions,
                      ),
                      const SizedBox(height: Space.l),
                      if (wide)
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(child: card(VideoRole.personal)),
                            const SizedBox(width: Space.l),
                            Expanded(child: card(VideoRole.reference)),
                          ],
                        )
                      else ...[
                        card(VideoRole.personal),
                        const SizedBox(height: Space.l),
                        card(VideoRole.reference),
                      ],
                      const SizedBox(height: Space.l),
                      SizedBox(
                        width: double.infinity,
                        child: Card(
                          child: Padding(
                            padding: const EdgeInsets.all(Space.l),
                            child: QualityQuestion(
                              label: l10n.viQAngle,
                              value: state.session.angleSimilar,
                              onChanged: actions.setAngle,
                              texts: texts,
                            ),
                          ),
                        ),
                      ),
                      ..._sessionFlags(state, texts),
                      const SizedBox(height: Space.l),
                      _Consent(
                        granted: consent,
                        onChanged: actions.setConsent,
                        texts: texts,
                      ),
                      const SizedBox(height: Space.l),
                      if (state.showBlockers && state.blockers.isNotEmpty)
                        _Blockers(blockers: state.blockers, texts: texts),
                      if (state.manifest?.status == ManifestStatus.ready)
                        _ReadyBanner(texts: texts),
                      const SizedBox(height: Space.m),
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: FilledButton(
                          onPressed: actions.prepare,
                          child: Text(l10n.viPrepare),
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
        ),
      ),
    );
  }

  List<Widget> _sessionFlags(VideoInputState state, VideoTexts texts) {
    final flags = state.session.sessionFlags();
    return [
      for (final flag in flags)
        Padding(
          padding: const EdgeInsets.only(top: Space.s),
          child: Builder(
            builder: (context) {
              final tokens = ArtyColors.of(context);
              return Semantics(
                container: true,
                liveRegion: true,
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      Icons.warning_amber_outlined,
                      size: 20,
                      color: tokens.warning,
                    ),
                    const SizedBox(width: Space.s),
                    Expanded(
                      child: Text(
                        texts.flag(flag.code) ?? '',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ),
                  ],
                ),
              );
            },
          ),
        ),
    ];
  }
}

class _SkillAndFoot extends StatelessWidget {
  const _SkillAndFoot({
    required this.state,
    required this.texts,
    required this.actions,
  });

  final VideoInputState state;
  final VideoTexts texts;
  final VideoInputActions actions;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    return Wrap(
      spacing: Space.xl,
      runSpacing: Space.m,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(l10n.viSkillLabel, style: text.labelLarge),
            const SizedBox(height: Space.xs),
            // The only skill in the PoC; shown as fact, not as a control that does nothing.
            Text(l10n.viSkillShooting, style: text.bodyLarge),
          ],
        ),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(l10n.viFootLabel, style: text.labelLarge),
            const SizedBox(height: Space.xs),
            Wrap(
              spacing: Space.s,
              runSpacing: Space.xs,
              children: [
                for (final foot in DominantFoot.values)
                  ConstrainedBox(
                    constraints: const BoxConstraints(minHeight: 48),
                    child: ChoiceChip(
                      label: Text(
                        foot == DominantFoot.left
                            ? l10n.viFootLeft
                            : l10n.viFootRight,
                      ),
                      selected: state.session.dominantFoot == foot,
                      onSelected: (_) => actions.setFoot(foot),
                    ),
                  ),
              ],
            ),
          ],
        ),
      ],
    );
  }
}

class _Consent extends StatelessWidget {
  const _Consent({
    required this.granted,
    required this.onChanged,
    required this.texts,
  });

  final bool granted;
  final ValueChanged<bool> onChanged;
  final VideoTexts texts;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final text = Theme.of(context).textTheme;
    return SizedBox(
      width: double.infinity,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(Space.l),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                header: true,
                child: Text(l10n.viConsentTitle, style: text.titleMedium),
              ),
              const SizedBox(height: Space.xs),
              Text(l10n.viConsentBody, style: text.bodyMedium),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                controlAffinity: ListTileControlAffinity.leading,
                value: granted,
                onChanged: (v) => onChanged(v ?? false),
                title: Text(l10n.viConsentCheckbox),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Blockers extends StatelessWidget {
  const _Blockers({required this.blockers, required this.texts});

  final List<ReadinessBlocker> blockers;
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
        margin: const EdgeInsets.only(bottom: Space.m),
        padding: const EdgeInsets.all(Space.m),
        decoration: BoxDecoration(
          border: Border.all(color: tokens.warning),
          borderRadius: BorderRadius.circular(12),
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
                    child: Text(
                      texts.l10n.viBlockersTitle,
                      style: text.titleSmall,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: Space.s),
            for (final b in blockers)
              Padding(
                padding: const EdgeInsets.only(bottom: Space.xs),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('•  '),
                    Expanded(
                      child: Text(texts.blocker(b), style: text.bodyMedium),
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

class _ReadyBanner extends StatelessWidget {
  const _ReadyBanner({required this.texts});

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
        padding: const EdgeInsets.all(Space.m),
        decoration: BoxDecoration(
          border: Border.all(color: tokens.accent),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.check_circle_outline, color: tokens.accent, size: 20),
            const SizedBox(width: Space.s),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(texts.l10n.viReadyTitle, style: text.titleSmall),
                  const SizedBox(height: Space.xs),
                  Text(texts.l10n.viReadyBody, style: text.bodyMedium),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
