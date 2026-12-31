/// The one way into the person selection screens from the app (ADR-033): the router and the
/// video input import this file only, and ask [kTrialCanExist] first, so that a release holds
/// none of it.
library;

import 'dart:async';
import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/application/analysis_trial_controller.dart';
import 'package:arty/features/person_selection/application/person_selection_controller.dart';
import 'package:arty/features/person_selection/application/pose_trial_providers.dart';
import 'package:arty/features/person_selection/application/trial_flow_controller.dart';
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_stopped_screen.dart';
import 'package:arty/features/person_selection/presentation/nobody_screen.dart';
import 'package:arty/features/person_selection/presentation/opening_video_screen.dart';
import 'package:arty/features/person_selection/presentation/person_picture.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/person_selection/presentation/trial_licences.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

export 'package:arty/features/person_selection/application/pose_trial_providers.dart'
    show poseTrialProvider;

const kPoseTrialPath = '/analysis/trial';

/// Where the trial is left to.
const _videoInputPath = '/analysis/new';

GoRoute poseTrialRoute() => GoRoute(
  path: kPoseTrialPath,
  builder: (context, state) => const TrialFlowScreen(),
);

/// Around the video input: what was chosen and measured in the trial lives as long as it does.
class TrialKeeper extends ConsumerWidget {
  const TrialKeeper({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (ref.watch(poseTrialProvider)) {
      addTrialLicences();
      ref.listen(trialFlowProvider, (_, _) {});
      // SPEC-002: the consent is for the pair on the screen. Once it is gone, because it was
      // unticked or a video was added, removed or replaced, nothing measured stays.
      ref.listen(
        videoInputControllerProvider.select(
          (s) => s.session.processingConsentAt,
        ),
        (_, consent) {
          if (consent == null) ref.read(trialFlowProvider.notifier).forget();
        },
      );
    }
    return child;
  }
}

/// What the panel says of two ready videos: [otherwise], which tells that there is no
/// analysis, only with the trial off.
class TrialReadyBody extends ConsumerWidget {
  const TrialReadyBody({super.key, required this.otherwise});

  final String otherwise;

