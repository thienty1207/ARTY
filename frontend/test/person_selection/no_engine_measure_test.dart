import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter_test/flutter_test.dart';

/// W44 for the whole measurement, not only for the reading of a picture.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test(
    'a build without the native engine ends the measurement as a fault of the '
    'app, not of the video',
    () async {
      // The real channel with nobody on the other side.
      final api = PoseSessionHostApi();
      final job = SessionClipMeasurer(PoseSessions(api), FollowingHere(api))
          .measure(
            MeasureRequest(
              path: 'clip.mp4',
              clipId: 'single',
              role: VideoRole.personal,
              choices: [PointChoice(0, x: 0.5, y: 0.45)],
            ),
          );

      final outcome = await job.outcome.timeout(const Duration(seconds: 5));

      expect(outcome, isA<ClipFailed>());
      final reason = unreadableReasonFor((outcome as ClipFailed).failure);
      expect(outcome.failure.code, 'engine_missing');
      expect(reason, UnreadableReason.appFault);
      expect(reason!.canReplace, isFalse);
    },
  );
}
