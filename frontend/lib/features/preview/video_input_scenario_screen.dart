import 'package:arty/features/preview/video_input_scenarios.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_input_view.dart';
import 'package:material_ui/material_ui.dart';

/// Shows the real Video Input view in one synthetic state. Static on purpose: actions do
/// nothing, so reviewers see each state exactly as built, with no file, picker or network.
class VideoInputScenarioScreen extends StatelessWidget {
  const VideoInputScenarioScreen({super.key, required this.scenario});

  final VideoInputScenario scenario;

  @override
  Widget build(BuildContext context) => VideoInputView(
    state: videoInputScenarioState(scenario),
    limits: VideoInputLimits.defaults,
    actions: VideoInputActions.none,
    initialStep: videoInputScenarioStep(scenario),
  );
}