  @override
  Widget build(BuildContext context, WidgetRef ref) => Text(
    ref.watch(poseTrialProvider)
        ? proposedPersonSelectionTexts(Localizations.localeOf(context))
              .trialReadyBody
        : otherwise,
    style: Theme.of(context).textTheme.bodyMedium,
  );
}

/// The way in, on the panel that says both videos are ready. Nothing with the trial off.
class TrialEntry extends ConsumerWidget {
  const TrialEntry({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(poseTrialProvider)) return const SizedBox.shrink();
    final texts = proposedPersonSelectionTexts(Localizations.localeOf(context));
    return Padding(
      padding: const EdgeInsets.only(top: Space.m),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          OutlinedButton(
            onPressed: () => context.push(kPoseTrialPath),
            child: Text(texts.trialEntryAction),
          ),
          const SizedBox(height: Space.xs),
          Text(
            texts.trialEntryNote,
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}

/// One route for the whole trial: it shows the step the state is at.
class TrialFlowScreen extends ConsumerStatefulWidget {
  const TrialFlowScreen({super.key});

  @override
  ConsumerState<TrialFlowScreen> createState() => _TrialFlowScreenState();
}

class _TrialFlowScreenState extends ConsumerState<TrialFlowScreen> {
  late final AppLifecycleListener _lifecycle;
  bool _ready = false;
  bool _hidden = false;

  /// The video whose reader is open. The reader itself is the selection controller's, which
  /// goes with this screen and closes it.
  VideoRole? _reading;

  /// Where the reader stood when the app left the screen.
  ReaderSeed? _resume;

  /// The frame on screen.
  Widget? _picture;

  TrialFlowController get _flow => ref.read(trialFlowProvider.notifier);
  PersonSelectionController get _selection =>
      ref.read(personSelectionControllerProvider.notifier);

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onHide: _onHide, onShow: _onShow);
    WidgetsBinding.instance.addPostFrameCallback((_) => _begin());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _forget(_picture);
    super.dispose();
  }

  void _begin() {
    if (!mounted) return;
    final input = ref.read(videoInputControllerProvider);
    // Only from the state the button is offered in (SPEC-002): no blocker, so both rights,
    // both roles and the consent for this pair are in force, and the two videos are prepared.
    // Its address alone opens nothing.
    if (!input.isReady || input.manifest?.status != ManifestStatus.ready) {
      return context.go(_videoInputPath);
    }
    final clips = <VideoRole, (String, LocalMediaRef)>{};
    for (final role in VideoRole.values) {
      final clip = input.slot(role).clip;
      final media = clip?.media;
      if (media == null) return context.go(_videoInputPath);
      clips[role] = (clip!.id, media);
    }
    _flow.takeClips(clips, foot: input.session.dominantFoot);
    ref.listenManual(analysisTrialProvider, (_, trial) {
      // Emptied under this screen: the consent was withdrawn.
      if (trial.personal == null && trial.reference == null) return _abandon();
      _sync();
    });
    setState(() => _ready = true);
    _sync();
  }

  /// Closes what is open and leaves: there is nothing left to show.
  void _abandon() {
    if (!_ready || !mounted) return;
    setState(() => _ready = false);
    _resume = null;
    if (_reading != null) {
      _reading = null;
      _selection.close();
    }
    // Already on its way out: another step back would close the video input.
    if (ModalRoute.of(context)?.isCurrent ?? true) _leave();
  }

  /// Opens, moves or closes the reader, so that it is what the step shows.
  void _sync({bool move = false}) {
    if (!_ready || !mounted) return;
    final want = _hidden ? null : _flow.readerRole;
    if (want == null) {
      if (_reading == null) return;
      _reading = null;
      _selection.close();
    } else if (want != _reading) {
      _reading = want;
      final seed = _resume ?? _flow.readerSeed;
      _resume = null;
      final path = ref.read(analysisTrialProvider).clip(want)!.media.path;
      unawaited(
        _selection.open(
          ref.read(clipFrameReaderFactoryProvider)!(path),
          atTimeMs: seed.openAtMs,
          choice: seed.choice,
          cantTell: seed.cantTell,
        ),
      );
    } else if (move) {
      if (_flow.readerSeed.moveToMs case final at?) {
        unawaited(_selection.showTime(at));
      }
    }
  }

  void _onHide() {
    final reading = ref.read(personSelectionControllerProvider);
    if (reading.shown case final shown?) {
      _resume = ReaderSeed(
        openAtMs: shown.moment.timeMs,
        choice: reading.choice,
        cantTell: reading.cantTell,
      );
    }
    _hidden = true;
    _sync();
  }

  void _onShow() {
    _hidden = false;
    _sync();
    _resume = null;
  }

  /// Does [action] and brings the reader to where it led.
  void _do(void Function() action) {
    action();
    _sync(move: true);
  }

  void _leave() =>
      context.canPop() ? context.pop() : context.go(_videoInputPath);

  void _back() {
    if (!_ready || !_flow.back()) return _leave();
    _sync(move: true);
  }

  /// Reads the video again with a new reader.
  void _reopen() {
    _reading = null;
    _sync();
  }

  @override
  Widget build(BuildContext context) {
    final texts = proposedPersonSelectionTexts(Localizations.localeOf(context));
    final flow = ref.watch(trialFlowProvider);
    final trial = ref.watch(analysisTrialProvider);
    final reading = ref.watch(personSelectionControllerProvider);
    ref.listen(
      personSelectionControllerProvider.select((s) => s.shown?.picture),
      (last, next) {
        _forget(last);
        _picture = next;
      },
    );
    final (key, screen) = !_ready
        ? ('', const Scaffold() as Widget)
        : switch (flow.step) {
            TrialStep.person || TrialStep.contact => (
              '${flow.step.name} ${flow.role.name}',
              _videoStep(texts, flow, reading),
            ),
            TrialStep.outcome => _outcomeStep(
              texts,
              flow,
              trialOutcomeOf(trial),
              reading,
            ),
          };
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _back();
      },
      // Each step is a page of its own: nothing of the one before carries over.
      child: KeyedSubtree(key: ValueKey(key), child: screen),
    );
  }

  Widget _videoStep(
    PersonSelectionTexts texts,
    TrialFlowState flow,
    PersonSelectionState reading,
  ) {
    final role = flow.role;
    if (reading.status == ClipStatus.failed ||
        reading.status == ClipStatus.noFrames) {
      return UnreadableVideoScreen(
        texts: texts,
        role: role,
        reason: unreadableReasonFor(reading.failure!) ?? UnreadableReason.other,
        onReplaceVideo: _leave,
        onRetry: _reopen,
        onBack: _back,
      );
    }
    final shown = reading.shown;
    if (reading.status != ClipStatus.ready || shown == null) {
      return OpeningVideoScreen(
        texts: texts,
        role: role,
        onCancel: _back,
        onBack: _back,
      );
    }
    void toFrame(int index) => unawaited(_selection.show(index));
    if (flow.step == TrialStep.person) {
      return ChoosePersonScreen(
        texts: texts,
        role: role,
        shown: shown,
        timeline: reading.timeline,
        selected: reading.selected,
        loading: reading.loading,
        readFailed: reading.readFailed,
        aspectRatio: shown.aspectRatio,
        choice: reading.choice,
        onChoose: (index) => _selection.choose(shown, index),
        onTapNobody: _selection.tapNobody,
        onFrameChanged: toFrame,
        onConfirm: () {
          final anchor = _selection.confirmPerson(shown);
          if (anchor == null) return;
          _do(
            () => _flow.confirmPerson(
              anchor,
              picture: shown.picture,
              aspectRatio: shown.aspectRatio,
            ),
          );
        },
        onBack: _back,
      );
    }
    return ContactMomentScreen(
      texts: texts,
      role: role,
      shown: shown,
      timeline: reading.timeline,
      selected: reading.selected,
      loading: reading.loading,
      readFailed: reading.readFailed,
      aspectRatio: shown.aspectRatio,
      cantTell: reading.cantTell,
      onFrameChanged: toFrame,
      onThisMoment: () {
        final moment = _selection.confirmContact(shown);
        if (moment == null) return;
        _do(() => _flow.confirmContact(moment.timeMs));
      },
      onCantTell: _selection.cannotTell,
      onContinue: () => _do(() => _flow.confirmContact(null)),
      onPickAgain: _selection.pickAgain,
      onBack: _back,
    );
  }

