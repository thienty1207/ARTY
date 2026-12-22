import 'dart:convert';

import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

/// PROMPT 08 / B2, B3, B4. One domain check for writing and reading, judged by the limits it
/// is given.

const _limits = VideoInputLimits.defaults;
final _now = DateTime.utc(2026, 12, 21, 8);

VideoClip _clip(
  VideoRole role, {
  int durationMs = 12000,
  int sizeBytes = 4000000,
  Answer lighting = Answer.yes,
  double? luma,
  VideoInputLimits admittedWith = _limits,
}) {
  final metadata = syntheticMetadata(
    durationMs: durationMs,
    sizeBytes: sizeBytes,
  );
  return VideoClip(
    id: 'clip-${role.name}',
    role: role,
    metadata: metadata,
    validation: validateVideo(metadata, admittedWith),
    answers: QualityAnswers(
      singlePerson: Answer.yes,
      fullBody: Answer.yes,
      lighting: lighting,
    ),
    rightsAcknowledgedAt: _now,
    measuredMeanLuma: luma,
  );
}

VideoInputSession _session({
  VideoClip? personal,
  VideoClip? reference,
  bool consent = true,
  Answer angle = Answer.yes,
}) => VideoInputSession(
  sessionId: 'session-1',
  dominantFoot: DominantFoot.right,
  personal: personal ?? _clip(VideoRole.personal),
  reference: reference ?? _clip(VideoRole.reference),
  processingConsentAt: consent ? _now : null,
  angleSimilar: angle,
);

VideoManifest? _build(
  VideoInputSession s, [
  VideoInputLimits limits = _limits,
]) => VideoManifest.build(s, limits, now: _now);

/// A deep copy of a valid manifest, ready to be damaged.
Map<String, Object?> _json([VideoInputSession? s]) =>
    jsonDecode(jsonEncode(_build(s ?? _session())!.toJson()))
        as Map<String, Object?>;

Map<String, Object?> _video(
  Map<String, Object?> json, [
  String role = 'personal',
]) => json['${role}_video']! as Map<String, Object?>;

Map<String, String> _flag(
  String code, [
  String severity = 'warning',
  String source = 'user_reported',
]) => {'code': code, 'severity': severity, 'source': source};

