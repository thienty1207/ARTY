import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart'
    show Question;
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/presentation/clip_preview_sheet.dart';
import 'package:arty/features/video_input/presentation/clip_thumbnail.dart';
import 'package:arty/features/video_input/presentation/rights_sheet.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/features/video_input/presentation/video_widgets.dart';
import 'package:arty/features/video_input/presentation/video_zone.dart';
import 'package:material_ui/material_ui.dart';

/// Step 2: watch each clip and answer its three questions, right on the page.
///
/// Exactly one clip's questions are open at a time. By default that is the first clip that
/// still has unanswered ones; when it is complete the next clip's questions open by themselves
/// and the finished one folds into a one-line summary. Opening another clip by hand folds the
/// open one, and it stays open while its answers are edited. Every tap is saved at once, so
/// there is no "Done" to press and nothing is lost by leaving, rotating or changing theme or
/// language: the answers live in the session, not here.
class ReviewStep extends StatefulWidget {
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
  State<ReviewStep> createState() => _ReviewStepState();
}

class _ReviewStepState extends State<ReviewStep> {
  /// The clip the user opened by hand, by id: a clip that replaces another is a new clip and
  /// starts folded or auto-open. `null` = follow the first unanswered clip.
  String? _openedId;

  /// Scroll anchors of the two tiles, so that a tile opened by hand stays in view.
  final Map<VideoRole, GlobalKey> _tileKeys = {
    for (final role in VideoRole.values) role: GlobalKey(),
  };

  VideoClip? _clipWithId(VideoInputState state, String? id) {
    for (final role in VideoRole.values) {
      final clip = state.slot(role).clip;
      if (clip != null && !clip.rejected && clip.id == id) return clip;
    }
    return null;
  }

  /// The first clip with an unanswered question.
  VideoClip? _firstUnanswered() {
    for (final role in VideoRole.values) {
      final clip = widget.state.slot(role).clip;
      if (clip != null && !clip.rejected && !clip.answers.complete) return clip;
    }
    return null;
  }

  @override
  void didUpdateWidget(ReviewStep oldWidget) {
    super.didUpdateWidget(oldWidget);
    // A clip opened while still unanswered hands over to the next one when it is finished.
    // One opened to change finished answers stays open.
    final before = _clipWithId(oldWidget.state, _openedId);
    final after = _clipWithId(widget.state, _openedId);
    if (after == null ||
        (before != null &&
            !before.answers.complete &&
            after.answers.complete)) {
      _openedId = null;
    }
  }

