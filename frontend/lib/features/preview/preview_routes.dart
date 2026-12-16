import 'package:arty/features/preview/preview_gallery_screen.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/state_probe_screen.dart';
import 'package:arty/features/preview/state_scenario_screen.dart';
import 'package:go_router/go_router.dart';

const String kPreviewGalleryPath = '/__preview/gallery';
const String kPreviewProbePath = '/__preview/probe';
String previewStatePath(PreviewScenario scenario) =>
    '/__preview/state/${scenario.name}';

List<RouteBase> buildPreviewRoutes() => [
  GoRoute(
    path: kPreviewGalleryPath,
    builder: (context, state) => const PreviewGalleryScreen(),
  ),
  GoRoute(
    path: kPreviewProbePath,
    builder: (context, state) => const StateProbeScreen(),
  ),
  GoRoute(
    path: '/__preview/state/:scenario',
    builder: (context, state) {
      final name = state.pathParameters['scenario'];
      final scenario = PreviewScenario.values.firstWhere(
        (candidate) => candidate.name == name,
        orElse: () => PreviewScenario.success,
      );
      return StateScenarioScreen(scenario: scenario);
    },
  ),
];
