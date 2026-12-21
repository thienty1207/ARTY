import 'dart:math';

import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

/// PROMPT 08 / B1, B5, B8. Replacing a video, the consent that belongs to the pair, and the
/// facts that must hold at every moment whatever order things happen in.

/// A pick that is still running: awaiting the record does not await the pick.
typedef _Running = ({Future<void> done});

/// Starts a replacement and leaves the picker open.
Future<_Running> _open(World w, VideoRole role) async {
  final future = w.controller.pick(role, rightsAcknowledged: true);
  await pumpEventQueue();
  return (done: future);
}

/// Picker returns [media] and the probe is left running.
Future<_Running> _probing(World w, VideoRole role, LocalMediaRef file) async {
  final running = await _open(w, role);
  w.picks.last.$2.complete(Picked(file));
  await pumpEventQueue();
  return running;
}

void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());

  /// What must be true whatever happened.
  void expectConsistent(VideoInputState s, String when) {
    final manifest = s.manifest;
    if (s.clipsChanging) {
      expect(
        manifest?.status,
        isNot(ManifestStatus.ready),
        reason: '$when: ready while a video is being chosen or read',
      );
    }
    if (manifest != null) {
      expect(
        manifest.personal.clipId,
        s.session.personal?.id,
        reason: '$when: manifest describes a clip that is gone',
      );
      expect(manifest.reference.clipId, s.session.reference?.id, reason: when);
    }
    if (manifest?.status == ManifestStatus.ready) {
      expect(s.unresolvedReplacements, isEmpty, reason: when);
      expect(s.session.processingConsentAt, isNotNull, reason: when);
    }
    for (final role in VideoRole.values) {
      final clip = s.slot(role).clip;
      expect(clip, same(s.session.clipFor(role)), reason: '$when: two truths');
      if (s.session.processingConsentAt == null) {
        expect(
          clip?.measuredMeanLuma,
          isNull,
          reason: '$when: a measurement outlived its consent',
        );
      }
    }
  }

  for (final role in VideoRole.values) {
    group('B1: replacing the ${role.name} video', () {
      late String kept;
      late String keptPath;

      setUp(() async {
        await readyUp(w, luma: 0.5);
        readyManifest(w);
        kept = w.state.slot(role).clip!.id;
        keptPath = w.state.slot(role).clip!.media!.path;
      });

      /// The old clip is still there, with its answers and file.
      void expectOldKept() {
        final clip = w.state.slot(role).clip!;
        expect(clip.id, kept);
        expect(clip.answers.complete, isTrue);
        expect(w.files.releasedMedia, isNot(contains(keptPath)));
      }

      void expectUnresolved(RejectionReason reason) {
        expectOldKept();
        expect(w.state.slot(role).failure, reason);
        expect(w.state.manifest, isNull);
        expect(w.controller.prepare(), isA<SessionIncomplete>());
        expect(
          w.state.blockers,
          contains(
            ReadinessBlocker(ReadinessIssue.replacementUnresolved, role),
          ),
        );
      }

      test('cancel leaves everything as it was', () async {
        final future = await _open(w, role);
        w.picks.last.$2.complete(const PickCancelled());
        await future.done;
        expectOldKept();
        expect(w.state.slot(role).failure, isNull);
        expect(w.state.session.processingConsentAt, isNotNull);
        expect(readyManifest(w).status, ManifestStatus.ready);
      });

      test('permission denied is reported and blocks ready', () async {
        final future = await _open(w, role);
        w.picks.last.$2.complete(
          const PickFailed(RejectionReason.accessDenied),
        );
        await future.done;
        expectUnresolved(RejectionReason.accessDenied);
        // The pair did not change, so the consent for it stands.
        expect(w.state.session.processingConsentAt, isNotNull);
      });

      test('a picker that throws is the same as denied', () async {
        final future = await _open(w, role);
        w.picks.last.$2.completeError(StateError('/private/path'));
        await future.done;
        expectUnresolved(RejectionReason.accessDenied);
      });

      test('a file that cannot be read keeps the old clip', () async {
        final future = await _probing(w, role, media('broken'));
        w.probes.last.$3.complete(
          const ProbeFailed(RejectionReason.unreadable),
        );
        await future.done;
        expectUnresolved(RejectionReason.unreadable);
        expect(w.files.releasedMedia, contains('/cache/broken.mp4'));
      });

      test('a file over 100 MB is refused before it is read', () async {
        final probes = w.probes.length;
        final future = await _probing(
          w,
          role,
          const LocalMediaRef(
            path: '/cache/huge.mp4',
            ownedByArty: true,
            sizeBytes: 100000001,
          ),
        );
        await future.done;
        expect(w.probes, hasLength(probes));
        expectUnresolved(RejectionReason.sizeExceeded);
      });

      test('a clip over 60 s replaces the old one and is rejected', () async {
        final future = await _probing(w, role, media('long'));
        w.probes.last.$3.complete(good(durationMs: 61000));
        await future.done;
        final clip = w.state.slot(role).clip!;
        expect(clip.id, isNot(kept));
        expect(clip.rejected, isTrue);
        expect(w.state.manifest!.status, ManifestStatus.rejected);
        expect(w.state.session.processingConsentAt, isNull);
        expect(w.files.releasedMedia, contains(keptPath));
      });

      test('success resets what depended on the old pair', () async {
        await pickClip(w, role, 'next');
        final clip = w.state.slot(role).clip!;
        expect(clip.id, isNot(kept));
        expect(clip.answers.complete, isFalse);
        expect(clip.measuredMeanLuma, isNull);
        expect(w.state.session.processingConsentAt, isNull);
        expect(w.state.session.angleSimilar, isNull);
        expect(w.state.manifest, isNull);
        expectConsistent(w.state, 'after success');
      });

      test('a second tap while one is running is ignored', () async {
        final picks = w.picks.length;
        final future = await _open(w, role);
        await w.controller.pick(role, rightsAcknowledged: true);
        expect(w.picks, hasLength(picks + 1));
        w.picks.last.$2.complete(const PickCancelled());
        await future.done;
      });

      test('Prepare while the new file is being read gives nothing', () async {
        final future = await _probing(w, role, media('slow'));
        expect(w.state.manifest, isNull);
        final outcome = w.controller.prepare();
        expect(outcome, isA<SessionIncomplete>());
        expect(
          (outcome as SessionIncomplete).blockers.map((b) => b.issue),
          contains(ReadinessIssue.checksRunning),
        );
        expectConsistent(w.state, 'while probing');
        w.probes.last.$3.complete(good());
        await future.done;
      });

      test(
        'a brightness result of the old clip cannot reach the new one',
        () async {
          w.controller.setProcessingConsent(false);
          w.controller.setProcessingConsent(true);
          await pumpEventQueue();
          final stale = [
            for (final b in w.brightness)
              if (!b.$2.isCompleted) b,
          ];
          expect(stale, isNotEmpty);
          await pickClip(w, role, 'next');
          for (final item in stale) {
            item.$2.complete(0.01);
          }
          await pumpEventQueue();
          expect(w.state.slot(role).clip!.measuredMeanLuma, isNull);
          expectConsistent(w.state, 'after a late measurement');
        },
      );

      test('remove, then the late result of the replacement', () async {
        final future = await _probing(w, role, media('late'));
        await w.controller.remove(role);
        w.probes.last.$3.complete(good());
        await future.done;
        expect(w.state.slot(role).clip, isNull);
        expect(w.files.releasedMedia, contains('/cache/late.mp4'));
        expect(w.files.releasedMedia, contains(keptPath));
        expectConsistent(w.state, 'after remove');
      });

      test('leaving while the replacement is being read', () async {
        final future = await _probing(w, role, media('gone'));
        w.sub.close();
        w.container.invalidate(videoInputControllerProvider);
        await pumpEventQueue();
        w.probes.last.$3.complete(good());
        await future.done;
        expect(w.files.releasedMedia, contains('/cache/gone.mp4'));
        expect(w.files.releasedMedia, contains(keptPath));
      });

      test('trying again after a failure clears it', () async {
        var future = await _open(w, role);
        w.picks.last.$2.complete(
          const PickFailed(RejectionReason.accessDenied),
        );
        await future.done;
        await pickClip(w, role, 'next');
        expect(w.state.slot(role).failure, isNull);
        expect(w.state.slot(role).clip!.id, isNot(kept));
        expect(w.state.unresolvedReplacements, isEmpty);
      });

      test('cancelling the retry keeps the question open', () async {
        var future = await _open(w, role);
        w.picks.last.$2.complete(
          const PickFailed(RejectionReason.accessDenied),
        );
        await future.done;
        future = await _open(w, role);
        w.picks.last.$2.complete(const PickCancelled());
        await future.done;
        expectUnresolved(RejectionReason.accessDenied);
      });

      test('keeping the old clip on purpose restores a ready pair', () async {
        final future = await _open(w, role);
        w.picks.last.$2.complete(
          const PickFailed(RejectionReason.accessDenied),
        );
        await future.done;
        w.controller.dismissFailure(role);
        expectOldKept();
        expect(w.state.unresolvedReplacements, isEmpty);
        expect(w.state.manifest, isNull, reason: 'never built on its own');
        expect(readyManifest(w).status, ManifestStatus.ready);
      });
    });
  }

  group('B5: processing consent belongs to the pair', () {
    test('removing both clips leaves no consent', () async {
      await readyUp(w);
      await w.controller.remove(VideoRole.personal);
      await w.controller.remove(VideoRole.reference);
      expect(w.state.session.processingConsentAt, isNull);
    });

    test('a cancelled picker and a failed pick keep it', () async {
      await readyUp(w);
      for (final outcome in const [
        PickCancelled(),
        PickFailed(RejectionReason.accessDenied),
      ]) {
        final future = await _open(w, VideoRole.reference);
        w.picks.last.$2.complete(outcome);
        await future.done;
        expect(w.state.session.processingConsentAt, isNotNull);
      }
    });

    test('asking again measures the new pair, each clip once', () async {
      await readyUp(w, luma: 0.5);
      await pickClip(w, VideoRole.personal, 'next');
      final before = w.probe.measured.length;
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      expect(w.probe.measured.skip(before), [
        '/cache/next.mp4',
        '/cache/ref.mp4',
      ]);
    });

    test(
      'nothing is measured before the rights of that clip are given',
      () async {
        w.picker.lost = Picked(media('lost'));
        final recovery = w.controller.recoverLostPick();
        await pumpEventQueue();
        w.probes.single.$3.complete(good());
        await recovery;
        w.controller.setProcessingConsent(true);
        await pumpEventQueue();
        expect(w.probe.measured, isEmpty);
        await w.controller.confirmRecovered(
          VideoRole.personal,
          VideoRole.personal,
        );
        await pumpEventQueue();
        expect(w.probe.measured, ['/cache/lost.mp4']);
      },
    );
  });

  group('B5: a recovered pick', () {
    Future<void> recover() async {
      w.picker.lost = Picked(media('lost'));
      final recovery = w.controller.recoverLostPick();
      await pumpEventQueue();
      w.probes.last.$3.complete(good());
      await recovery;
    }

    test('assumes neither role nor rights, and can never be ready', () async {
      await recover();
      await pickClip(w, VideoRole.reference, 'ref');
      final clip = w.state.personal.clip!;
      expect(clip.roleUnconfirmed, isTrue);
      expect(clip.rightsAcknowledgedAt, isNull);
      expect(
        VideoManifest.build(
          w.state.session,
          w.controller.limits,
          now: DateTime.utc(2026),
        ),
        isNull,
      );
    });

    test('can be moved to the reference slot when it is free', () async {
      await recover();
      final id = w.state.personal.clip!.id;
      await w.controller.confirmRecovered(
        VideoRole.personal,
        VideoRole.reference,
      );
      expect(w.state.personal.clip, isNull);
      final clip = w.state.reference.clip!;
      expect(clip.id, id);
      expect(clip.role, VideoRole.reference);
      expect(clip.roleUnconfirmed, isFalse);
      expect(clip.rightsAcknowledgedAt, isNotNull);
      expect(w.files.releasedMedia, isEmpty);
      expectConsistent(w.state, 'after moving');
    });

    test('is not moved onto a slot that has a video', () async {
      await recover();
      await pickClip(w, VideoRole.reference, 'ref');
      await w.controller.confirmRecovered(
        VideoRole.personal,
        VideoRole.reference,
      );
      expect(w.state.personal.clip!.roleUnconfirmed, isTrue);
      expect(w.state.reference.clip!.media!.path, '/cache/ref.mp4');
    });
  });

  test('B8: random sequences of actions never break the facts', () async {
    final random = Random(8);
    final pending = <Future<void>>[];
    for (var step = 0; step < 600; step++) {
      final role = VideoRole.values[random.nextInt(2)];
      final action = random.nextInt(12);
      final openPicks = [
        for (final p in w.picks)
          if (!p.$2.isCompleted) p,
      ];
      final openProbes = [
        for (final p in w.probes)
          if (!p.$3.isCompleted) p,
      ];
      final openLuma = [
        for (final b in w.brightness)
          if (!b.$2.isCompleted) b,
      ];
      switch (action) {
        case 0:
          pending.add(w.controller.pick(role, rightsAcknowledged: true));
        case 1 when openPicks.isNotEmpty:
          openPicks[random.nextInt(openPicks.length)].$2.complete(switch (random
              .nextInt(4)) {
            0 => const PickCancelled(),
            1 => const PickFailed(RejectionReason.accessDenied),
            _ => Picked(media('v$step')),
          });
        case 2 when openProbes.isNotEmpty:
          openProbes[random.nextInt(openProbes.length)].$3.complete(
            switch (random.nextInt(5)) {
              0 => const ProbeFailed(RejectionReason.unreadable),
              1 => good(durationMs: 61000),
              _ => good(),
            },
          );
        case 3 when openLuma.isNotEmpty:
          openLuma[random.nextInt(openLuma.length)].$2.complete(
            random.nextDouble(),
          );
        case 4:
          pending.add(w.controller.remove(role));
        case 5:
          w.controller.setProcessingConsent(random.nextBool());
        case 6:
          for (final question in Question.values) {
            w.controller.setAnswer(role, question, Answer.yes);
          }
        case 7:
          w.controller.setAngleSimilar(Answer.yes);
        case 8:
          w.controller.setDominantFoot(DominantFoot.left);
        case 9:
          w.controller.dismissFailure(role);
        case 10:
          w.controller.prepare();
        default:
          break;
      }
      await pumpEventQueue(times: 3);
      expectConsistent(w.state, 'step $step, action $action');
    }
  });
}
