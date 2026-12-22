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

/// PROMPT 09 / B4. While a failed replacement waits for the user's decision there is no
/// manifest at all, neither `ready` nor `rejected`, whatever else happens in between.

/// The one rule, read from the facts and not from the helper that implements it: a slot that
/// holds a video, is not working and still shows why the last attempt failed is undecided.
bool _undecided(SlotState slot) =>
    slot.clip != null && slot.failure != null && !slot.changing;

void _expectRule(VideoInputState s, String when) {
  if (VideoRole.values.any((role) => _undecided(s.slot(role)))) {
    expect(s.manifest, isNull, reason: '$when: a manifest during a decision');
  }
  final manifest = s.manifest;
  if (manifest != null) {
    expect(manifest.personal.clipId, s.session.personal?.id, reason: when);
    expect(manifest.reference.clipId, s.session.reference?.id, reason: when);
  }
}

/// Chooses both videos; the roles in [long] get a video over the 60 s limit.
Future<void> _pair(World w, {Set<VideoRole> long = const {}}) async {
  for (final role in VideoRole.values) {
    await pickClip(
      w,
      role,
      role.name,
      outcome: long.contains(role) ? good(durationMs: 61000) : null,
    );
  }
}

/// One way for the replacement of [role] to fail, run to its end.
typedef _Fail = Future<void> Function(World w, VideoRole role);

Future<void> _viaProbe(World w, VideoRole role, ProbeOutcome outcome) async {
  final future = w.controller.pick(role, rightsAcknowledged: true);
  await pumpEventQueue();
  w.picks.last.$2.complete(Picked(media('replacement-${role.name}')));
  await pumpEventQueue();
  w.probes.last.$3.complete(outcome);
  await future;
}

final _failures = <String, _Fail>{
  'the permission is denied': (w, role) async {
    final future = w.controller.pick(role, rightsAcknowledged: true);
    await pumpEventQueue();
    w.picks.last.$2.complete(const PickFailed(RejectionReason.accessDenied));
    await future;
  },
  'the picker throws': (w, role) async {
    final future = w.controller.pick(role, rightsAcknowledged: true);
    await pumpEventQueue();
    w.picks.last.$2.completeError(StateError('/private/path'));
    await future;
  },
  'the file is unreadable': (w, role) =>
      _viaProbe(w, role, const ProbeFailed(RejectionReason.unreadable)),
  'the file is not a video': (w, role) =>
      _viaProbe(w, role, const ProbeFailed(RejectionReason.notAVideo)),
  'the file is over 100 MB': (w, role) async {
    final future = w.controller.pick(role, rightsAcknowledged: true);
    await pumpEventQueue();
    w.picks.last.$2.complete(
      const Picked(
        LocalMediaRef(
          path: '/cache/huge.mp4',
          ownedByArty: true,
          sizeBytes: 100000001,
        ),
      ),
    );
    await future;
  },
};

const _pairs = <String, Set<VideoRole>>{
  'your video fine, reference too long': {VideoRole.reference},
  'your video too long, reference fine': {VideoRole.personal},
  'both too long': {VideoRole.personal, VideoRole.reference},
  'both fine': <VideoRole>{},
};

