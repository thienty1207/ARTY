import 'package:arty/core/router/app_router.dart' show NotFoundScreen;
import 'package:arty/features/preview/person_selection_scenario_screen.dart';
import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/preview/preview_gallery_screen.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/state_probe_screen.dart';
import 'package:arty/features/preview/state_scenario_screen.dart';
import 'package:arty/features/preview/video_input_scenario_screen.dart';
import 'package:arty/features/preview/video_input_scenarios.dart';
import 'package:flutter/foundation.dart' show ValueKey;
import 'package:go_router/go_router.dart';

const String kPreviewGalleryPath = '/__preview/gallery';
const String kPreviewProbePath = '/__preview/probe';
String previewVideoInputPath(VideoInputScenario scenario) =>
    '/__preview/video-input/${scenario.name}';

String previewStatePath(PreviewScenario scenario) =>
    '/__preview/state/${scenario.name}';
String previewPersonPath(PersonScenario scenario) =>
    '/__preview/person/${scenario.name}';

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
    path: '/__preview/video-input/:scenario',
    builder: (context, state) {
      final name = state.pathParameters['scenario'];
      final scenario = VideoInputScenario.values
          .where((candidate) => candidate.name == name)
          .firstOrNull;
      if (scenario == null) return const NotFoundScreen();
      return VideoInputScenarioScreen(scenario: scenario);
    },
  ),
  GoRoute(
    path: '/__preview/person/:scenario',
    builder: (context, state) {
      final name = state.pathParameters['scenario'];
      final scenario = PersonScenario.values
          .where((candidate) => candidate.name == name)
          .firstOrNull;
      if (scenario == null) return const NotFoundScreen();
      return PersonSelectionScenarioScreen(
        key: ValueKey(scenario),
        scenario: scenario,
        onBack: () => context.go(kPreviewGalleryPath),
      );
    },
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
