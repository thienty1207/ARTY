import 'dart:io';

import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

/// SPEC-002 acceptance T01-T03, driven through the controller with fake adapters (no real picker,
/// no native probe). The real-device counterparts are the Android integration tests.
class _NoNetwork extends HttpOverrides {
  int connections = 0;
  @override
  HttpClient createHttpClient(SecurityContext? context) {
    connections++;
    throw StateError('S002 must not open a network connection');
  }
}

void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());
  const limits = VideoInputLimits.defaults;

  test(
    'T01: two valid clips with rights and consent give a ready manifest',
    () async {
      await readyUp(w, luma: 0.5);
      final outcome = w.controller.prepare();
      expect(outcome, isA<SessionReady>());
      final manifest = (outcome as SessionReady).manifest;
      expect(manifest.status, ManifestStatus.ready);
      expect(manifest.personal.accepted && manifest.reference.accepted, isTrue);
      expect(manifest.personal.metadata.durationMs, 12000);
      expect(w.state.personal.clip!.thumbnail, isNotNull);
      expect(manifest.processingConsentAt, isNotNull);
    },
  );

  group(
    'T02: an unusable clip never becomes a ready manifest and starts nothing',
    () {
      final cases = <String, ProbeOutcome>{
        'fake video': const ProbeFailed(RejectionReason.notAVideo),
        'corrupted video': const ProbeFailed(RejectionReason.corruptFile),
        'empty file': const ProbeFailed(RejectionReason.emptyFile),
        'unreadable file': const ProbeFailed(RejectionReason.unreadable),
      };
      for (final e in cases.entries) {
        test(e.key, () async {
          await readyUp(w);
          await pickClip(w, VideoRole.reference, 'bad', outcome: e.value);
          expect(w.controller.prepare(), isA<SessionIncomplete>());
          expect(w.state.manifest, isNull);
          expect(w.state.reference.failure, (e.value as ProbeFailed).reason);
        });
      }

      final rejected = <String, ProbeOutcome>{
        'audio only': ProbeSucceeded(syntheticMetadata(hasVideoTrack: false)),
        'unsupported container': ProbeSucceeded(
          syntheticMetadata(container: 'avi'),
        ),
        'unsupported codec': ProbeSucceeded(
          syntheticMetadata(decode: DecodeSupport.unsupported),
        ),
        'duration exceeded': good(durationMs: 60001),
        'size exceeded': good(sizeBytes: 100000001),
      };
      for (final e in rejected.entries) {
        test(e.key, () async {
          await readyUp(w);
          await pickClip(w, VideoRole.reference, 'bad', outcome: e.value);
          final outcome = w.controller.prepare();
          expect(
            outcome,
            isA<SessionRejected>(),
            reason: 'both clips known, one rejected',
          );
          expect(outcome, isNot(isA<SessionReady>()));
          expect(
            (outcome as SessionRejected).manifest.reference.rejections,
            isNotEmpty,
          );
          expect(w.state.isReady, isFalse);
        });
      }

      test('a rejection produces no network connection and no job (nothing leaves the device)', () async {
        final spy = _NoNetwork();
        await HttpOverrides.runWithHttpOverrides(() async {
          await readyUp(w);
          await pickClip(
            w,
            VideoRole.reference,
            'bad',
            outcome: good(durationMs: 61000),
          );
          w.controller.prepare();
        }, spy);
        expect(spy.connections, 0);
      });
    },
  );

  group('T03-A: only the processing consent is missing', () {
    Future<void> everythingButConsent() async {
      await readyUp(w);
      w.controller.setProcessingConsent(false);
      await pumpEventQueue();
    }

    test(
      'it is not ready, says why, measures nothing and opens no connection',
      () async {
        final spy = _NoNetwork();
        await HttpOverrides.runWithHttpOverrides(() async {
          // Consent was never given in this run: build the same session without it.
          await pickClip(w, VideoRole.personal, 'mine');
          await pickClip(w, VideoRole.reference, 'ref');
          for (final role in VideoRole.values) {
            w.controller.setAnswer(role, Question.singlePerson, Answer.yes);
            w.controller.setAnswer(role, Question.fullBody, Answer.yes);
            w.controller.setAnswer(role, Question.lighting, Answer.yes);
          }
          w.controller.setAngleSimilar(Answer.yes);
          w.controller.setDominantFoot(DominantFoot.right);
          final outcome = w.controller.prepare();
          expect(outcome, isA<SessionIncomplete>());
          expect(
            (outcome as SessionIncomplete).blockers
                .map((b) => b.issue)
                .toList(),
            [ReadinessIssue.processingConsentMissing],
            reason: 'the consent is the only thing missing, and it is named',
          );
        }, spy);
        expect(w.state.manifest, isNull);
        expect(
          w.probe.measured,
          isEmpty,
          reason: 'brightness is content analysis: no consent, no frame',
        );
        expect(
          w.state.personal.analyzing || w.state.reference.analyzing,
          isFalse,
        );
        expect(spy.connections, 0);
      },
    );

    test('withdrawing the consent from a ready session turns it back into incomplete', () async {
      await everythingButConsent();
      final outcome = w.controller.prepare();
      expect(outcome, isA<SessionIncomplete>());
      expect(w.state.manifest, isNull);
    });
  });

  group('T03-B: one clip is not confirmed as full body', () {
    for (final role in VideoRole.values) {
      for (final answer in [Answer.no, Answer.unsure]) {
        test('${role.name} answers ${answer.name}', () async {
          await readyUp(w);
          w.controller.setAnswer(role, Question.fullBody, answer);
          final outcome = w.controller.prepare();
          expect(outcome, isA<SessionIncomplete>());
          final blockers = (outcome as SessionIncomplete).blockers;
          expect(
            blockers
                .where((b) => b.issue == ReadinessIssue.fullBodyNotConfirmed)
                .map((b) => b.role),
            [role],
            reason: 'names the clip that has the problem, and only that one',
          );
          // The statement comes from the user, and is marked so: never a detection.
          final flags = w.state.session.clipFor(role)!.flags(limits);
          final flag = flags.singleWhere(
            (f) =>
                f.code == QualityFlagCode.notFullBodyReported ||
                f.code == QualityFlagCode.fullBodyUnsureReported,
          );
          expect(flag.source, FlagSource.userReported);
          // The other clip is untouched.
          final other = role == VideoRole.personal
              ? VideoRole.reference
              : VideoRole.personal;
          expect(
            w.state.session
                .clipFor(other)!
                .flags(limits)
                .where((f) => f.source == FlagSource.userReported),
            isEmpty,
          );
          expect(w.state.manifest, isNull);
        });
      }
    }
  });
}
