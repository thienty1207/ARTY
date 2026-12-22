import 'package:arty/features/video_input/application/video_input_controller.dart'
    show Question;
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

/// PROMPT 08. Each case states a behaviour the Owner's audit found missing. They were written
/// and run against commit 5514204 before any production code changed (RED), then kept.
///
/// Only the public API that already existed on 5514204 is used, so the file compiles there.

void main() {
  late World w;
  setUp(() => w = World());
  tearDown(() => w.dispose());

  Future<void> failReplacement(PickOutcome outcome) async {
    final future = w.controller.pick(
      VideoRole.personal,
      rightsAcknowledged: true,
    );
    await pumpEventQueue();
    w.picks.last.$2.complete(outcome);
    await future;
  }

  group('B1: a replacement that fails must not be forgotten', () {
    test('Prepare does not build a ready manifest from the old clip', () async {
      await readyUp(w);
      await failReplacement(const PickFailed(RejectionReason.accessDenied));
      final result = w.controller.prepare();
      expect(result, isNot(isA<SessionReady>()));
      expect(w.state.manifest, isNull);
    });

    test('a new file that cannot be read keeps the valid clip', () async {
      await readyUp(w);
      final kept = w.state.personal.clip!.id;
      final future = w.controller.pick(
        VideoRole.personal,
        rightsAcknowledged: true,
      );
      await Future<void>.delayed(Duration.zero);
      w.picks.last.$2.complete(Picked(media('broken')));
      await Future<void>.delayed(Duration.zero);
      w.probes.last.$3.complete(const ProbeFailed(RejectionReason.unreadable));
      await future;
      expect(w.state.personal.clip?.id, kept);
    });
  });

  group('B3: build and read use the limits they are given', () {
    test('a clip over the passed maximum is not ready', () async {
      await readyUp(w);
      final session = w.state.session;
      final stricter = VideoInputLimits(maxDurationMs: 8000);
      final built = VideoManifest.build(
        session,
        stricter,
        now: DateTime.utc(2026, 12, 21),
      );
      expect(built?.status, isNot(ManifestStatus.ready));
      if (built != null) {
        expect(
          () => VideoManifest.fromJson(built.toJson(), limits: stricter),
          returnsNormally,
        );
      }
    });
  });

  group('B2: a manifest that was tampered with is refused', () {
    Future<Map<String, Object?>> readyJson() async {
      await readyUp(w);
      return readyManifest(w).toJson();
    }

    test('two clips with the same clip_id', () async {
      final json = await readyJson();
      final personal = json['personal_video']! as Map<String, Object?>;
      final reference = json['reference_video']! as Map<String, Object?>;
      reference['clip_id'] = personal['clip_id'];
      expect(
        () => VideoManifest.fromJson(json),
        throwsA(isA<ManifestFormatException>()),
      );
    });

    test('a low light flag the answers do not support', () async {
      final json = await readyJson();
      (json['personal_video']! as Map<String, Object?>)['quality_flags'] = [
        {
          'code': 'low_light_reported',
          'severity': 'warning',
          'source': 'user_reported',
        },
      ];
      expect(
        () => VideoManifest.fromJson(json),
        throwsA(isA<ManifestFormatException>()),
      );
    });

    test('a self-report presented as a measurement', () async {
      final json = await readyJson();
      (json['personal_video']! as Map<String, Object?>)['quality_flags'] = [
        {
          'code': 'low_light_reported',
          'severity': 'warning',
          'source': 'measured',
        },
      ];
      expect(
        () => VideoManifest.fromJson(json),
        throwsA(isA<ManifestFormatException>()),
      );
    });
  });

  group('B4: Not sure is not No', () {
    test('an unsure answer does not report low light', () async {
      await readyUp(w);
      w.controller.setAnswer(
        VideoRole.personal,
        Question.lighting,
        Answer.unsure,
      );
      w.controller.setAnswer(VideoRole.reference, Question.lighting, Answer.no);
      List<String> codes(VideoClip clip) => [
        for (final flag in clip.flags(VideoInputLimits.defaults))
          flag.code.name,
      ];
      expect(
        codes(w.state.personal.clip!),
        isNot(contains('lowLightReported')),
      );
      expect(codes(w.state.reference.clip!), contains('lowLightReported'));
    });
  });

  group('B5: processing consent belongs to the pair it was given for', () {
    test('replacing a clip withdraws consent and measures nothing', () async {
      await readyUp(w);
      final measuredBefore = w.probe.measured.length;
      await pickClip(w, VideoRole.personal, 'another');
      await Future<void>.delayed(Duration.zero);
      expect(w.state.session.processingConsentAt, isNull);
      expect(w.probe.measured, hasLength(measuredBefore));
    });

    test('removing a clip withdraws consent', () async {
      await readyUp(w);
      await w.controller.remove(VideoRole.reference);
      expect(w.state.session.processingConsentAt, isNull);
    });
  });
}
