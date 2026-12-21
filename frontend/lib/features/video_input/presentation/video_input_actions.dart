import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';

/// Everything the view can ask for. The real screen wires it to the controller; the debug
/// gallery passes no-ops, so the same widgets render synthetic states without a session.
class VideoInputActions {
  const VideoInputActions({
    required this.pick,
    required this.remove,
    required this.dismissFailure,
    required this.acknowledgeRights,
    required this.confirmRecovered,
    required this.setAnswer,
    required this.setAngle,
    required this.setFoot,
    required this.setConsent,
    required this.prepare,
  });

  /// Called after the rights sheet was confirmed.
  final void Function(VideoRole role) pick;
  final void Function(VideoRole role) remove;
  final void Function(VideoRole role) dismissFailure;
  final void Function(VideoRole role) acknowledgeRights;
  final void Function(VideoRole from, VideoRole to) confirmRecovered;
  final void Function(VideoRole role, Question question, Answer answer)
  setAnswer;
  final void Function(Answer answer) setAngle;
  final void Function(DominantFoot foot) setFoot;
  final void Function(bool granted) setConsent;
  final void Function() prepare;

  static final VideoInputActions none = VideoInputActions(
    pick: (_) {},
    remove: (_) {},
    dismissFailure: (_) {},
    acknowledgeRights: (_) {},
    confirmRecovered: (_, _) {},
    setAnswer: (_, _, _) {},
    setAngle: (_) {},
    setFoot: (_) {},
    setConsent: (_) {},
    prepare: () {},
  );
}
