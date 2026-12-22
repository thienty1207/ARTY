import 'dart:convert';

import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

/// PROMPT 06 / A2, B3. Reads of a manifest are judged by the limits they are given, and a
/// clip's list of rejection reasons must be exactly the set the metadata produces: not shorter,
/// not longer, not repeated and not made of reasons that do not apply.
final _now = DateTime.utc(2026, 12, 19, 8);

VideoMetadata _meta({
  int sizeBytes = 4000000,
  int? durationMs = 12000,
  bool hasVideoTrack = true,
  String? container = 'mp4',
}) => VideoMetadata(
  sizeBytes: sizeBytes,
  durationMs: durationMs,
  container: container,
  videoCodec: 'h264',
  width: 640,
  height: 360,
  rotationDegrees: 0,
  frameRate: 25,
  hasVideoTrack: hasVideoTrack,
  hasAudioTrack: false,
  decodeSupport: DecodeSupport.supported,
  source: MetadataSource.synthetic,
);

VideoClip _clip(
  VideoRole role,
  VideoMetadata m,
  VideoInputLimits limits, {
  bool answered = true,
}) => VideoClip(
  id: 'clip-${role.name}',
  role: role,
  metadata: m,
  validation: validateVideo(m, limits),
  answers: answered
      ? const QualityAnswers(
          singlePerson: Answer.yes,
          fullBody: Answer.yes,
          lighting: Answer.yes,
        )
      : const QualityAnswers(),
  rightsAcknowledgedAt: _now,
);

VideoInputSession _session(
  VideoMetadata personal,
  VideoMetadata reference,
  VideoInputLimits limits,
) => VideoInputSession(
  sessionId: 'session-1',
  dominantFoot: DominantFoot.right,
  personal: _clip(VideoRole.personal, personal, limits),
  reference: _clip(VideoRole.reference, reference, limits),
  processingConsentAt: _now,
  angleSimilar: Answer.yes,
);

Map<String, Object?> _json(VideoManifest m) =>
    jsonDecode(jsonEncode(m.toJson())) as Map<String, Object?>;

Map<String, Object?> _at(Map<String, Object?> json, String key) =>
    json[key]! as Map<String, Object?>;

void _setReasons(Map<String, Object?> json, String clip, List<String> reasons) {
  final validation = _at(_at(json, clip), 'validation');
  validation['rejection_reasons'] = reasons;
}

void _refuses(Map<String, Object?> json, {VideoInputLimits? limits}) => expect(
  () => limits == null
      ? VideoManifest.fromJson(json)
      : VideoManifest.fromJson(json, limits: limits),
  throwsA(isA<ManifestFormatException>()),
);

