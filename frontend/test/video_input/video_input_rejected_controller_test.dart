import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

/// PROMPT 06 / B1 cases 1-11, one level below the screen: the same controller, with every
/// asynchronous answer under the test's control. The widget tests prove the screen reaches the
/// same states; these prove the ordering rules.
ProbeOutcome tooLong() => ProbeSucceeded(
  syntheticMetadata(durationMs: 61000),
  thumbnail: const ThumbnailRef(width: 90, height: 160, synthetic: true),
);

void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());

  test('1. nothing chosen: no manifest', () {
    expect(w.state.manifest, isNull);
  });

  test('2. one usable clip: no manifest', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    expect(w.state.manifest, isNull);
  });

  test('3. one refused clip: reason on its slot, no manifest', () async {
    await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
    expect(w.state.manifest, isNull);
    expect(w.state.session.personal, isNull, reason: 'nothing invented');
    expect(w.state.reference.clip!.validation.rejections, [
      RejectionReason.durationExceeded,
    ]);
  });

  test('4. a pair with one refused clip: rejected manifest, no job', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
    final m = w.state.manifest!;
    expect(m.status, ManifestStatus.rejected);
    expect(m.reference.rejections, [RejectionReason.durationExceeded]);
    expect(m.personal.rejections, isEmpty);
    expect(w.state.isReady, isFalse);
    // prepare() on this state still says "rejected" and never "ready".
    expect(w.controller.prepare(), isA<SessionRejected>());
  });

  test('6. a file that cannot be read gives no clip and no manifest', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    await pickClip(
      w,
      VideoRole.reference,
      'ref',
      outcome: const ProbeFailed(RejectionReason.unreadable),
    );
    expect(w.state.manifest, isNull);
    expect(w.state.session.reference, isNull);
    expect(w.state.reference.failure, RejectionReason.unreadable);
  });

  test(
    '7. replacing the refused clip with a usable one withdraws it',
    () async {
      await pickClip(w, VideoRole.personal, 'mine');
      await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
      expect(w.state.manifest?.status, ManifestStatus.rejected);
      await pickClip(w, VideoRole.reference, 'ref2');
      expect(w.state.manifest, isNull);
      expect(w.state.session.reference!.rejected, isFalse);
    },
  );

  test(
    '7b. while the replacement is still being chosen, the old verdict is '
    'withdrawn and a cancelled pick does not bring a stale clip back wrong',
    () async {
      await pickClip(w, VideoRole.personal, 'mine');
      await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
      final open = w.controller.pick(
        VideoRole.reference,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      expect(w.state.manifest, isNull, reason: 'picker open: nothing settled');
      w.picks.last.$2.complete(const PickCancelled());
      await open;
      // Cancelled: the refused clip is still there, so is its verdict.
      expect(w.state.manifest?.status, ManifestStatus.rejected);
    },
  );

  test('8. removing a clip invalidates the manifest', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
    await w.controller.remove(VideoRole.personal);
    expect(w.state.manifest, isNull);
    expect(w.state.session.personal, isNull);
    expect(w.files.releasedMedia, contains('/cache/mine.mp4'));
  });

  test('9. two usable clips without consent: not ready, no manifest', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    await pickClip(w, VideoRole.reference, 'ref');
    expect(w.state.manifest, isNull);
    final outcome = w.controller.prepare();
    expect(outcome, isA<SessionIncomplete>());
    expect(w.state.manifest, isNull);
  });

  test(
    '10. ready is only made by the final action, and no rejection stays',
    () async {
      await pickClip(w, VideoRole.personal, 'mine');
      await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
      expect(w.state.manifest?.status, ManifestStatus.rejected);
      await pickClip(w, VideoRole.reference, 'ref2');
      await readyUp(w);
      expect(
        w.state.manifest,
        isNull,
        reason: 'everything is in order but the user has not confirmed',
      );
      final manifest = readyManifest(w);
      expect(manifest.status, ManifestStatus.ready);
      expect(w.state.manifest?.status, ManifestStatus.ready);
    },
  );

  test('11. a late answer for a replaced clip changes nothing', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    // First reference pick: probe is left pending.
    final first = w.controller.pick(
      VideoRole.reference,
      rightsAcknowledged: true,
    );
    await pumpEventQueue();
    w.picks.last.$2.complete(Picked(media('old')));
    await pumpEventQueue();
    final oldProbe = w.probes.last;
    // The user removes it and picks another while the old probe is still running.
    await w.controller.remove(VideoRole.reference);
    await pickClip(w, VideoRole.reference, 'new');
    expect(w.state.session.reference, isNotNull);
    expect(w.state.manifest, isNull);
    final newId = w.state.session.reference!.id;
    // Now the old probe finally answers with a clip that would make the pair rejected.
    oldProbe.$3.complete(tooLong());
    await first;
    await pumpEventQueue();
    expect(w.state.session.reference!.id, newId);
    expect(w.state.session.reference!.rejected, isFalse);
    expect(
      w.state.manifest,
      isNull,
      reason: 'the stale result must not refuse',
    );
    expect(w.files.releasedMedia, contains('/cache/old.mp4'));
  });

  test('the rejected manifest follows the clip: a later brightness result is reflected in it', () async {
    await pickClip(w, VideoRole.personal, 'mine');
    await pickClip(w, VideoRole.reference, 'ref', outcome: tooLong());
    w.controller.setProcessingConsent(true);
    await pumpEventQueue();
    final before = w.state.manifest!;
    // Brightness of the usable clip arrives: the manifest now carries it, from a new clip value.
    for (final item in List.of(w.brightness)) {
      if (!item.$2.isCompleted) item.$2.complete(0.5);
    }
    await pumpEventQueue();
    final after = w.state.manifest!;
    expect(after.status, ManifestStatus.rejected);
    expect(after.personal.measuredMeanLuma, 0.5);
    expect(before.personal.measuredMeanLuma, isNull);
  });
}
