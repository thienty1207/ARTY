import 'package:arty/core/router/app_router.dart' show NotFoundScreen;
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
      // An unknown name must not silently show some other state.
      final scenario = PreviewScenario.values
          .where((candidate) => candidate.name == name)
          .firstOrNull;
      if (scenario == null) return const NotFoundScreen();
      return StateScenarioScreen(scenario: scenario);
    },
  ),
];
