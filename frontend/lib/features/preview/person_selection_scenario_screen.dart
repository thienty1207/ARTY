import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/choose_person_screen.dart';
import 'package:arty/features/person_selection/presentation/contact_moment_screen.dart';
import 'package:arty/features/person_selection/presentation/lost_track_screen.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/unreadable_video_screen.dart';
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
  static const _duration = Duration(seconds: 8);
  static const _start = Duration(seconds: 2);
  static const _frameCount = 90;

  late final List<DrawnFigure> _figures = switch (widget.scenario) {
    PersonScenario.chooseSingle => previewOnePerson,
    PersonScenario.chooseReference => previewReferencePeople,
    _ => previewThreePeople,
  };

  late PersonChoice _choice = switch (widget.scenario) {
    PersonScenario.chooseOne => const PersonChoice(chosen: 0),
    PersonScenario.chooseMissed => const PersonChoice(chosen: 0, missed: true),
    _ => PersonChoice.initial([for (final f in _figures) f.box]),
  };

  Duration _position = _start;
  int _frame = 42;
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
  ) {
    // Everyone walks a little as the slider moves, so that another moment looks like one.
    final shift =
        0.08 * (_position - _start).inMilliseconds / _duration.inMilliseconds;
    final figures = [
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
    return ChoosePersonScreen(
      texts: texts,
      role: role,
      frame: DrawnFrame(figures: figures),
      aspectRatio: aspectRatio,
      people: [for (final figure in figures) figure.box],
      choice: _choice,
      onChoose: (index) => setState(() => _choice = _choice.chose(index)),
      onTapNobody: () => setState(() => _choice = _choice.tappedNobody()),
      position: _position,
      duration: _duration,
      onPositionChanged: (position) => setState(() {
        _position = position;
        _choice = _choice.moved();
      }),
      onConfirm: () {},
      onBack: widget.onBack,
    );
  }

  Widget _contact(PersonSelectionTexts texts) => ContactMomentScreen(
    texts: texts,
    role: VideoRole.personal,
    frame: DrawnFrame(
      figures: previewOnePerson,
      kick: _frame / (_frameCount - 1),
    ),
    aspectRatio: 3 / 4,
    frameIndex: _frame,
    frameCount: _frameCount,
    framesPerSecond: 30,
    cantTell: _cantTell,
    onFrameChanged: (frame) => setState(() => _frame = frame),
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
        onBack: widget.onBack,
      );
}
