import 'dart:io';

import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());

  group('picking', () {
    test(
      'a picked clip is probed, validated and shows under its own role',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        final clip = w.state.personal.clip!;
        expect(clip.role, VideoRole.personal);
        expect(clip.validation.accepted, isTrue);
        expect(clip.rightsAcknowledgedAt, DateTime.utc(2026, 12, 18, 9));
        expect(w.state.personal.activity, SlotActivity.idle);
        expect(w.state.reference.clip, isNull);
      },
    );

    test(
      'without a rights acknowledgement the picker is never opened',
      () async {
        await pickClip(w, VideoRole.reference, 'r', rights: false);
        expect(w.picker.calls, isEmpty);
        expect(w.state.reference.clip, isNull);
      },
    );

    test('cancelling is not an error and keeps the earlier clip', () async {
      await pickClip(w, VideoRole.personal, 'a');
      final first = w.state.personal.clip!;
      final future = w.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      w.picks.last.$2.complete(const PickCancelled());
      await future;
      expect(w.state.personal.clip, same(first));
      expect(w.state.personal.failure, isNull);
      expect(w.state.personal.activity, SlotActivity.idle);
      expect(w.files.releasedClips, isEmpty);
    });

    test('double tap opens the picker once', () async {
      final a = w.controller.pick(VideoRole.personal, rightsAcknowledged: true);
      final b = w.controller.pick(VideoRole.personal, rightsAcknowledged: true);
      await pumpEventQueue();
      expect(w.picker.calls, [VideoRole.personal]);
      w.picks.single.$2.complete(const PickCancelled());
      await Future.wait([a, b]);
    });

    test(
      'the two slots can be busy at once and do not block each other',
      () async {
        final a = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        final b = w.controller.pick(
          VideoRole.reference,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        expect(w.picker.calls.toSet(), {
          VideoRole.personal,
          VideoRole.reference,
        });
        for (final p in w.picks) {
          p.$2.complete(const PickCancelled());
        }
        await Future.wait([a, b]);
      },
    );

    test('a picker failure keeps the earlier clip and says why', () async {
      await pickClip(w, VideoRole.personal, 'a');
      final future = w.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      w.picks.last.$2.complete(const PickFailed(RejectionReason.accessDenied));
      await future;
      expect(w.state.personal.clip, isNotNull);
      expect(w.state.personal.failure, RejectionReason.accessDenied);
    });
  });

  group('replacing and removing', () {
    test(
      'a replacement drops the old clip, its answers and its files',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        w.controller.setAnswer(
          VideoRole.personal,
          Question.fullBody,
          Answer.yes,
        );
        w.controller.setAngleSimilar(Answer.yes);
        final old = w.state.personal.clip!;
        await pickClip(w, VideoRole.personal, 'b');
        final fresh = w.state.personal.clip!;
        expect(fresh.id, isNot(old.id));
        expect(fresh.answers.fullBody, isNull);
        expect(w.state.session.angleSimilar, isNull);
        expect(w.files.releasedClips, [old.id]);
      },
    );

    // Changed by Prompt 08 (B1): the old clip used to be dropped here.
    test(
      'replacing a good clip with an unreadable file keeps it and says why',
      () async {
        await pickClip(w, VideoRole.reference, 'a');
        final kept = w.state.reference.clip!.id;
        await pickClip(
          w,
          VideoRole.reference,
          'b',
          outcome: const ProbeFailed(RejectionReason.notAVideo),
        );
        expect(w.state.reference.clip!.id, kept);
        expect(w.state.reference.failure, RejectionReason.notAVideo);
        expect(w.state.reference.unresolvedReplacement, isTrue);
        expect(w.files.releasedMedia, contains('/cache/b.mp4'));
        expect(w.files.releasedMedia, isNot(contains('/cache/a.mp4')));
        expect(w.files.releasedClips, isEmpty);
      },
    );

    test(
      'a clip over the limit is kept as a rejected clip with the reason',
      () async {
        await pickClip(
          w,
          VideoRole.personal,
          'big',
          outcome: good(durationMs: 60001),
        );
        final clip = w.state.personal.clip!;
        expect(clip.rejected, isTrue);
        expect(clip.validation.rejections, [RejectionReason.durationExceeded]);
        expect(
          w.state.blockers.map((b) => b.issue),
          contains(ReadinessIssue.clipRejected),
        );
      },
    );

    test('after a failure the user can pick again', () async {
      await pickClip(
        w,
        VideoRole.personal,
        'bad',
        outcome: const ProbeFailed(RejectionReason.corruptFile),
      );
      await pickClip(w, VideoRole.personal, 'ok');
      expect(w.state.personal.clip, isNotNull);
      expect(w.state.personal.failure, isNull);
    });

    test('removing a clip releases its files and clears the slot', () async {
      await pickClip(w, VideoRole.personal, 'a');
      final id = w.state.personal.clip!.id;
      await w.controller.remove(VideoRole.personal);
      expect(w.state.personal.clip, isNull);
      expect(w.files.releasedClips, [id]);
    });

    test('removing both clips returns to the empty session', () async {
      await pickClip(w, VideoRole.personal, 'a');
      await pickClip(w, VideoRole.reference, 'b');
      await w.controller.remove(VideoRole.personal);
      await w.controller.remove(VideoRole.reference);
      expect(w.state.personal.clip, isNull);
      expect(w.state.reference.clip, isNull);
      expect(w.files.releasedClips, hasLength(2));
    });
  });

  group('asynchronous results arriving in the wrong order', () {
    test('metadata of one clip never lands on the other slot', () async {
      final a = w.controller.pick(VideoRole.personal, rightsAcknowledged: true);
      final b = w.controller.pick(
        VideoRole.reference,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      final personalPick = w.picks.firstWhere(
        (p) => p.$1 == VideoRole.personal,
      );
      final referencePick = w.picks.firstWhere(
        (p) => p.$1 == VideoRole.reference,
      );
      personalPick.$2.complete(Picked(media('mine')));
      referencePick.$2.complete(Picked(media('ref')));
      await pumpEventQueue();
      final mine = w.probes.firstWhere((p) => p.$1.contains('mine'));
      final ref = w.probes.firstWhere((p) => p.$1.contains('ref'));
      // The reference answers first, with a different duration.
      ref.$3.complete(good(durationMs: 20000));
      await pumpEventQueue();
      mine.$3.complete(good(durationMs: 8000));
      await Future.wait([a, b]);
      expect(w.state.personal.clip!.metadata.durationMs, 8000);
      expect(w.state.reference.clip!.metadata.durationMs, 20000);
    });

    test(
      'a result for a clip that was removed while probing is discarded',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.single.$2.complete(Picked(media('late')));
        await pumpEventQueue();
        await w.controller.remove(VideoRole.personal);
        w.probes.single.$3.complete(good());
        await future;
        expect(w.state.personal.clip, isNull);
        expect(w.files.releasedMedia, contains('/cache/late.mp4'));
      },
    );

    test(
      'leaving while the file is being read releases it and does not throw',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.single.$2.complete(Picked(media('gone')));
        await pumpEventQueue();
        w.sub.close();
        w.container.invalidate(videoInputControllerProvider);
        await pumpEventQueue();
        w.probes.single.$3.complete(good());
        await future;
        expect(w.files.releasedMedia, contains('/cache/gone.mp4'));
      },
    );
  });

  group('processing consent', () {
    test(
      'picking and probing need no consent, brightness is not measured',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        expect(w.probe.measured, isEmpty);
        expect(w.state.session.processingConsentAt, isNull);
      },
    );

    test(
      'granting consent measures brightness of the clips already chosen',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        expect(w.state.personal.analyzing, isTrue);
        w.brightness.single.$2.complete(0.4);
        await pumpEventQueue();
        expect(w.state.personal.analyzing, isFalse);
        expect(w.state.personal.clip!.measuredMeanLuma, 0.4);
      },
    );

    // Changed by Prompt 08 (B5): consent used to carry over to a clip chosen later.
    test(
      'a clip chosen after consent is not measured until asked again',
      () async {
        w.controller.setProcessingConsent(true);
        await pickClip(w, VideoRole.reference, 'a');
        await pumpEventQueue();
        expect(w.probe.measured, isEmpty);
        expect(w.state.session.processingConsentAt, isNull);
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        expect(w.probe.measured, ['/cache/a.mp4']);
      },
    );

    test(
      'withdrawing consent discards a measurement that is still running',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        w.controller.setProcessingConsent(false);
        w.brightness.single.$2.complete(0.4);
        await pumpEventQueue();
        expect(w.state.personal.clip!.measuredMeanLuma, isNull);
        expect(w.state.personal.analyzing, isFalse);
        expect(w.state.session.processingConsentAt, isNull);
      },
    );

    test(
      'withdrawing consent erases earlier measurements and the manifest',
      () async {
        await readyUp(w, luma: 0.5);
        expect(w.state.personal.clip!.measuredMeanLuma, 0.5);
        w.controller.prepare();
        expect(w.state.manifest, isNotNull);
        w.controller.setProcessingConsent(false);
        expect(w.state.personal.clip!.measuredMeanLuma, isNull);
        expect(w.state.manifest, isNull);
        expect(w.state.isReady, isFalse);
      },
    );

    test(
      'a measurement for a replaced clip does not touch the new clip',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        final stale = w.brightness.single.$2;
        await pickClip(w, VideoRole.personal, 'b');
        stale.complete(0.9);
        await pumpEventQueue();
        expect(w.state.personal.clip!.measuredMeanLuma, isNull);
      },
    );
  });

  group('preparing', () {
    test('with something missing there is no manifest, only reasons', () async {
      await pickClip(w, VideoRole.personal, 'a');
      final outcome = w.controller.prepare();
      expect(outcome, isA<SessionIncomplete>());
      expect(w.state.manifest, isNull);
      expect(w.state.showBlockers, isTrue);
      expect(
        w.state.blockers.map((b) => b.issue),
        containsAll([
          ReadinessIssue.clipMissing,
          ReadinessIssue.processingConsentMissing,
        ]),
      );
    });

    test(
      'a complete session produces a ready manifest and no network or job',
      () async {
        await readyUp(w);
        final manifest = readyManifest(w);
        expect(manifest.status, ManifestStatus.ready);
        expect(w.state.manifest, same(manifest));
        expect(w.state.showBlockers, isFalse);
      },
    );

    test('any later edit withdraws the manifest', () async {
      await readyUp(w);
      w.controller.prepare();
      w.controller.setDominantFoot(DominantFoot.left);
      expect(w.state.manifest, isNull);
    });

    test(
      'the clip resolver finds the file of a clip for the next step',
      () async {
        await readyUp(w);
        final manifest = readyManifest(w);
        final ref = w.controller.mediaFor(manifest.personal.clipId);
        expect(ref!.path, '/cache/mine.mp4');
        expect(w.controller.mediaFor('unknown-id'), isNull);
      },
    );

    test('a check still running keeps the session from being ready', () async {
      await readyUp(w);
      final future = w.controller.pick(
        VideoRole.reference,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      expect(w.state.checksRunning, isTrue);
      expect(w.controller.prepare(), isA<SessionIncomplete>());
      w.picks.last.$2.complete(const PickCancelled());
      await future;
    });
  });

  group('rights and lost picks', () {
    test(
      'a recovered pick needs its role before its rights can be confirmed',
      () async {
        w.picker.lost = Picked(media('lost'));
        final recovery = w.controller.recoverLostPick();
        await pumpEventQueue();
        w.probes.single.$3.complete(good());
        await recovery;
        final clip = w.state.personal.clip!;
        expect(clip.rightsAcknowledgedAt, isNull);
        expect(
          w.state.blockers.map((b) => b.issue),
          contains(ReadinessIssue.roleUnconfirmed),
        );
        w.controller.acknowledgeRights(VideoRole.personal);
        expect(
          w.state.personal.clip!.rightsAcknowledgedAt,
          isNull,
          reason: 'the role is still unknown',
        );
        await w.controller.confirmRecovered(
          VideoRole.personal,
          VideoRole.personal,
        );
        expect(w.state.personal.clip!.roleUnconfirmed, isFalse);
        expect(w.state.personal.clip!.rightsAcknowledgedAt, isNotNull);
      },
    );
  });

  group('a picker that fails while recovering', () {
    test('does not throw and leaves the slots empty', () async {
      final bad = _ThrowingRecoveryPicker();
      final container = ProviderContainer(
        overrides: [
          videoPickerProvider.overrideWithValue(bad),
          mediaProbeProvider.overrideWithValue(w.probe),
          clipFilesProvider.overrideWithValue(w.files),
        ],
      );
      addTearDown(container.dispose);
      container.listen(videoInputControllerProvider, (_, _) {});
      await container
          .read(videoInputControllerProvider.notifier)
          .recoverLostPick();
      expect(
        container.read(videoInputControllerProvider).personal.clip,
        isNull,
      );
    });
  });

  group('privacy', () {
    test('a whole two-clip flow opens no network connection', () async {
      final spy = _SpyOverrides();
      await HttpOverrides.runWithHttpOverrides(() async {
        await readyUp(w);
        w.controller.prepare();
      }, spy);
      expect(spy.created, 0);
    });

    test(
      'the manifest of a finished flow names no path or file name',
      () async {
        await readyUp(w);
        final text = readyManifest(w).toJson().toString();
        expect(text, isNot(contains('/cache')));
        expect(text, isNot(contains('.mp4')));
      },
    );
  });
}

class _ThrowingRecoveryPicker extends FakeVideoPicker {
  _ThrowingRecoveryPicker() : super(onPick: (_) async => const PickCancelled());

  @override
  Future<Picked?> recoverLostPick() async =>
      throw const FileSystemException('gone');
}

class _SpyOverrides extends HttpOverrides {
  int created = 0;
  @override
  HttpClient createHttpClient(SecurityContext? context) {
    created++;
    throw StateError('the video input flow must not open a network connection');
  }
}
