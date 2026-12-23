import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/data/flow_history_port.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/presentation/add_step.dart';
import 'package:arty/features/video_input/presentation/confirm_step.dart';
import 'package:arty/features/video_input/presentation/review_step.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_texts.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter/rendering.dart';
import 'package:material_ui/material_ui.dart';

export 'package:arty/features/video_input/presentation/confirm_step.dart'
    show FlowStep;

/// The whole Video Input flow in three short steps (Add videos, Review, Confirm), drawn from a
/// [VideoInputState]. It owns no session: the real screen feeds it from the controller and the
/// debug gallery feeds it synthetic states. Only the step the user is looking at is kept here,
/// so a rotation or a text-size change keeps the place.
class VideoInputView extends StatefulWidget {
  const VideoInputView({
    super.key,
    required this.state,
    required this.limits,
    required this.actions,
    this.initialStep = FlowStep.add,
    this.history,
    this.onExit,
  });

  final VideoInputState state;
  final VideoInputLimits limits;
  final VideoInputActions actions;
  final FlowStep initialStep;

  /// The browser history, when there is one.
  final FlowHistory? history;

  /// Where Back leads from the first step when no screen is below this one (its address was
  /// opened directly). `null` when there is a screen to return to.
  final VoidCallback? onExit;

  /// Width from which the two clips sit side by side.
  static const double wideBreakpoint = 720;

  /// Widest the column of the flow (header, page, action bar) grows on a large screen.
  static const double contentMaxWidth = 960;

  /// Below this height, measured at 1x text (a phone on its side, or large text on a small
  /// phone), the action bar scrolls with the page instead of being pinned, so the content keeps
  /// room and the button is still the last thing on the page.
  static const double shortHeight = 400;

  @override
  State<VideoInputView> createState() => _VideoInputViewState();
}

class _VideoInputViewState extends State<VideoInputView> {
  late FlowStep _step = widget.initialStep;

  /// Anchors of the two results "Prepare" can produce, so the page can show the one that came.
  final GlobalKey _readyKey = GlobalKey();
  final GlobalKey _missingKey = GlobalKey();

  /// Called after the user pressed "Prepare": the result is drawn at the top (ready) or near the
  /// end (what is missing) of a long page, and the user may be anywhere in it. Bring it into
  /// view, moving as little as possible. Only ever an answer to that press: nothing scrolls the
  /// page while someone is editing.
  void _revealResult({bool retry = true}) {
    if (!mounted) return;
    final state = widget.state;
    final ready = state.manifest?.status == ManifestStatus.ready;
    final target = (ready ? _readyKey : _missingKey).currentContext;
    if (target == null) {
      // The new state has not been drawn yet: look once more after the next frame.
      if (retry) {
        WidgetsBinding.instance.addPostFrameCallback(
          (_) => _revealResult(retry: false),
        );
      }
      return;
    }
    const duration = Duration(milliseconds: 250);
    const curve = Curves.easeOutCubic;
    if (ready) {
      Scrollable.ensureVisible(
        target,
        duration: duration,
        curve: curve,
        alignmentPolicy: ScrollPositionAlignmentPolicy.keepVisibleAtStart,
      );
      return;
    }
    // "Still needed" ends the page. It stops [Space.l] above the bar instead of touching it;
    // when the list is taller than the room, its start is shown and the rest scrolls.
    final box = target.findRenderObject()!;
    final viewport = RenderAbstractViewport.of(box);
    final position = Scrollable.of(target).position;
    final atBottom = viewport.getOffsetToReveal(box, 1).offset + Space.l;
    final atTop = viewport.getOffsetToReveal(box, 0).offset;
    final goal = atBottom > atTop
        ? atTop
        : position.pixels.clamp(atBottom, atTop);
    position.animateTo(
      math.min(math.max(goal, 0), position.maxScrollExtent),
      duration: duration,
      curve: curve,
    );
  }

  bool _bothUsable(VideoInputState s) => VideoRole.values.every((role) {
    final slot = s.slot(role);
    return slot.clip != null && !slot.clip!.rejected;
  });

