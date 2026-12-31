import 'package:arty/core/pose_trial.dart';
import 'package:arty/features/person_selection/presentation/trial_flow_screen.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/presentation/video_input_actions.dart';
import 'package:arty/features/video_input/presentation/video_input_view.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Route `/analysis/new`. Works on its own: it needs no debug gallery, no backend and no
/// network. Leaving the screen ends the session and releases its temporary files.
class VideoInputScreen extends ConsumerStatefulWidget {
  const VideoInputScreen({super.key});

  @override
  ConsumerState<VideoInputScreen> createState() => _VideoInputScreenState();
}

class _VideoInputScreenState extends ConsumerState<VideoInputScreen> {
  @override
  void initState() {
    super.initState();
    // Android may have ended the activity while the picker was open; the choice is waiting.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || kIsWeb) return;
      ref.read(videoInputControllerProvider.notifier).recoverLostPick();
    });
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(videoInputControllerProvider);
    final controller = ref.read(videoInputControllerProvider.notifier);
    // Opened from a tab, Back returns there. Opened by its address alone, it leads to Analyze.
    final alone = !(ModalRoute.of(context)?.impliesAppBarDismissal ?? false);
    final view = VideoInputView(
      state: state,
      history: ref.watch(flowHistoryProvider),
      onExit: alone ? () => context.go(AppTab.analyze.path) : null,
      limits: ref.watch(videoInputLimitsProvider),
      actions: VideoInputActions(
        pick: (role) => controller.pick(role, rightsAcknowledged: true),
        remove: controller.remove,
        dismissFailure: controller.dismissFailure,
        acknowledgeRights: controller.acknowledgeRights,
        confirmRecovered: controller.confirmRecovered,
        setAnswer: controller.setAnswer,
        setAngle: controller.setAngleSimilar,
        setFoot: controller.setDominantFoot,
        setConsent: controller.setProcessingConsent,
        prepare: controller.prepare,
      ),
    );
    return kTrialCanExist ? TrialKeeper(child: view) : view;
  }
}