void main() {
  group('B2: what is written is read back', () {
    test('ready, with a measurement and session flags', () {
      final built = _build(
        _session(
          personal: _clip(VideoRole.personal, luma: 0.05),
          angle: Answer.no,
        ),
      )!;
      final read = VideoManifest.fromJson(
        jsonDecode(jsonEncode(built.toJson())) as Map<String, Object?>,
      );
      expect(read.toJson(), built.toJson());
      expect(read.status, ManifestStatus.ready);
    });

    test('rejected, with its reasons, and it starts nothing', () {
      final s = _session(
        reference: _clip(VideoRole.reference, durationMs: 61000),
      );
      final built = _build(s)!;
      expect(built.status, ManifestStatus.rejected);
      expect(VideoManifest.fromJson(built.toJson()).toJson(), built.toJson());
      expect(assessSession(s, _limits, now: _now), isA<SessionRejected>());
    });

    test('a measurement without consent is not written', () {
      final built = _build(
        _session(
          personal: _clip(VideoRole.personal, luma: 0.5),
          reference: _clip(VideoRole.reference, durationMs: 61000),
          consent: false,
        ),
      )!;
      expect(built.personal.measuredMeanLuma, isNull);
    });

    for (final luma in [-0.1, 1.5, double.nan, double.infinity]) {
      test('a brightness of $luma is never written', () {
        expect(
          _build(_session(personal: _clip(VideoRole.personal, luma: luma))),
          isNull,
        );
      });
    }

    test('two clips with one id are never written', () {
      final twin = _clip(VideoRole.personal)
          .copyWith(role: VideoRole.reference);
      expect(_build(_session(reference: twin)), isNull);
    });
  });

  group('B2: a manifest that contradicts itself is refused', () {
    final damage = <String, void Function(Map<String, Object?>)>{
      'same clip_id twice': (j) =>
          _video(j, 'reference')['clip_id'] = _video(j)['clip_id'],
      'empty clip_id': (j) => _video(j)['clip_id'] = '',
      'a path as clip_id': (j) => _video(j)['clip_id'] = '/sdcard/me.mp4',
      'empty session_id': (j) => j['session_id'] = '',
      'role swapped': (j) => _video(j)['role'] = 'reference',
      'a flag the facts do not give': (j) =>
          _video(j)['quality_flags'] = [_flag('low_light_reported')],
      'a self-report called a measurement': (j) => _video(j)['quality_flags'] =
          [_flag('low_light_reported', 'warning', 'measured')],
      'a flag of another severity': (j) =>
          _video(j)['quality_flags'] = [_flag('low_light_reported', 'info')],
      'consent missing': (j) =>
          (j['processing_consent']! as Map)['granted_at'] = null,
      'rights missing': (j) => _video(j)['rights_acknowledged_at'] = null,
      'brightness out of range': (j) => _video(j)['measured_brightness'] = {
        'mean_luma': 1.2,
        'method': kBrightnessMethod,
      },
      'brightness without a method': (j) =>
          _video(j)['measured_brightness'] = {'mean_luma': 0.5},
      'brightness without a value': (j) =>
          _video(j)['measured_brightness'] = {'method': kBrightnessMethod},
      'a dark measurement without its flag': (j) =>
          _video(j)['measured_brightness'] = {
            'mean_luma': 0.01,
            'method': kBrightnessMethod,
          },
      'a display size that does not follow': (j) =>
          (_video(j)['metadata']! as Map)['display_width'] = 9999,
      'an extra rejection reason': (j) => _video(j)['validation'] = {
        'status': 'rejected',
        'rejection_reasons': ['duration_exceeded'],
      },
      'a session flag about one clip': (j) =>
          j['session_quality_flags'] = [_flag('low_light_reported')],
      'two session flags': (j) => j['session_quality_flags'] = [
        _flag('angle_mismatch_reported'),
        _flag('angle_unsure_reported'),
      ],
      'a measured session flag': (j) => j['session_quality_flags'] = [
        _flag('angle_mismatch_reported', 'warning', 'measured'),
      ],
      'an unknown enum': (j) => j['status'] = 'maybe',
      'an unsupported schema': (j) => j['schema_version'] = 2,
      'a clip that is not an object': (j) => j['personal_video'] = 'clip',
      'a number where text belongs': (j) => _video(j)['clip_id'] = 7,
      'a list that is not one': (j) => _video(j)['quality_flags'] = 'none',
    };
    for (final MapEntry(:key, :value) in damage.entries) {
      test(key, () {
        final json = _json();
        value(json);
        expect(
          () => VideoManifest.fromJson(json),
          throwsA(isA<ManifestFormatException>()),
        );
      });
    }

    test('the error never repeats what the file said', () {
      final json = _json()..['skill'] = '/sdcard/DCIM/private.mp4';
      expect(
        () => VideoManifest.fromJson(json),
        throwsA(
          isA<ManifestFormatException>().having(
            (e) => e.toString(),
            'message',
            isNot(contains('private')),
          ),
        ),
      );
    });
  });

  group('B3: custom limits', () {
    for (final (limit, value, ok) in [
      (30000, 29999, true),
      (30000, 30000, true),
      (30000, 30001, false),
      (60000, 59999, true),
      (60000, 60000, true),
      (60000, 60001, false),
    ]) {
      test('a $value ms clip under a $limit ms maximum', () {
        final limits = VideoInputLimits(maxDurationMs: limit);
        final s = _session(
          personal: _clip(VideoRole.personal, durationMs: value),
        );
        final built = _build(s, limits)!;
        expect(
          built.status,
          ok ? ManifestStatus.ready : ManifestStatus.rejected,
        );
        expect(s.isReady(limits), ok);
        expect(
          VideoManifest.fromJson(built.toJson(), limits: limits).toJson(),
          built.toJson(),
        );
      });
    }

    for (final (bytes, ok) in [
      (99999999, true),
      (100000000, true),
      (100000001, false),
    ]) {
      test('a clip of $bytes bytes', () {
        final s = _session(
          personal: _clip(VideoRole.personal, sizeBytes: bytes),
        );
        expect(_build(s)!.status == ManifestStatus.ready, ok);
      });
    }

    test('admitted at 60 s, built and read at 30 s', () {
      final strict = VideoInputLimits(maxDurationMs: 30000);
      final s = _session(
        personal: _clip(VideoRole.personal, durationMs: 45000),
      );
      final built = _build(s, strict)!;
      expect(built.status, ManifestStatus.rejected);
      expect(built.personal.rejections, [RejectionReason.durationExceeded]);
      expect(
        VideoManifest.fromJson(built.toJson(), limits: strict).status,
        ManifestStatus.rejected,
      );
    });

    test('admitted at 30 s, built and read at 60 s', () {
      final strict = VideoInputLimits(maxDurationMs: 30000);
      final s = _session(
        personal: _clip(
          VideoRole.personal,
          durationMs: 45000,
          admittedWith: strict,
        ),
      );
      final built = _build(s)!;
      expect(built.status, ManifestStatus.ready);
      expect(built.personal.rejections, isEmpty);
      expect(VideoManifest.fromJson(built.toJson()).toJson(), built.toJson());
    });

    test('an unknown duration is never ready', () {
      final metadata = syntheticMetadata(durationMs: null);
      final unknown = VideoClip(
        id: 'clip-personal',
        role: VideoRole.personal,
        metadata: metadata,
        validation: validateVideo(metadata, _limits),
        rightsAcknowledgedAt: _now,
      );
      expect(
        _build(_session(personal: unknown))!.status,
        ManifestStatus.rejected,
      );
    });

    test('limits that make no sense cannot be built', () {
      for (final make in <VideoInputLimits Function()>[
        () => VideoInputLimits(maxDurationMs: 0),
        () => VideoInputLimits(maxSizeBytes: -1),
        () => VideoInputLimits(recommendedMinDurationMs: -1),
        () => VideoInputLimits(recommendedMaxDurationMs: 5000),
        () => VideoInputLimits(lowLightMeanLuma: 2),
      ]) {
        // PROMPT 09 / B3: was `AssertionError`; an assert is removed from a release build.
        expect(make, throwsArgumentError);
      }
    });
  });

  group('B4: Yes, No and Not sure stay apart', () {
    final expected = <Answer, QualityFlagCode?>{
      Answer.yes: null,
      Answer.no: QualityFlagCode.lowLightReported,
      Answer.unsure: QualityFlagCode.lowLightUnsureReported,
    };
    for (final mine in Answer.values) {
      for (final theirs in Answer.values) {
        for (final luma in [null, 0.05, 0.6]) {
          test('lighting ${mine.name}/${theirs.name}, measured $luma', () {
            final built = _build(
              _session(
                personal: _clip(VideoRole.personal, lighting: mine, luma: luma),
                reference: _clip(VideoRole.reference, lighting: theirs),
              ),
            )!;
            // Lighting never blocks, whatever the answer (SPEC-002).
            expect(built.status, ManifestStatus.ready);
            List<QualityFlagCode> codes(ManifestClip clip) => [
              for (final f in clip.flags) f.code,
            ];
            expect(codes(built.personal), [
              if (luma == 0.05) QualityFlagCode.lowLightMeasured,
              ?expected[mine],
            ]);
            expect(codes(built.reference), [?expected[theirs]]);
            for (final flag in [
              ...built.personal.flags,
              ...built.reference.flags,
            ]) {
              expect(
                flag.source,
                flag.code == QualityFlagCode.lowLightMeasured
                    ? FlagSource.measured
                    : FlagSource.userReported,
              );
            }
          });
        }
      }
    }
  });
}