  (String, Widget) _outcomeStep(
    PersonSelectionTexts texts,
    TrialFlowState flow,
    TrialOutcome outcome,
    PersonSelectionState reading,
  ) {
    void cancel() => _do(_flow.cancel);
    void chooseAgain(VideoRole role) => _do(() => _flow.chooseAgain(role));
    void useMeasured(VideoRole role) => _do(() => _flow.useMeasured(role));
    MeasuringClip? clip(VideoRole role) {
      if (!flow.running.contains(role)) return null;
      final measured = ref.read(analysisTrialProvider).clip(role)!;
      final still = flow.answersOf(role).still;
      return MeasuringClip(
        phase: measured.phase,
        progress: measured.progress,
        still: still == null ? null : _Still(still),
      );
    }

    return switch (outcome) {
      TrialMeasuring() => (
        'measuring',
        MeasuringScreen(
          texts: texts,
          own: clip(VideoRole.personal),
          reference: clip(VideoRole.reference),
          onCancel: cancel,
          onBack: _back,
        ),
      ),
      TrialStopped() => (
        'stopped',
        MeasuringStoppedScreen(
          texts: texts,
          onMeasureAgain: () => _do(_flow.measureAgain),
          onCancel: cancel,
          onBack: _back,
        ),
      ),
      TrialLost(:final role, :final at, :final reason, :final total) => (
        'lost ${role.name}',
        LostTrackScreen(
          texts: texts,
          role: role,
          // Dark until the frame has been read; the actions do not wait for it.
          frame:
              reading.shown?.picture ?? const ColoredBox(color: Colors.black),
          aspectRatio: reading.shown?.aspectRatio ?? 9 / 16,
          position: at,
          reason: reason,
          measured: at,
          total: total,
          onChooseAgain: () => chooseAgain(role),
          onUseMeasured: () => useMeasured(role),
          onBack: _back,
        ),
      ),
      TrialNobody(:final role, :final at, :final measured, :final total) => (
        'nobody ${role.name}',
        NobodyScreen(
          texts: texts,
          role: role,
          position: at,
          measured: measured,
          total: total,
          onChooseAgain: () => chooseAgain(role),
          onUseMeasured: measured == null ? null : () => useMeasured(role),
          onReplaceVideo: _leave,
          onBack: _back,
        ),
      ),
      TrialUnreadable(:final role, :final reason) => (
        'unreadable ${role.name}',
        UnreadableVideoScreen(
          texts: texts,
          role: role,
          reason: reason,
          onReplaceVideo: _leave,
          onRetry: () => _do(() => _flow.retry(role)),
          onBack: _back,
        ),
      ),
      TrialFinished(:final result) => (
        'result',
        TrialResultScreen(
          texts: texts,
          summary: summariseTrial(result),
          onChooseAgain: chooseAgain,
          onDone: _leave,
          onBack: _back,
        ),
      ),
    };
  }
}

/// Takes a frame of the user's video out of the image cache once it has left the screen, so that
/// frames do not pile up there.
void _forget(Widget? picture) {
  if (picture case Image(:final image)) unawaited(image.evict());
}

/// The chosen person in a box 3 wide and 4 high, cut out of the frame he was chosen on.
class _Still extends StatefulWidget {
  const _Still(this.still);

  final PersonStill still;

  @override
  State<_Still> createState() => _StillState();
}

class _StillState extends State<_Still> {
  @override
  void dispose() {
    // Showing the still brought the frame back into the image cache.
    _forget(widget.still.picture);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      // In units of the picture's height.
      final width = widget.still.aspectRatio;
      final area = framedArea(widget.still.box);
      var high = math.max(area.height, area.width * width * 4 / 3);
      high = math.min(high, math.min(1, width * 4 / 3));
      final wide = high * 3 / 4;
      final left = (area.center.dx * width - wide / 2).clamp(
        0.0,
        math.max(0.0, width - wide),
      );
      // Where all of him does not fit, his head stays.
      final top = (area.height > high ? area.top : area.center.dy - high / 2)
          .clamp(0.0, math.max(0.0, 1 - high));
      final unit = box.maxWidth / wide;
      return ClipRect(
        child: Stack(
          children: [
            Positioned(
              left: -left * unit,
              top: -top * unit,
              width: width * unit,
              height: unit,
              child: widget.still.picture,
            ),
          ],
        ),
      );
    },
  );
}
