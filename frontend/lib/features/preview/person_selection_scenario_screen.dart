import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/nobody_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_stopped_screen.dart';
import 'package:arty/features/person_selection/presentation/opening_video_screen.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/trial_result_screen.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/preview/person_selection_fake_reader.dart';
import 'package:arty/features/preview/person_selection_figures.dart';
import 'package:arty/features/person_selection/presentation/proposed_texts.dart';
import 'package:arty/features/preview/person_selection_results.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// One proposed screen in one synthetic state. Choosing, moving through the clip and "I can't
/// tell" work, and a frame that failed goes away when the slider moves; the buttons that would go
/// on to another step do nothing.
class PersonSelectionScenarioScreen extends StatefulWidget {
  const PersonSelectionScenarioScreen({
    super.key,
    required this.scenario,
    required this.onBack,
  });

  final PersonScenario scenario;
  final VoidCallback onBack;

  @override
  State<PersonSelectionScenarioScreen> createState() => _State();
}

class _State extends State<PersonSelectionScenarioScreen> {
  /// Eight seconds to choose on, three to find the contact in, both made up.
  static const _chooseFrames = 241;
  static const _chooseLengthMs = 8000;
  static const _chooseStart = 60;
  static const _contactFrames = 90;

  late final List<DrawnFigure> _figures = switch (widget.scenario) {
    PersonScenario.chooseSingle ||
    PersonScenario.chooseFrameFailed => previewOnePerson,
    PersonScenario.chooseReference => previewReferencePeople,
    _ => previewThreePeople,
  };

  // Everyone walks a little as the slider moves, so that another moment looks like one.
  late final DrawnClipReader _chooseClip = DrawnClipReader(
    sourceTimesUs: DrawnClipReader.evenTimes(_chooseFrames, 30),
    figures: (moment) {
      final shift =
          0.08 *
          (moment.timeMs - _chooseClip.timeline.moments[_chooseStart].timeMs) /
          _chooseLengthMs;
      return [
        for (final figure in _figures)
          DrawnFigure(
            FoundPerson(
              left: figure.box.left + shift,
              top: figure.box.top,
              right: figure.box.right + shift,
              bottom: figure.box.bottom,
            ),
            figure.kit,
          ),
      ];
    },
  );

  late final DrawnClipReader _contactClip = DrawnClipReader(
    sourceTimesUs: DrawnClipReader.evenTimes(_contactFrames, 30),
    figures: (_) => previewOnePerson,
    kick: (moment) => moment.frameIndex / (_contactFrames - 1),
  );

  late ShownFrame _chooseShown = _chooseClip.shownAt(_chooseStart);
  int _chooseAt = _chooseStart;
  late ShownFrame _contactShown = _contactClip.shownAt(42);
  int _contactAt = 42;

  late PersonChoice _choice = switch (widget.scenario) {
    PersonScenario.chooseOne => const PersonChoice().chose(_chooseShown, 0),
    PersonScenario.chooseMissed =>
      const PersonChoice().chose(_chooseShown, 0).tappedNobody(),
    _ => const PersonChoice(),
  };

  late bool _cantTell = widget.scenario == PersonScenario.contactCantTell;
  late bool _failed =
      widget.scenario == PersonScenario.chooseFrameFailed ||
      widget.scenario == PersonScenario.contactFrameFailed;