  bool _anyRejected(VideoInputState s) =>
      VideoRole.values.any((role) => s.slot(role).clip?.rejected ?? false);

  bool _anyBusy(VideoInputState s) =>
      VideoRole.values.any((role) => s.slot(role).busy);

  bool _answersDone(VideoInputState s) => VideoRole.values.every(
    (role) => s.slot(role).clip?.answers.complete ?? false,
  );

  /// Nothing about the two clips is still open: no new video on its way, none that failed and
  /// is waiting for a decision, no recovered one without a role.
  bool _pairSettled(VideoInputState s) =>
      s.unresolvedReplacements.isEmpty &&
      VideoRole.values.every(
        (role) => !(s.slot(role).clip?.roleUnconfirmed ?? false),
      );

  /// The furthest step the facts allow. A step can only be shown when what it needs exists, so
  /// removing a clip sends the user back instead of leaving an empty screen.
  FlowStep _reachable(VideoInputState s) {
    if (!_bothUsable(s)) return FlowStep.add;
    if (!_answersDone(s) || !_pairSettled(s)) return FlowStep.review;
    return FlowStep.confirm;
  }

  FlowStep _effective(VideoInputState s) {
    final limit = _reachable(s);
    return _step.index <= limit.index ? _step : limit;
  }

  void Function()? _stopListening;

  /// The history depth being left, until the browser says where it went. A second Back that
  /// arrives in between would walk two steps.
  int? _leavingDepth;

  @override
  void initState() {
    super.initState();
    final history = widget.history;
    if (history == null) return;
    _stopListening = history.listen((index) {
      if (!mounted) return;
      _leavingDepth = null;
      final wanted =
          FlowStep.values[index.clamp(0, FlowStep.values.length - 1)];
      // The browser's Forward can land on the entry of a step that cannot be shown: its
      // videos or answers are gone. Staying there would leave Back presses that change
      // nothing on screen, so walk back to the furthest step there is.
      final reachable = _reachable(widget.state);
      if (wanted.index > reachable.index) {
        history.go(reachable.index - index);
        return;
      }
      setState(() => _step = wanted);
    });
    // A reload can land on the entry of a later step, but its session is gone.
    if (history.depth > _step.index) history.go(_step.index - history.depth);
  }

  @override
  void dispose() {
    _stopListening?.call();
    super.dispose();
  }

  /// Every move between steps goes through here, so the browser history stays in step: forward
  /// adds an entry, backward walks the entries already added.
  void _go(FlowStep step) {
    final history = widget.history;
    final from = _effective(widget.state);
    if (history != null) {
      if (step.index > from.index) {
        history.push(step.index);
      } else if (step.index < from.index && history.depth == from.index) {
        if (_leavingDepth == history.depth) return;
        _leavingDepth = history.depth;
        history.go(step.index - from.index);
        return; // the listener sets the step when the browser has moved
      }
    }
    setState(() => _step = step);
  }

  String _addHelper(VideoInputState s, VideoTexts texts) {
    final l10n = texts.l10n;
    // An open replacement is answered first, also next to a refused clip (as on Review).
    if (_anyRejected(s) && s.unresolvedReplacements.isEmpty) {
      return l10n.viAddFixRejected;
    }
    if (_anyBusy(s)) return l10n.viReading;
    if (s.unresolvedReplacements.isNotEmpty) return l10n.viFixReplacement;
    final missing = [
      for (final role in VideoRole.values)
        if (s.slot(role).clip == null) role,
    ];
    return missing.length == 1
        ? l10n.viAddNeedOne(texts.roleName(missing.single))
        : l10n.viAddNeedBoth;
  }