void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());

  for (final MapEntry(key: pairName, value: long) in _pairs.entries) {
    for (final role in VideoRole.values) {
      for (final MapEntry(key: failureName, value: fail) in _failures.entries) {
        test('$pairName; replacing ${role.name}: $failureName', () async {
          await _pair(w, long: long);
          final kept = w.state.slot(role).clip!.id;
          if (long.isNotEmpty) {
            expect(w.state.manifest?.status, ManifestStatus.rejected);
          }
          await fail(w, role);
          expect(w.state.slot(role).clip!.id, kept);
          expect(w.state.manifest, isNull);
          expect(w.state.unresolvedReplacements, {role});
          expect(
            w.state.blockers,
            contains(
              ReadinessBlocker(ReadinessIssue.replacementUnresolved, role),
            ),
          );
          expect(w.controller.prepare(), isA<SessionIncomplete>());
          expect(w.state.manifest, isNull, reason: 'Prepare gives nothing');
          _expectRule(w.state, 'after the failure');

          w.controller.dismissFailure(role); // "Keep current video"
          expect(w.state.unresolvedReplacements, isEmpty);
          if (long.isNotEmpty) {
            expect(w.state.manifest?.status, ManifestStatus.rejected);
          } else {
            expect(
              w.state.manifest,
              isNull,
              reason: 'ready is never automatic',
            );
          }
        });
      }
    }
  }

  group('after the failure, with a refused reference', () {
    setUp(() => _pair(w, long: {VideoRole.reference}));

    test('a probe that never answers is a failure too', () async {
      w.dispose();
      w = World(backstop: const Duration(milliseconds: 20));
      await _pair(w, long: {VideoRole.reference});
      final future = w.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      w.picks.last.$2.complete(Picked(media('stuck')));
      await future;
      expect(
        w.state.slot(VideoRole.personal).failure,
        RejectionReason.timedOut,
      );
      expect(w.state.manifest, isNull);
    });

    test('cancelling the next attempt leaves it open', () async {
      await _failures['the permission is denied']!(w, VideoRole.personal);
      final future = w.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      expect(w.state.manifest, isNull, reason: 'while picking');
      w.picks.last.$2.complete(const PickCancelled());
      await future;
      expect(w.state.manifest, isNull);
      expect(w.state.unresolvedReplacements, {VideoRole.personal});
    });

    test('a retry that fails leaves it open', () async {
      await _failures['the permission is denied']!(w, VideoRole.personal);
      await _failures['the file is unreadable']!(w, VideoRole.personal);
      expect(w.state.manifest, isNull);
      expect(w.state.unresolvedReplacements, {VideoRole.personal});
    });

    test('a retry that works is judged again', () async {
      await _failures['the file is unreadable']!(w, VideoRole.personal);
      await pickClip(w, VideoRole.personal, 'second');
      final manifest = w.state.manifest!;
      expect(manifest.status, ManifestStatus.rejected);
      expect(manifest.personal.clipId, w.state.session.personal!.id);
      expect(w.state.unresolvedReplacements, isEmpty);
    });

    test('removing the clip ends the decision', () async {
      await _failures['the file is unreadable']!(w, VideoRole.personal);
      await w.controller.remove(VideoRole.personal);
      expect(w.state.manifest, isNull);
      expect(w.state.unresolvedReplacements, isEmpty);
      expect(w.state.slot(VideoRole.personal).failure, isNull);
    });

    test('a refused video replaced by another refused one', () async {
      final before = w.state.session.reference!.id;
      await pickClip(
        w,
        VideoRole.reference,
        'also-long',
        outcome: good(durationMs: 75000),
      );
      final manifest = w.state.manifest!;
      expect(manifest.status, ManifestStatus.rejected);
      expect(manifest.reference.clipId, isNot(before));
      expect(manifest.reference.metadata.durationMs, 75000);
    });

    test('removing while the file is read, then the late answer', () async {
      final future = w.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await pumpEventQueue();
      w.picks.last.$2.complete(Picked(media('late')));
      await pumpEventQueue();
      await w.controller.remove(VideoRole.personal);
      w.probes.last.$3.complete(good());
      await future;
      expect(w.state.session.personal, isNull);
      expect(w.state.manifest, isNull);
    });

    test('a late brightness result does not rebuild the verdict', () async {
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      await _failures['the file is unreadable']!(w, VideoRole.personal);
      for (final item in List.of(w.brightness)) {
        if (!item.$2.isCompleted) item.$2.complete(0.4);
      }
      await pumpEventQueue();
      expect(w.state.session.personal!.measuredMeanLuma, 0.4);
      expect(w.state.manifest, isNull);
    });

    test('a question answered while undecided builds nothing', () async {
      await _failures['the file is unreadable']!(w, VideoRole.personal);
      w.controller.setAnswer(
        VideoRole.personal,
        Question.singlePerson,
        Answer.yes,
      );
      w.controller.setDominantFoot(DominantFoot.left);
      w.controller.setAngleSimilar(Answer.no);
      w.controller.setProcessingConsent(true);
      await pumpEventQueue();
      expect(w.state.manifest, isNull);
    });
  });

  test('a recovered pick moved onto a slot with an old failure is not '
      'treated as an unfinished replacement', () async {
    w.picker.lost = Picked(media('lost'));
    final recovery = w.controller.recoverLostPick();
    await pumpEventQueue();
    w.probes.last.$3.complete(good());
    await recovery;
    // The reference attempt fails and leaves its message on the empty reference slot.
    await _failures['the file is unreadable']!(w, VideoRole.reference);
    expect(w.state.reference.failure, RejectionReason.unreadable);
    // "This is the reference video": the recovered clip moves there.
    await w.controller.confirmRecovered(
      VideoRole.personal,
      VideoRole.reference,
    );
    expect(w.state.reference.clip!.role, VideoRole.reference);
    expect(w.state.reference.failure, isNull);
    expect(w.state.unresolvedReplacements, isEmpty);
  });

  test('random sequences keep the rule (several seeds)', () async {
    for (final seed in [9, 90, 909]) {
      final w = World();
      addTearDown(w.dispose);
      final random = Random(seed);
      final pending = <Future<void>>[];
      for (var step = 0; step < 500; step++) {
        final role = VideoRole.values[random.nextInt(2)];
        final action = random.nextInt(11);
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
          case 0 || 1:
            pending.add(w.controller.pick(role, rightsAcknowledged: true));
          case 2 when openPicks.isNotEmpty:
            openPicks[random.nextInt(openPicks.length)].$2.complete(
              switch (random.nextInt(4)) {
                0 => const PickCancelled(),
                1 => const PickFailed(RejectionReason.accessDenied),
                _ => Picked(media('s$seed-$step')),
              },
            );
          case 3 when openProbes.isNotEmpty:
            openProbes[random.nextInt(openProbes.length)].$3.complete(
              switch (random.nextInt(4)) {
                0 => const ProbeFailed(RejectionReason.unreadable),
                1 || 2 => good(durationMs: 61000),
                _ => good(),
              },
            );
          case 4 when openLuma.isNotEmpty:
            openLuma[random.nextInt(openLuma.length)].$2.complete(
              random.nextDouble(),
            );
          case 5:
            pending.add(w.controller.remove(role));
          case 6:
            w.controller.setProcessingConsent(random.nextBool());
          case 7:
            w.controller.dismissFailure(role);
          case 8:
            w.controller.prepare();
          case 9:
            for (final question in Question.values) {
              w.controller.setAnswer(role, question, Answer.yes);
            }
          default:
            w.controller.setDominantFoot(DominantFoot.right);
        }
        await pumpEventQueue(times: 3);
        _expectRule(w.state, 'seed $seed step $step action $action');
      }
    }
  });
}