  @override
  Widget build(BuildContext context) {
    final texts = proposedPersonSelectionTexts(Localizations.localeOf(context));
    return switch (widget.scenario) {
      PersonScenario.chooseNone ||
      PersonScenario.chooseOne ||
      PersonScenario.chooseMissed ||
      PersonScenario.chooseSingle ||
      PersonScenario.chooseFrameFailed => _choose(
        texts,
        VideoRole.personal,
        3 / 4,
      ),
      PersonScenario.chooseReference => _choose(
        texts,
        VideoRole.reference,
        16 / 9,
      ),
      PersonScenario.contact ||
      PersonScenario.contactCantTell ||
      PersonScenario.contactFrameFailed => _contact(texts),
      PersonScenario.measuring => MeasuringScreen(
        texts: texts,
        own: const MeasuringClip(
          phase: TrialPhase.measuring,
          progress: (132, 480),
          still: DrawnFrame(figures: previewStill),
        ),
        reference: const MeasuringClip(
          still: DrawnFrame(figures: previewReferenceStill),
        ),
        onCancel: () {},
        onBack: widget.onBack,
      ),
      PersonScenario.lostAlike => _lost(
        texts,
        LostReason.alike,
        previewAlikePeople,
        const Duration(milliseconds: 4200),
      ),
      PersonScenario.lostHidden => _lost(
        texts,
        LostReason.hidden,
        previewHiddenPeople,
        const Duration(milliseconds: 6700),
      ),
      PersonScenario.lostReference => _lost(
        texts,
        LostReason.alike,
        previewReferenceAlikePeople,
        const Duration(milliseconds: 3100),
        role: VideoRole.reference,
        aspectRatio: 16 / 9,
      ),
      PersonScenario.opening => OpeningVideoScreen(
        texts: texts,
        role: VideoRole.personal,
        onCancel: () {},
        onBack: widget.onBack,
      ),
      PersonScenario.measuringAngles => MeasuringScreen(
        texts: texts,
        own: const MeasuringClip(
          phase: TrialPhase.done,
          progress: (480, 480),
          still: DrawnFrame(figures: previewStill),
        ),
        reference: const MeasuringClip(
          phase: TrialPhase.analysing,
          progress: (240, 240),
          still: DrawnFrame(figures: previewReferenceStill),
        ),
        onCancel: () {},
        onBack: widget.onBack,
      ),
      PersonScenario.nobodyAtMoment => NobodyScreen(
        texts: texts,
        role: VideoRole.personal,
        position: const Duration(milliseconds: 4200),
        measured: const Duration(milliseconds: 3100),
        total: const Duration(milliseconds: _chooseLengthMs),
        onChooseAgain: () {},
        onUseMeasured: () {},
        onReplaceVideo: () {},
        onBack: widget.onBack,
      ),
      PersonScenario.stoppedInBackground => MeasuringStoppedScreen(
        texts: texts,
        onMeasureAgain: () {},
        onCancel: () {},
        onBack: widget.onBack,
      ),
      PersonScenario.resultBoth ||
      PersonScenario.resultPartial ||
      PersonScenario.resultOneMissing ||
      PersonScenario.resultManyMissing => TrialResultScreen(
        texts: texts,
        summary: previewTrialResult(widget.scenario),
        onChooseAgain: (_) {},
        onDone: () {},
        onBack: widget.onBack,
      ),
      _ => _unreadable(texts, widget.scenario.reason!),
    };
  }

  Widget _choose(
    PersonSelectionTexts texts,
    VideoRole role,
    double aspectRatio,
  ) => ChoosePersonScreen(
    texts: texts,
    role: role,
    shown: _chooseShown,
    timeline: _chooseClip.timeline,
    selected: _chooseAt,
    readFailed: _failed,
    aspectRatio: aspectRatio,
    choice: _choice,
    onChoose: (index) =>
        setState(() => _choice = _choice.chose(_chooseShown, index)),
    onTapNobody: () => setState(() => _choice = _choice.tappedNobody()),
    onFrameChanged: (index) => setState(() {
      if (index == _chooseAt) return;
      _chooseAt = index;
      _failed = false;
      _chooseShown = _chooseClip.shownAt(index);
      _choice = _choice.moved();
    }),
    onConfirm: () {},
    onBack: widget.onBack,
  );

  Widget _contact(PersonSelectionTexts texts) => ContactMomentScreen(
    texts: texts,
    role: VideoRole.personal,
    shown: _contactShown,
    timeline: _contactClip.timeline,
    selected: _contactAt,
    readFailed: _failed,
    aspectRatio: 3 / 4,
    cantTell: _cantTell,
    onFrameChanged: (index) => setState(() {
      _contactAt = index;
      _failed = false;
      _contactShown = _contactClip.shownAt(index);
    }),
    onThisMoment: () {},
    onCantTell: () => setState(() => _cantTell = true),
    onContinue: () {},
    onPickAgain: () => setState(() => _cantTell = false),
    onBack: widget.onBack,
  );

  Widget _lost(
    PersonSelectionTexts texts,
    LostReason reason,
    List<DrawnFigure> figures,
    Duration position, {
    VideoRole role = VideoRole.personal,
    double aspectRatio = 3 / 4,
  }) => LostTrackScreen(
    texts: texts,
    role: role,
    frame: DrawnFrame(figures: figures),
    aspectRatio: aspectRatio,
    position: position,
    reason: reason,
    measured: position,
    total: const Duration(milliseconds: _chooseLengthMs),
    onChooseAgain: () {},
    onUseMeasured: () {},
    onBack: widget.onBack,
  );

  Widget _unreadable(PersonSelectionTexts texts, UnreadableReason reason) =>
      UnreadableVideoScreen(
        texts: texts,
        role: VideoRole.personal,
        reason: reason,
        onReplaceVideo: () {},
        onRetry: () {},
        onBack: widget.onBack,
      );
}
