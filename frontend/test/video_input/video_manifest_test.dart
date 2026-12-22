import 'dart:convert';
import 'dart:io';

import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

const limits = VideoInputLimits.defaults;
final t0 = DateTime.utc(2026, 12, 18, 9);
final t1 = DateTime.utc(2026, 12, 18, 9, 5);

VideoClip clip(
  VideoRole role, {
  required String id,
  VideoMetadata? metadata,
  double? luma,
}) {
  final m =
      metadata ??
      const VideoMetadata(
        sizeBytes: 28428,
        durationMs: 12000,
        container: 'mp4',
        videoCodec: 'h264',
        width: 640,
        height: 360,
        rotationDegrees: 90,
        frameRate: 25,
        hasVideoTrack: true,
        hasAudioTrack: false,
        bitDepth: 8,
        decodeSupport: DecodeSupport.supported,
        source: MetadataSource.androidNative,
      );
  return VideoClip(
    id: id,
    role: role,
    metadata: m,
    validation: validateVideo(m, limits),
    // A path, a file name and a thumbnail must never reach the manifest.
    media: const LocalMediaRef(
      path: '/storage/emulated/0/Movies/secret-name-of-me.mp4',
      ownedByArty: false,
    ),
    thumbnail: const ThumbnailRef(
      filePath: '/data/user/0/app.arty.arty/cache/thumb-secret.jpg',
      width: 270,
      height: 480,
    ),
    answers: const QualityAnswers(
      singlePerson: Answer.yes,
      fullBody: Answer.yes,
      lighting: Answer.yes,
    ),
    rightsAcknowledgedAt: t0,
    measuredMeanLuma: luma,
  );
}

VideoInputSession session({VideoClip? personal, VideoClip? reference}) =>
    VideoInputSession(
      sessionId: '0b0a7a2e-6f0e-4c2f-9d0e-5d7d1d6a1c11',
      dominantFoot: DominantFoot.right,
      personal:
          personal ??
          clip(
            VideoRole.personal,
            id: 'c1f1f4a0-0000-4000-8000-000000000001',
            luma: 0.42,
          ),
      reference:
          reference ??
          clip(VideoRole.reference, id: 'c1f1f4a0-0000-4000-8000-000000000002'),
      processingConsentAt: t0,
      angleSimilar: Answer.yes,
    );

Map<String, Object?> build(VideoInputSession s) =>
    VideoManifest.build(s, limits, now: t1)!.toJson();

