import 'package:arty/features/person_selection/application/clip_frame_reader.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/opening_video_screen.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
import 'package:arty/features/preview/person_selection_fake_reader.dart';
import 'package:arty/features/preview/person_selection_figures.dart';
import 'package:arty/features/preview/person_selection_preview_texts.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// One proposed screen in one synthetic state. Choosing, moving through the clip and "I can't
/// tell" work; the buttons that would go on to another step do nothing.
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
    PersonScenario.chooseSingle => previewOnePerson,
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

  @override
  Widget build(BuildContext context) {
    final texts = previewPersonSelectionTexts(Localizations.localeOf(context));
    return switch (widget.scenario) {
      PersonScenario.chooseNone ||
      PersonScenario.chooseOne ||
      PersonScenario.chooseMissed ||
      PersonScenario.chooseSingle => _choose(texts, VideoRole.personal, 3 / 4),
      PersonScenario.chooseReference => _choose(
        texts,
        VideoRole.reference,
        16 / 9,
      ),
      PersonScenario.contact ||
      PersonScenario.contactCantTell => _contact(texts),
      PersonScenario.measuring => MeasuringScreen(
        texts: texts,
        ownProgress: 0.62,
        referenceProgress: 0.18,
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
      PersonScenario.unreadableHdr => _unreadable(texts, UnreadableReason.hdr),
      PersonScenario.unreadable => _unreadable(texts, UnreadableReason.other),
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
    aspectRatio: aspectRatio,
    choice: _choice,
    onChoose: (index) =>
        setState(() => _choice = _choice.chose(_chooseShown, index)),
    onTapNobody: () => setState(() => _choice = _choice.tappedNobody()),
    onFrameChanged: (index) => setState(() {
      if (index == _chooseAt) return;
      _chooseAt = index;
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
    aspectRatio: 3 / 4,
    cantTell: _cantTell,
    onFrameChanged: (index) => setState(() {
      _contactAt = index;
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

/// One state of reading a clip. A frame that failed goes away when the slider moves; the other
/// buttons do nothing.
class PersonReadScenarioScreen extends StatefulWidget {
  const PersonReadScenarioScreen({
    super.key,
    required this.scenario,
    required this.onBack,
  });

  final PersonReadScenario scenario;
  final VoidCallback onBack;

  @override
  State<PersonReadScenarioScreen> createState() => _ReadState();
}

class _ReadState extends State<PersonReadScenarioScreen> {
  late final DrawnClipReader _clip = DrawnClipReader(
    sourceTimesUs: DrawnClipReader.evenTimes(90, 30),
    figures: (_) => previewOnePerson,
  );
  int _at = 42;
  bool _failed = true;

  void _move(int index) => setState(() {
    _at = index;
    _failed = false;
  });

  @override
  Widget build(BuildContext context) {
    final texts = previewPersonSelectionTexts(Localizations.localeOf(context));
    final reason = widget.scenario.reason;
    if (reason != null) {
      return UnreadableVideoScreen(
        texts: texts,
        role: VideoRole.personal,
        reason: reason,
        onReplaceVideo: () {},
        onRetry: () {},
        onBack: widget.onBack,
      );
    }
    return switch (widget.scenario) {
      PersonReadScenario.chooseFrameFailed => ChoosePersonScreen(
        texts: texts,
        role: VideoRole.personal,
        shown: _clip.shownAt(_at),
        timeline: _clip.timeline,
        selected: _at,
        readFailed: _failed,
        aspectRatio: 3 / 4,
        choice: const PersonChoice(),
        onChoose: (_) {},
        onTapNobody: () {},
        onFrameChanged: _move,
        onConfirm: () {},
        onBack: widget.onBack,
      ),
      PersonReadScenario.contactFrameFailed => ContactMomentScreen(
        texts: texts,
        role: VideoRole.personal,
        shown: _clip.shownAt(_at),
        timeline: _clip.timeline,
        selected: _at,
        readFailed: _failed,
        aspectRatio: 3 / 4,
        cantTell: false,
        onFrameChanged: _move,
        onThisMoment: () {},
        onCantTell: () {},
        onContinue: () {},
        onPickAgain: () {},
        onBack: widget.onBack,
      ),
      _ => OpeningVideoScreen(
        texts: texts,
        role: VideoRole.personal,
        onCancel: () {},
        onBack: widget.onBack,
      ),
    };
  }
}