void main() {
  const defaults = VideoInputLimits.defaults;

  /// A rejected manifest whose reference clip has TWO reasons: size and duration.
  Map<String, Object?> twoReasons() {
    final s = _session(
      _meta(),
      _meta(sizeBytes: 150000000, durationMs: 61000),
      defaults,
    );
    final m = VideoManifest.build(s, defaults, now: _now)!;
    expect(m.status, ManifestStatus.rejected);
    expect(m.reference.rejections.toSet(), {
      RejectionReason.sizeExceeded,
      RejectionReason.durationExceeded,
    });
    return _json(m);
  }

  group('rejection reasons must be exactly the set the metadata gives', () {
    test('the honest manifest reads back', () {
      final back = VideoManifest.fromJson(twoReasons());
      expect(back.status, ManifestStatus.rejected);
      expect(back.reference.rejections, hasLength(2));
    });

    test('the same reason twice, hiding a missing one, is refused', () {
      // Same length as the truth, every element a valid reason: only the set tells it apart.
      final json = twoReasons();
      _setReasons(json, 'reference_video', [
        'duration_exceeded',
        'duration_exceeded',
      ]);
      _refuses(json);
    });

    test('a repeated reason added to the true set is refused', () {
      final json = twoReasons();
      _setReasons(json, 'reference_video', [
        'size_exceeded',
        'duration_exceeded',
        'duration_exceeded',
      ]);
      _refuses(json);
    });

    test('a missing reason is refused', () {
      final json = twoReasons();
      _setReasons(json, 'reference_video', ['duration_exceeded']);
      _refuses(json);
    });

    test('an extra reason that does not apply is refused', () {
      final json = twoReasons();
      _setReasons(json, 'reference_video', [
        'size_exceeded',
        'duration_exceeded',
        'codec_unsupported',
      ]);
      _refuses(json);
    });

    test('an unknown reason is refused', () {
      final json = twoReasons();
      _setReasons(json, 'reference_video', ['too_long']);
      _refuses(json);
    });

    test('a different reason of the same count is refused', () {
      final json = twoReasons();
      _setReasons(json, 'reference_video', ['size_exceeded', 'empty_file']);
      _refuses(json);
    });

    test('the same reasons in another order are the same facts', () {
      // Order carries no meaning; the set is what is checked.
      final json = twoReasons();
      _setReasons(json, 'reference_video', [
        'duration_exceeded',
        'size_exceeded',
      ]);
      expect(() => VideoManifest.fromJson(json), returnsNormally);
    });

    test('a rejected clip with no reasons is refused', () {
      final json = twoReasons();
      _at(_at(json, 'reference_video'), 'validation')['status'] = 'rejected';
      _setReasons(json, 'reference_video', []);
      _refuses(json);
    });

    test('an accepted clip whose metadata breaks a limit is refused', () {
      final json = twoReasons();
      // The clip is declared accepted with no reasons, but its numbers say otherwise.
      _at(_at(json, 'reference_video'), 'validation')['status'] = 'accepted';
      _setReasons(json, 'reference_video', []);
      _refuses(json);
    });

    test('a ready manifest that carries a rejected clip is refused', () {
      final ok = VideoManifest.build(
        _session(_meta(), _meta(), defaults),
        defaults,
        now: _now,
      )!;
      final json = _json(ok);
      _setReasons(json, 'personal_video', ['duration_exceeded']);
      _at(_at(json, 'personal_video'), 'validation')['status'] = 'rejected';
      _refuses(json);
    });

    test('a rejected manifest whose clips are both accepted is refused', () {
      final ok = VideoManifest.build(
        _session(_meta(), _meta(), defaults),
        defaults,
        now: _now,
      )!;
      final json = _json(ok)..['status'] = 'rejected';
      _refuses(json);
    });
  });

  group('the limits a manifest is read with', () {
    final strict = VideoInputLimits(
      maxDurationMs: 20000,
      maxSizeBytes: 10000000,
    );
    final generous = VideoInputLimits(
      maxDurationMs: 120000,
      maxSizeBytes: 500000000,
    );

    test('a manifest made under custom limits round-trips under them', () {
      // 30 s is fine under the generous limit, refused under the default one.
      final s = _session(_meta(durationMs: 90000), _meta(), generous);
      final m = VideoManifest.build(s, generous, now: _now)!;
      expect(m.status, ManifestStatus.ready);
      final back = VideoManifest.fromJson(_json(m), limits: generous);
      expect(back.status, ManifestStatus.ready);
      expect(back.personal.metadata.durationMs, 90000);
    });

    test('read with the default limits it is refused, not quietly kept', () {
      final s = _session(_meta(durationMs: 90000), _meta(), generous);
      final json = _json(VideoManifest.build(s, generous, now: _now)!);
      _refuses(json); // default 60 s: the clip is not accepted by it
      _refuses(json, limits: strict);
    });

    test(
      'a rejection under strict limits reads back under the same limits',
      () {
        final s = _session(_meta(durationMs: 30000), _meta(), strict);
        final m = VideoManifest.build(s, strict, now: _now)!;
        expect(m.status, ManifestStatus.rejected);
        expect(m.personal.rejections, [RejectionReason.durationExceeded]);
        final back = VideoManifest.fromJson(_json(m), limits: strict);
        expect(back.personal.rejections, [RejectionReason.durationExceeded]);
      },
    );

    test('the same file read with the default limits says it is wrong', () {
      // Under the defaults 30 s is acceptable, so "duration_exceeded" does not match.
      final s = _session(_meta(durationMs: 30000), _meta(), strict);
      final json = _json(VideoManifest.build(s, strict, now: _now)!);
      _refuses(json);
      expect(
        () => VideoManifest.fromJson(json, limits: strict),
        returnsNormally,
      );
    });

    test('the size limit is honoured the same way', () {
      final s = _session(_meta(sizeBytes: 20000000), _meta(), strict);
      final m = VideoManifest.build(s, strict, now: _now)!;
      expect(m.personal.rejections, [RejectionReason.sizeExceeded]);
      final json = _json(m);
      expect(
        () => VideoManifest.fromJson(json, limits: strict),
        returnsNormally,
      );
      _refuses(json);
    });

    test(
      'limits are not carried by the manifest, so it cannot vouch for itself',
      () {
        final json = _json(
          VideoManifest.build(
            _session(_meta(), _meta(), defaults),
            defaults,
            now: _now,
          )!,
        );
        final text = jsonEncode(json);
        expect(text.contains('max_duration'), isFalse);
        expect(text.contains('max_size'), isFalse);
        expect(text.contains('limit'), isFalse);
      },
    );
  });

  group('the other ways a manifest can lie', () {
    Map<String, Object?> ready() => _json(
      VideoManifest.build(
        _session(_meta(), _meta(), defaults),
        defaults,
        now: _now,
      )!,
    );

    test('unsupported schema version', () {
      _refuses(ready()..['schema_version'] = 2);
      _refuses(ready()..['schema_version'] = '1');
    });

    test('missing rights or consent in a ready manifest', () {
      final noRights = ready();
      _at(noRights, 'personal_video')['rights_acknowledged_at'] = null;
      _refuses(noRights);
      final noConsent = ready();
      _at(noConsent, 'processing_consent')['granted_at'] = null;
      _refuses(noConsent);
      final noFoot = ready()..['dominant_foot'] = null;
      _refuses(noFoot);
    });

    test('missing or unsure required answers in a ready manifest', () {
      final missing = ready();
      _at(_at(missing, 'reference_video'), 'user_answers')['lighting'] = null;
      _refuses(missing);
      final unsure = ready();
      _at(_at(unsure, 'reference_video'), 'user_answers')['full_body'] =
          'unsure';
      _refuses(unsure);
    });

    test('invalid role, timestamp and metadata', () {
      final swapped = ready();
      final personal = _at(swapped, 'personal_video');
      swapped['personal_video'] = _at(swapped, 'reference_video');
      swapped['reference_video'] = personal;
      _refuses(swapped);
      _refuses(ready()..['created_at'] = '2026-12-19T08:00:00+07:00');
      _refuses(ready()..['created_at'] = 'yesterday');
      final noTrack = ready();
      _at(_at(noTrack, 'personal_video'), 'metadata')['has_video_track'] =
          false;
      _refuses(noTrack);
    });

    test('a manifest never carries a private path, name or uri', () {
      final text = jsonEncode(ready());
      for (final word in ['/storage', '/data/', 'content:', 'file:', 'blob:']) {
        expect(text.contains(word), isFalse, reason: word);
      }
    });
  });
}
