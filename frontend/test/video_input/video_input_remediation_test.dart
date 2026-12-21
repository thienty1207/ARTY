import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

/// Regression tests for the Codex review of SPEC-002 (PROMPT-05 phase A). Each test goes through
/// the controller the way the screen does: picker -> probe -> session -> manifest.
void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());

  group('A1 · consent withdrawal cancels the native work', () {
    test(
      'withdrawing consent mid-measurement cancels that task only',
      () async {
        await pickClip(w, VideoRole.personal, 'a');
        await pickClip(w, VideoRole.reference, 'b');
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        expect(w.probe.brightnessTokens, hasLength(2));
        final personal = w.probe.brightnessTokens[0]!;
        final reference = w.probe.brightnessTokens[1]!;
        w.controller.setProcessingConsent(false);
        expect(personal.isCancelled, isTrue);
        expect(reference.isCancelled, isTrue);
        // The late native answer must not bring the number back.
        w.brightness[0].$2.complete(0.4);
        w.brightness[1].$2.complete(0.4);
        await pumpEventQueue();
        expect(w.state.personal.clip!.measuredMeanLuma, isNull);
        expect(w.state.reference.clip!.measuredMeanLuma, isNull);
        expect(w.state.personal.analyzing, isFalse);
      },
    );

    test('withdraw then grant again: only the new task may deliver', () async {
      await pickClip(w, VideoRole.personal, 'a');
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      final first = w.probe.brightnessTokens.single!;
      w.controller.setProcessingConsent(false);
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      expect(first.isCancelled, isTrue);
      expect(w.probe.brightnessTokens, hasLength(2));
      final second = w.probe.brightnessTokens[1]!;
      expect(second.isCancelled, isFalse);
      w.brightness[0].$2.complete(0.9); // the cancelled task answers late
      w.brightness[1].$2.complete(0.3);
      await pumpEventQueue();
      expect(w.state.personal.clip!.measuredMeanLuma, 0.3);
      expect(w.state.personal.analyzing, isFalse);
    });

    test('rapid withdraw/grant cycles leave exactly one live task', () async {
      await pickClip(w, VideoRole.personal, 'a');
      for (var i = 0; i < 6; i++) {
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        w.controller.setProcessingConsent(false);
      }
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      final tokens = w.probe.brightnessTokens;
      expect(tokens.where((t) => !t!.isCancelled), hasLength(1));
      expect(tokens.last!.isCancelled, isFalse);
    });

    test('granting twice does not start a second measurement', () async {
      await pickClip(w, VideoRole.personal, 'a');
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      expect(
        w.probe.brightnessTokens.where((t) => !t!.isCancelled),
        hasLength(1),
      );
    });

    test('removing a clip cancels its measurement', () async {
      await pickClip(w, VideoRole.personal, 'a');
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      final token = w.probe.brightnessTokens.single!;
      await w.controller.remove(VideoRole.personal);
      expect(token.isCancelled, isTrue);
    });

    test('replacing a clip cancels the measurement of the old one', () async {
      await pickClip(w, VideoRole.personal, 'a');
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      final old = w.probe.brightnessTokens.single!;
      await pickClip(w, VideoRole.personal, 'b');
      expect(old.isCancelled, isTrue);
    });

    test(
      'removing a clip that is still being read cancels the probe',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.last.$2.complete(Picked(media('a')));
        await pumpEventQueue();
        final token = w.probe.probeTokens.single!;
        expect(token.isCancelled, isFalse);
        await w.controller.remove(VideoRole.personal);
        expect(token.isCancelled, isTrue);
        w.probes.single.$3.complete(
          good(),
        ); // the native reply comes after the cancel
        await future;
        expect(w.state.personal.clip, isNull);
        expect(w.files.releasedMedia, contains('/cache/a.mp4'));
      },
    );

    test('leaving the screen cancels every running task', () async {
      await pickClip(w, VideoRole.personal, 'a');
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      final future = w.controller.pick(
        VideoRole.reference,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      w.picks.last.$2.complete(Picked(media('b')));
      await pumpEventQueue();
      final luma = w.probe.brightnessTokens.single!;
      final probe = w.probe.probeTokens.last!;
      w.sub.close();
      w.container.invalidate(videoInputControllerProvider);
      await pumpEventQueue();
      expect(luma.isCancelled, isTrue);
      expect(probe.isCancelled, isTrue);
      w.probes.last.$3.complete(good());
      await future;
    });

    test('a probe that exceeds the backstop is cancelled and reported as timed out', () async {
      final slow = World(backstop: const Duration(milliseconds: 20));
      addTearDown(slow.dispose);
      final future = slow.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      slow.picks.last.$2.complete(Picked(media('a')));
      await future;
      expect(slow.probe.probeTokens.single!.isCancelled, isTrue);
      expect(slow.state.personal.failure, RejectionReason.timedOut);
      expect(slow.files.releasedMedia, contains('/cache/a.mp4'));
    });
  });

  group('review finding · a brightness measurement that hits the backstop', () {
    test('stops showing "measuring" and lets the user continue', () async {
      final slow = World(backstop: const Duration(milliseconds: 20));
      addTearDown(slow.dispose);
      await pickClip(slow, VideoRole.personal, 'a');
      slow.controller.setProcessingConsent(true);
      // The native measurement never answers; the controller's backstop fires.
      await Future<void>.delayed(const Duration(milliseconds: 80));
      await pumpEventQueue();
      expect(slow.probe.brightnessTokens.single!.isCancelled, isTrue);
      expect(slow.state.personal.analyzing, isFalse);
      expect(slow.state.checksRunning, isFalse);
      // The clip stays usable, only without a measured brightness (unknown, never 0).
      expect(slow.state.personal.clip, isNotNull);
      expect(slow.state.personal.clip!.measuredMeanLuma, isNull);
    });
  });

  group('A2 · a rejected pair produces a rejected manifest', () {
    test('a clip over the duration limit gives a rejected manifest with its reason', () async {
      await pickClip(w, VideoRole.personal, 'mine');
      await pickClip(
        w,
        VideoRole.reference,
        'ref',
        outcome: good(durationMs: 61000),
      );
      final outcome = w.controller.prepare();
      expect(outcome, isA<SessionRejected>());
      final manifest = (outcome as SessionRejected).manifest;
      expect(manifest.status, ManifestStatus.rejected);
      expect(manifest.personal.rejections, isEmpty);
      expect(manifest.reference.rejections, [RejectionReason.durationExceeded]);
      expect(w.state.manifest, same(manifest));
      expect(w.state.isReady, isFalse);
    });

    test(
      'a rejected pair never becomes ready, even with every other answer given',
      () async {
        await readyUp(w);
        await pickClip(
          w,
          VideoRole.reference,
          'big',
          outcome: good(durationMs: 60001),
        );
        final outcome = w.controller.prepare();
        expect(outcome, isNot(isA<SessionReady>()));
        expect(outcome, isA<SessionRejected>());
        expect(w.state.manifest!.status, ManifestStatus.rejected);
      },
    );

    test(
      'the rejected manifest names no path, file name or thumbnail',
      () async {
        await pickClip(w, VideoRole.personal, 'mine');
        await pickClip(
          w,
          VideoRole.reference,
          'ref',
          outcome: good(durationMs: 61000),
        );
        final text = (w.controller.prepare() as SessionRejected).manifest
            .toJson()
            .toString();
        expect(text, isNot(contains('/cache')));
        expect(text, isNot(contains('.mp4')));
        expect(text, isNot(contains('thumbnail')));
      },
    );

    test(
      'a rejected manifest survives a round trip and stays rejected',
      () async {
        await pickClip(w, VideoRole.personal, 'mine');
        await pickClip(
          w,
          VideoRole.reference,
          'ref',
          outcome: good(sizeBytes: 100000001),
        );
        final manifest = (w.controller.prepare() as SessionRejected).manifest;
        final again = VideoManifest.fromJson(manifest.toJson());
        expect(again.status, ManifestStatus.rejected);
        expect(again.reference.rejections, [RejectionReason.sizeExceeded]);
      },
    );

    test(
      'a file that cannot be read gives no clip and therefore no manifest',
      () async {
        await pickClip(w, VideoRole.personal, 'mine');
        await pickClip(
          w,
          VideoRole.reference,
          'ref',
          outcome: const ProbeFailed(RejectionReason.corruptFile),
        );
        expect(w.controller.prepare(), isA<SessionIncomplete>());
        expect(w.state.manifest, isNull);
        expect(w.state.reference.failure, RejectionReason.corruptFile);
      },
    );

    test('with one clip only, a rejection is still incomplete', () async {
      await pickClip(
        w,
        VideoRole.personal,
        'mine',
        outcome: good(durationMs: 61000),
      );
      expect(w.controller.prepare(), isA<SessionIncomplete>());
    });

    test('missing consent keeps a good pair from being ready', () async {
      await readyUp(w);
      w.controller.setProcessingConsent(false);
      final outcome = w.controller.prepare();
      expect(outcome, isA<SessionIncomplete>());
      expect(
        (outcome as SessionIncomplete).blockers.map((b) => b.issue),
        contains(ReadinessIssue.processingConsentMissing),
      );
      expect(
        w.probe.measured,
        hasLength(2),
      ); // only the earlier measurement; none after withdrawal
    });

    test(
      'editing after a rejected result rebuilds it from the new facts',
      () async {
        await pickClip(w, VideoRole.personal, 'mine');
        await pickClip(
          w,
          VideoRole.reference,
          'ref',
          outcome: good(durationMs: 61000),
        );
        w.controller.prepare();
        expect(w.state.manifest!.dominantFoot, isNull);
        w.controller.setDominantFoot(DominantFoot.left);
        // Never the old manifest: the pair is still refused, and it says what is now true.
        final m = w.state.manifest!;
        expect(m.status, ManifestStatus.rejected);
        expect(m.dominantFoot, DominantFoot.left);
        // Taking the refused clip away leaves nothing to describe.
        await w.controller.remove(VideoRole.reference);
        expect(w.state.manifest, isNull);
      },
    );
  });

  group('A4 · limits are checked before the file is read', () {
    Future<void> pickSize(int? size, {World? world}) async {
      final world0 = world ?? w;
      final future = world0.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      world0.picks.last.$2.complete(
        Picked(
          LocalMediaRef(
            path: '/cache/s.mp4',
            ownedByArty: true,
            sizeBytes: size,
          ),
        ),
      );
      await pumpEventQueue();
      if (world0.probes.isNotEmpty && !world0.probes.last.$3.isCompleted) {
        world0.probes.last.$3.complete(good());
      }
      await future;
    }

    test('an empty file is rejected without probing', () async {
      await pickSize(0);
      expect(w.probe.probed, isEmpty);
      expect(w.state.personal.failure, RejectionReason.emptyFile);
      expect(w.files.releasedMedia, contains('/cache/s.mp4'));
    });

    test(
      '100 000 001 bytes is rejected without probing, and the copy is released',
      () async {
        await pickSize(100000001);
        expect(w.probe.probed, isEmpty);
        expect(w.state.personal.failure, RejectionReason.sizeExceeded);
        expect(w.files.releasedMedia, contains('/cache/s.mp4'));
        expect(w.state.personal.clip, isNull);
      },
    );

    test('a very large file is rejected without probing', () async {
      await pickSize(8 * 1024 * 1024 * 1024);
      expect(w.probe.probed, isEmpty);
      expect(w.state.personal.failure, RejectionReason.sizeExceeded);
    });

    test('exactly 100 000 000 bytes is probed, and the limit travels with the call', () async {
      await pickSize(100000000);
      expect(w.probe.probed, hasLength(1));
      expect(w.probe.probeMaxSizes.single, 100000000);
      expect(w.state.personal.clip, isNotNull);
    });

    test('99 999 999 bytes is probed', () async {
      await pickSize(99999999);
      expect(w.probe.probed, hasLength(1));
    });

    test('an unknown size is probed: the native side measures it', () async {
      await pickSize(null);
      expect(w.probe.probed, hasLength(1));
    });

    test(
      'a size that changed after the pick is caught by the probe result',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.last.$2.complete(Picked(media('grew')));
        await pumpEventQueue();
        w.probes.single.$3.complete(good(sizeBytes: 100000001));
        await future;
        expect(w.state.personal.clip!.rejected, isTrue);
        expect(
          w.state.personal.clip!.validation.rejections,
          contains(RejectionReason.sizeExceeded),
        );
      },
    );

    test(
      'a file that is no longer reachable is reported, not hidden',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.last.$2.complete(Picked(media('gone')));
        await pumpEventQueue();
        w.probes.single.$3.complete(
          const ProbeFailed(RejectionReason.accessDenied),
        );
        await future;
        expect(w.state.personal.failure, RejectionReason.accessDenied);
        expect(w.files.releasedMedia, contains('/cache/gone.mp4'));
      },
    );
  });

  group('A5 · files and async safety', () {
    test(
      'two slots that share one file do not delete it from under each other',
      () async {
        await pickClip(w, VideoRole.personal, 'same');
        await pickClip(w, VideoRole.reference, 'same');
        await w.controller.remove(VideoRole.personal);
        expect(w.files.releasedMedia, isNot(contains('/cache/same.mp4')));
        await w.controller.remove(VideoRole.reference);
        expect(w.files.releasedMedia, contains('/cache/same.mp4'));
      },
    );

    test('a rejected clip does not keep its video copy', () async {
      await pickClip(
        w,
        VideoRole.personal,
        'long',
        outcome: good(durationMs: 61000),
      );
      expect(w.state.personal.clip!.rejected, isTrue);
      expect(w.files.releasedMedia, contains('/cache/long.mp4'));
      expect(w.state.personal.clip!.media, isNull);
    });

    test(
      'a late probe answer for a removed clip does not write state',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.last.$2.complete(Picked(media('a')));
        await pumpEventQueue();
        await w.controller.remove(VideoRole.personal);
        w.probes.single.$3.complete(good());
        await future;
        expect(w.state.personal.clip, isNull);
        expect(w.state.personal.activity, SlotActivity.idle);
      },
    );

    test(
      'answers that arrive after the screen is gone touch nothing',
      () async {
        final future = w.controller.pick(
          VideoRole.personal,
          rightsAcknowledged: true,
        );
        await pumpEventQueue();
        w.picks.last.$2.complete(Picked(media('a')));
        await pumpEventQueue();
        w.sub.close();
        w.container.invalidate(videoInputControllerProvider);
        await pumpEventQueue();
        w.probes.single.$3.complete(good());
        await future; // must not throw
        expect(w.files.releasedMedia, contains('/cache/a.mp4'));
      },
    );
  });
}