  @override
  void didUpdateWidget(VideoInputView oldWidget) {
    super.didUpdateWidget(oldWidget);
    // When the facts no longer allow the remembered step (a clip was removed or replaced by
    // one that failed), the remembered step comes back down with the screen. Otherwise a new
    // clip would push the user forward again without a Continue press.
    final limit = _reachable(widget.state);
    if (_step.index > limit.index) {
      _step = limit;
      final history = widget.history;
      if (history != null && history.depth > limit.index) {
        history.go(limit.index - history.depth);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final texts = VideoTexts(l10n, widget.limits);
    final state = widget.state;
    final step = _effective(state);
    // Height in "text-1x" units: large text shrinks the room the pinned bar can have.
    final room =
        MediaQuery.sizeOf(context).height /
        MediaQuery.textScalerOf(context).scale(1);
    final short = room < VideoInputView.shortHeight;
    final tokens = ArtyColors.of(context);

    final names = [l10n.viStepAdd, l10n.viStepReview, l10n.viStepConfirm];

    Widget content(bool wide) => switch (step) {
      FlowStep.add => AddStep(
        state: state,
        limits: widget.limits,
        texts: texts,
        actions: widget.actions,
        wide: wide,
      ),
      FlowStep.review => ReviewStep(
        state: state,
        limits: widget.limits,
        texts: texts,
        actions: widget.actions,
        wide: wide,
      ),
      FlowStep.confirm => ConfirmStep(
        state: state,
        limits: widget.limits,
        texts: texts,
        actions: widget.actions,
        onGoTo: _go,
        readyKey: _readyKey,
        missingKey: _missingKey,
      ),
    };

    final bar = _ActionBar(
      step: step,
      state: state,
      texts: texts,
      canContinue: switch (step) {
        FlowStep.add =>
          _bothUsable(state) &&
              !_anyBusy(state) &&
              state.unresolvedReplacements.isEmpty,
        FlowStep.review =>
          _bothUsable(state) &&
              !state.clipsChanging &&
              _pairSettled(state) &&
              _answersDone(state),
        FlowStep.confirm => !state.checksRunning,
      },
      helper: switch (step) {
        FlowStep.add => _addHelper(state, texts),
        FlowStep.review =>
          state.clipsChanging
              ? l10n.viReading
              : (state.unresolvedReplacements.isNotEmpty
                    ? l10n.viFixReplacement
                    : l10n.viReviewNeedAnswers),
        FlowStep.confirm => l10n.viMeasuring,
      },
      onBack: step == FlowStep.add
          ? null
          : () => _go(FlowStep.values[step.index - 1]),
      onPrimary: () {
        if (step == FlowStep.confirm) {
          widget.actions.prepare();
          // The new state is drawn in the next frame; look for the result after it.
          WidgetsBinding.instance.addPostFrameCallback((_) => _revealResult());
        } else {
          _go(FlowStep.values[step.index + 1]);
        }
      },
      pinned: !short,
    );

    // Back goes one step back inside the flow and keeps what was chosen; only from the first
    // step does it leave the screen, which ends the session and releases its files. Nothing is
    // saved for later. The system button and the app bar arrow arrive here; the browser's own
    // buttons move through [VideoInputView.history].
    final onExit = widget.onExit;
    return PopScope(
      canPop: step == FlowStep.add && onExit == null,
      onPopInvokedWithResult: (didPop, _) {
        if (didPop) return;
        if (step == FlowStep.add) {
          onExit?.call();
        } else {
          _go(FlowStep.values[step.index - 1]);
        }
      },
      child: Scaffold(
        appBar: AppBar(
          // With nothing below, the app bar would draw no arrow of its own.
          leading: onExit == null ? null : const BackButton(),
          title: Text(l10n.viTitle),
        ),
        body: SafeArea(
          child: Column(
            children: [
              _StepHeader(
                step: step,
                names: names,
                skill: l10n.viSkillShooting,
                texts: texts,
              ),
              Expanded(
                child: SingleChildScrollView(
                  // A new step starts at its top; editing within a step never scrolls.
                  key: ValueKey(step),
                  padding: const EdgeInsets.fromLTRB(
                    Space.l,
                    Space.s,
                    Space.l,
                    Space.l,
                  ),
                  child: _ContentColumn(
                    child: LayoutBuilder(
                      builder: (context, constraints) {
                        final wide =
                            constraints.maxWidth >=
                            VideoInputView.wideBreakpoint;
                        return Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            content(wide),
                            if (short) ...[
                              const SizedBox(height: Space.l),
                              bar,
                            ],
                          ],
                        );
                      },
                    ),
                  ),
                ),
              ),
              if (!short)
                Container(
                  decoration: BoxDecoration(
                    color: tokens.surface,
                    border: Border(top: BorderSide(color: tokens.border)),
                  ),
                  // The bar's background and rule span the screen; its content shares the
                  // column (and the side gap) of the header and the page.
                  child: Padding(
                    padding: const EdgeInsets.all(Space.l),
                    child: _ContentColumn(child: bar),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StepHeader extends StatelessWidget {
  const _StepHeader({
    required this.step,
    required this.names,
    required this.skill,
    required this.texts,
  });

  final FlowStep step;
  final List<String> names;
  final String skill;
  final VideoTexts texts;

  @override
  Widget build(BuildContext context) {
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final label = texts.l10n.viStepLabel(
      step.index + 1,
      names.length,
      names[step.index],
    );
    return Padding(
      padding: const EdgeInsets.fromLTRB(Space.l, 0, Space.l, Space.s),
      child: _ContentColumn(
        child: Semantics(
          container: true,
          label: '$label. ${texts.l10n.viSkillLabel}: $skill',
          child: ExcludeSemantics(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    for (var i = 0; i < names.length; i++) ...[
                      Expanded(
                        child: Container(
                          height: 4,
                          decoration: BoxDecoration(
                            color: i <= step.index
                                ? tokens.accentText
                                : tokens.surfaceElevated,
                            borderRadius: BorderRadius.circular(2),
                          ),
                        ),
                      ),
                      if (i < names.length - 1) const SizedBox(width: Space.xs),
                    ],
                  ],
                ),
                const SizedBox(height: Space.s),
                Wrap(
                  spacing: Space.m,
                  runSpacing: Space.xs,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      label,
                      style: text.labelLarge?.copyWith(
                        color: tokens.textSecondary,
                      ),
                    ),
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.sports_soccer_outlined,
                          size: 16,
                          color: tokens.accentText,
                        ),
                        const SizedBox(width: Space.xs),
                        Flexible(child: Text(skill, style: text.labelLarge)),
                      ],
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The one column every part of the flow lines up on: the step header, the page and the action
/// bar. It is centred and as wide as [VideoInputView.contentMaxWidth], so on a wide screen the
/// progress bar, the step label, the content and the buttons share the same left and right edges
/// instead of the header running to the screen edge while the content sits in the middle.
class _ContentColumn extends StatelessWidget {
  const _ContentColumn({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => Center(
    child: ConstrainedBox(
      constraints: const BoxConstraints(
        maxWidth: VideoInputView.contentMaxWidth,
      ),
      child: child,
    ),
  );
}

class _ActionBar extends StatelessWidget {
  const _ActionBar({
    required this.step,
    required this.state,
    required this.texts,
    required this.canContinue,
    required this.helper,
    required this.onBack,
    required this.onPrimary,
    required this.pinned,
  });

  final FlowStep step;
  final VideoInputState state;
  final VideoTexts texts;
  final bool canContinue;
  final String? helper;
  final VoidCallback? onBack;
  final VoidCallback onPrimary;
  final bool pinned;

  @override
  Widget build(BuildContext context) {
    final l10n = texts.l10n;
    final tokens = ArtyColors.of(context);
    final text = Theme.of(context).textTheme;
    final ready = state.manifest?.status == ManifestStatus.ready;
    final primaryLabel = step == FlowStep.confirm
        ? l10n.viPrepare
        : l10n.viContinue;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!canContinue && helper != null) ...[
          Semantics(
            liveRegion: true,
            child: Text(
              helper!,
              style: text.bodySmall?.copyWith(color: tokens.textSecondary),
            ),
          ),
          const SizedBox(height: Space.s),
        ],
        Row(
          children: [
            if (onBack != null) ...[
              OutlinedButton(onPressed: onBack, child: Text(l10n.viBack)),
              const SizedBox(width: Space.m),
            ],
            if (!(step == FlowStep.confirm && ready))
              Expanded(
                child: FilledButton(
                  onPressed: canContinue ? onPrimary : null,
                  child: Text(primaryLabel),
                ),
              ),
          ],
        ),
      ],
    );
  }
}
