import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/data/video_player_probe.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

/// The cross-platform fallback probe (web, iOS) must follow the same port contract as the Android
/// one for the two things it can decide without a decoder: an oversized file is refused before
/// anything is opened, and a task that is already cancelled never starts.
void main() {
  const probe = VideoPlayerProbe();

  test(
    'a file over the limit is refused before a decoder is asked to open it',
    () async {
      final outcome = await probe.probe(
        const LocalMediaRef(
          path: '/never/opened.mp4',
          ownedByArty: false,
          sizeBytes: 100000001,
        ),
        clipId: 'c',
        maxSizeBytes: 100000000,
      );
      expect(outcome, isA<ProbeFailed>());
      expect((outcome as ProbeFailed).reason, RejectionReason.sizeExceeded);
    },
  );

  test(
    'a task that is already cancelled returns cancelled and opens nothing',
    () async {
      final token = CancelToken()..cancel();
      final outcome = await probe.probe(
        const LocalMediaRef(
          path: '/never/opened.mp4',
          ownedByArty: false,
          sizeBytes: 10,
        ),
        clipId: 'c',
        maxSizeBytes: 100000000,
        cancel: token,
      );
      expect(outcome, isA<ProbeCancelled>());
    },
  );

  test(
    'an empty file is still reported as empty, not as too large or cancelled',
    () async {
      final outcome = await probe.probe(
        const LocalMediaRef(
          path: '/never/opened.mp4',
          ownedByArty: false,
          sizeBytes: 0,
        ),
        clipId: 'c',
        maxSizeBytes: 100000000,
      );
      expect((outcome as ProbeFailed).reason, RejectionReason.emptyFile);
    },
  );
}