  void _toggle(VideoRole role, String clipId, {required bool open}) {
    setState(() => _openedId = open ? null : clipId);
    if (open) return;
    // Folding the group above moves this tile up; bring its top back into view if it left.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _tileKeys[role]?.currentContext;
      if (target == null) return;
      Scrollable.ensureVisible(
        target,
        alignmentPolicy: ScrollPositionAlignmentPolicy.keepVisibleAtStart,
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final auto = _firstUnanswered();
    final openedByHand = _clipWithId(widget.state, _openedId);
    final openId = openedByHand?.id ?? auto?.id;
    Widget tile(VideoRole role) {
      final slot = widget.state.slot(role);
      final clip = slot.clip;
      if (clip == null) return const SizedBox.shrink();
      final open = clip.id == openId;
      final other = role == VideoRole.personal
          ? VideoRole.reference
          : VideoRole.personal;
      return _ReviewTile(
        key: _tileKeys[role],
        clip: clip,
        slot: slot,
        otherSlotFree: widget.state.slot(other).clip == null,
        limits: widget.limits,
        texts: widget.texts,
        actions: widget.actions,
        open: open,
        // The clip the step is asking about cannot be folded unless another one was opened.
        canToggle: !(open && clip.id == auto?.id),
        onToggle: () => _toggle(role, clip.id, open: open),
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
        if (widget.wide)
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

/// The question a quality statement is about, or `null` when it concerns the clip as a whole.
Question? _questionOf(QualityFlagCode code) => switch (code) {
  QualityFlagCode.notSinglePersonReported ||
  QualityFlagCode.singlePersonUnsureReported => Question.singlePerson,
  QualityFlagCode.notFullBodyReported ||
  QualityFlagCode.fullBodyUnsureReported => Question.fullBody,
  QualityFlagCode.lowLightReported ||
  QualityFlagCode.lowLightUnsureReported ||
  QualityFlagCode.lowLightMeasured => Question.lighting,
  _ => null,
};

class _ReviewTile extends StatelessWidget {
  const _ReviewTile({
    super.key,
    required this.clip,
    required this.slot,
    required this.otherSlotFree,
    required this.limits,
    required this.texts,
    required this.actions,
    required this.open,
    required this.canToggle,
    required this.onToggle,
  });

  final VideoClip clip;
  final SlotState slot;
  final bool otherSlotFree;
  final VideoInputLimits limits;
  final VideoTexts texts;
  final VideoInputActions actions;
  final bool open;
  final bool canToggle;
  final VoidCallback onToggle;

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
      analyzing: slot.analyzing,
      unresolved: slot.unresolvedReplacement,
    );
    final failure = slotFailureNotice(context, clip.role, slot, texts, actions);
    final orientation = meta.displayWidth == null
        ? null
        : (meta.isPortrait ? l10n.viPortrait : l10n.viLandscape);
    void answer(Question q, Answer a) => actions.setAnswer(clip.role, q, a);
    final toggleLabel = open
        ? l10n.viHideAnswers
        : (done ? l10n.viEditAnswers : l10n.viAnswerQuestions);
    // [lead] is the gap above the first warning, [trail] the gap below the last. Between two
    // warnings the gap is always Space.s. Nothing is added when there is no warning, so a clip
    // without any keeps its height.
    List<Widget> notices(
      Iterable<QualityFlag> flags, {
      double lead = 0,
      double trail = 0,
    }) {
      final list = flags.toList();
      return [
        for (final (i, flag) in list.indexed)
          Padding(
            padding: EdgeInsets.only(
              top: i == 0 ? lead : Space.s,
              bottom: i == list.length - 1 ? trail : 0,
            ),
            child: Notice(
              tone: NoticeTone.warning,
              text: texts.flag(flag.code)!,
              caption: texts.source(flag.source),
            ),
          ),
      ];
    }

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
                maxHeight: 88,
                maxWidth: 64,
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
                    Text(
                      [duration, ?orientation].join(' · '),
                      style: text.bodyMedium?.copyWith(
                        color: tokens.textSecondary,
                      ),
                    ),
                    const SizedBox(height: Space.xs),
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
                    if (slot.analyzing) ...[
                      const SizedBox(height: Space.xs),
                      BusyLine(label: l10n.viMeasuring, small: true),
                    ],
                  ],
                ),
              ),
            ],
          ),
          if (slot.changing) ...[
            const SizedBox(height: Space.s),
            BusyLine(
              label: slot.activity == SlotActivity.picking
                  ? l10n.viPicking
                  : l10n.viReading,
            ),
          ],
          if (failure != null) ...[const SizedBox(height: Space.s), failure],
          Wrap(
            spacing: Space.xs,
            children: [
              if (clip.media != null && !clip.rejected)
                TextButton.icon(
                  onPressed: () =>
                      showClipPreview(context, clip: clip, title: name),
                  icon: const Icon(Icons.play_circle_outline),
                  label: Text(
                    l10n.viPreview,
                    semanticsLabel: l10n.viActionFor(l10n.viPreview, name),
                  ),
                ),
              TextButton.icon(
                onPressed: slot.changing
                    ? null
                    : () => chooseVideo(context, clip.role, actions),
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
          if (clip.roleUnconfirmed) ...[
            const SizedBox(height: Space.s),
            recoveredNotice(
              context,
              clip.role,
              otherSlotFree: otherSlotFree,
              texts: texts,
              actions: actions,
            ),
          ] else if (clip.rightsAcknowledgedAt == null) ...[
            const SizedBox(height: Space.s),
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
          const SizedBox(height: Space.s),
          if (open) ...[
            Semantics(
              header: true,
              child: Text(l10n.viQuestionsTitle(name), style: text.titleSmall),
            ),
            const SizedBox(height: Space.s),
            for (final (label, value, question) in [
              (
                l10n.viQSinglePerson,
                clip.answers.singlePerson,
                Question.singlePerson,
              ),
              (l10n.viQFullBody, clip.answers.fullBody, Question.fullBody),
              (l10n.viQLighting, clip.answers.lighting, Question.lighting),
            ]) ...[
              QualityQuestion(
                label: label,
                value: value,
                onChanged: (a) => answer(question, a),
                texts: texts,
              ),
              // A warning sits right under the answer that caused it, not below the whole list.
              ...notices(
                warnings.where((f) => _questionOf(f.code) == question),
                trail: Space.m,
              ),
            ],
            // Statements about the clip itself (length, frame rate...) follow the questions.
            ...notices(
              warnings.where((f) => _questionOf(f.code) == null),
              trail: Space.m,
            ),
          ] else
            Text(
              done
                  ? l10n.viStatusChecked
                  : l10n.viQuestionsProgress(answered, 3),
              style: text.bodyMedium?.copyWith(color: tokens.textSecondary),
            ),
          if (canToggle && !open) const SizedBox(height: Space.xs),
          if (canToggle)
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: OutlinedButton(
                onPressed: onToggle,
                child: Text(
                  toggleLabel,
                  semanticsLabel: l10n.viActionFor(toggleLabel, name),
                ),
              ),
            ),
          // Folded questions: every warning of the clip, so none is hidden with them.
          if (!open) ...notices(warnings, lead: Space.m),
        ],
      ),
    );
  }
}