void main() {
  final goldenFile = File('../tests/contract/video_manifest.v1.example.json');

  test('the ready manifest matches the committed v1 example byte for byte', () {
    final json = const JsonEncoder.withIndent('  ').convert(build(session()));
    expect(json, goldenFile.readAsStringSync().trim());
  });

  test('units and shape: bytes, ms, degrees, UTC ISO-8601, schema version', () {
    final json = build(session());
    expect(json['schema_version'], 1);
    expect(json['status'], 'ready');
    expect(json['skill'], 'shooting_basic');
    expect(json['dominant_foot'], 'right');
    expect(json['created_at'], '2026-12-18T09:05:00.000Z');
    final personal = json['personal_video']! as Map<String, Object?>;
    final meta = personal['metadata']! as Map<String, Object?>;
    expect(meta['size_bytes'], 28428);
    expect(meta['duration_ms'], 12000);
    expect(meta['rotation_degrees'], 90);
    expect((meta['display_width'], meta['display_height']), (360, 640));
    expect(meta['metadata_source'], 'android_native');
    final consent = json['processing_consent']! as Map<String, Object?>;
    expect(consent['cloud_processing'], false);
  });

  test('measured and user-reported statements keep their source', () {
    final json = build(session());
    final personal = json['personal_video']! as Map<String, Object?>;
    final brightness = personal['measured_brightness']! as Map<String, Object?>;
    expect(brightness['mean_luma'], 0.42);
    final answers = personal['user_answers']! as Map<String, Object?>;
    expect(answers['full_body'], 'yes');
    final reference = json['reference_video']! as Map<String, Object?>;
    expect(reference['measured_brightness'], isNull);
  });

  test(
    'nothing private is serialised: no path, file name, thumbnail or URI',
    () {
      final text = jsonEncode(build(session()));
      for (final secret in [
        'secret',
        '/storage',
        '/data/user',
        '.jpg',
        'thumb',
        'file:',
        'content:',
      ]) {
        expect(text, isNot(contains(secret)), reason: secret);
      }
    },
  );

  test('round trip: parse then serialise gives the same JSON', () {
    final json = build(session());
    final parsed = VideoManifest.fromJson(
      jsonDecode(jsonEncode(json)) as Map<String, Object?>,
    );
    expect(parsed.toJson(), json);
    expect(parsed.status, ManifestStatus.ready);
    expect(parsed.personal.metadata.durationMs, 12000);
  });

  test('an unfinished session produces no manifest', () {
    expect(
      VideoManifest.build(
        session().copyWith(clearProcessingConsent: true),
        limits,
        now: t1,
      ),
      isNull,
    );
  });

  test('a rejected clip gives a rejected manifest that lists the reasons', () {
    final tooBig = clip(
      VideoRole.reference,
      id: 'c1f1f4a0-0000-4000-8000-000000000002',
      metadata: const VideoMetadata(
        sizeBytes: 100000001,
        durationMs: 12000,
        container: 'mp4',
        width: 640,
        height: 360,
        frameRate: 25,
        hasVideoTrack: true,
        decodeSupport: DecodeSupport.supported,
        source: MetadataSource.androidNative,
      ),
    );
    final json = build(session(reference: tooBig));
    expect(json['status'], 'rejected');
    final ref = json['reference_video']! as Map<String, Object?>;
    final validation = ref['validation']! as Map<String, Object?>;
    expect(validation['status'], 'rejected');
    expect(validation['rejection_reasons'], ['size_exceeded']);
  });

  group('strict parsing', () {
    Map<String, Object?> valid() =>
        jsonDecode(jsonEncode(build(session()))) as Map<String, Object?>;

    test('an unknown schema version is refused', () {
      final json = valid()..['schema_version'] = 2;
      expect(
        () => VideoManifest.fromJson(json),
        throwsA(isA<ManifestFormatException>()),
      );
    });
    test('a missing required field is refused', () {
      for (final key in [
        'session_id',
        'skill',
        'dominant_foot',
        'personal_video',
        'reference_video',
        'processing_consent',
        'status',
        'created_at',
      ]) {
        final json = valid()..remove(key);
        expect(
          () => VideoManifest.fromJson(json),
          throwsA(isA<ManifestFormatException>()),
          reason: key,
        );
      }
    });
    test('an unknown status, role or enum value is refused', () {
      expect(
        () => VideoManifest.fromJson(valid()..['status'] = 'done'),
        throwsA(isA<ManifestFormatException>()),
      );
      expect(
        () => VideoManifest.fromJson(valid()..['dominant_foot'] = 'both'),
        throwsA(isA<ManifestFormatException>()),
      );
    });
    test('a wrong type is refused rather than coerced', () {
      final json = valid();
      final personal = Map<String, Object?>.from(
        json['personal_video']! as Map,
      );
      final meta = Map<String, Object?>.from(personal['metadata']! as Map)
        ..['duration_ms'] = '12000';
      personal['metadata'] = meta;
      json['personal_video'] = personal;
      expect(
        () => VideoManifest.fromJson(json),
        throwsA(isA<ManifestFormatException>()),
      );
    });
    test('a timestamp that is not UTC is refused', () {
      expect(
        () => VideoManifest.fromJson(
          valid()..['created_at'] = '2026-12-18T09:05:00+07:00',
        ),
        throwsA(isA<ManifestFormatException>()),
      );
    });
  });

  group('a manifest that contradicts itself is never taken for ready', () {
    Map<String, Object?> valid() =>
        jsonDecode(jsonEncode(build(session()))) as Map<String, Object?>;

    Map<String, Object?> clipOf(Map<String, Object?> json, String key) =>
        json[key]! as Map<String, Object?>;

    Map<String, Object?> edit(
      String clipKey,
      void Function(Map<String, Object?> clip) change,
    ) {
      final json = valid();
      change(clipOf(json, clipKey));
      return json;
    }

    void refuses(Map<String, Object?> json) => expect(
      () => VideoManifest.fromJson(json),
      throwsA(isA<ManifestFormatException>()),
    );

    test('ready with a rejected clip', () {
      refuses(
        edit('personal_video', (c) {
          c['validation'] = {
            'status': 'rejected',
            'rejection_reasons': ['duration_exceeded'],
          };
        }),
      );
    });

    test('ready although a clip is over the duration limit', () {
      refuses(
        edit('reference_video', (c) {
          (c['metadata']! as Map<String, Object?>)['duration_ms'] = 60001;
        }),
      );
    });

    test('ready although a clip is over the size limit', () {
      refuses(
        edit('personal_video', (c) {
          (c['metadata']! as Map<String, Object?>)['size_bytes'] = 100000001;
        }),
      );
    });

    test('ready without the rights acknowledgement of one clip', () {
      refuses(
        edit('reference_video', (c) => c['rights_acknowledged_at'] = null),
      );
    });

    test('ready with one clip not confirmed as full body', () {
      for (final answer in ['no', 'unsure']) {
        refuses(
          edit('personal_video', (c) {
            (c['user_answers']! as Map<String, Object?>)['full_body'] = answer;
          }),
        );
      }
    });

    test('ready with one clip not confirmed as a single person', () {
      refuses(
        edit('reference_video', (c) {
          (c['user_answers']! as Map<String, Object?>)['single_person'] = 'no';
        }),
      );
    });

    test('ready with an unanswered question', () {
      refuses(
        edit('personal_video', (c) {
          (c['user_answers']! as Map<String, Object?>)['lighting'] = null;
        }),
      );
    });

    test('ready without a processing consent or a dominant foot', () {
      refuses(valid()..['dominant_foot'] = null);
      final noConsent = valid();
      (noConsent['processing_consent']! as Map<String, Object?>)['granted_at'] =
          null;
      refuses(noConsent);
    });

    test('a consent that is not on-device only', () {
      final cloud = valid();
      (cloud['processing_consent']!
              as Map<String, Object?>)['cloud_processing'] =
          true;
      refuses(cloud);
      final scope = valid();
      (scope['processing_consent']! as Map<String, Object?>)['scope'] =
          'cloud_analysis';
      refuses(scope);
    });

    test('a skill that S002 does not support', () {
      refuses(valid()..['skill'] = 'dribbling');
    });

    test('rejected status with two accepted clips', () {
      refuses(valid()..['status'] = 'rejected');
    });

    test('reasons that do not follow from the metadata', () {
      refuses(
        edit('reference_video', (c) {
          c['validation'] = {
            'status': 'rejected',
            'rejection_reasons': ['codec_unsupported'],
          };
        })..['status'] = 'rejected',
      );
    });

    test('a genuine rejected manifest is accepted and stays rejected', () {
      final rejected = VideoManifest.build(
        session(
          reference: clip(
            VideoRole.reference,
            id: 'c1f1f4a0-0000-4000-8000-000000000002',
            metadata: const VideoMetadata(
              sizeBytes: 5000000,
              durationMs: 61000,
              container: 'mp4',
              videoCodec: 'h264',
              width: 640,
              height: 360,
              hasVideoTrack: true,
              decodeSupport: DecodeSupport.supported,
              source: MetadataSource.androidNative,
            ),
          ),
        ),
        limits,
        now: t1,
      )!;
      final again = VideoManifest.fromJson(
        jsonDecode(jsonEncode(rejected.toJson())) as Map<String, Object?>,
      );
      expect(again.status, ManifestStatus.rejected);
      expect(again.reference.rejections, [RejectionReason.durationExceeded]);
    });
  });
}
