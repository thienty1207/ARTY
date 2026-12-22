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

/// PROMPT 09 / B1, B2, B5. What a manifest may say: metadata that can exist, instants that
/// exist, and a measurement only where the user gave both the rights and the consent.

final _limits = VideoInputLimits.defaults;
final _now = DateTime.utc(2026, 12, 22, 8);

/// The committed contract example, fresh for every test so it can be damaged freely.
Map<String, Object?> _golden() => jsonDecode(
  File('../tests/contract/video_manifest.v1.example.json').readAsStringSync(),
) as Map<String, Object?>;

Map<String, Object?> _clipJson(Map<String, Object?> json, String role) =>
    json['${role}_video']! as Map<String, Object?>;

Map<String, Object?> _meta(
  Map<String, Object?> json, [
  String role = 'personal',
]) => _clipJson(json, role)['metadata']! as Map<String, Object?>;

VideoManifest _read(Map<String, Object?> json) =>
    VideoManifest.fromJson(json, limits: _limits);

final _refused = throwsA(isA<ManifestFormatException>());

/// The golden file stores a 640x360 frame; [degrees] decides what is shown.
void _rotate(Map<String, Object?> json, Object? degrees) {
  final meta = _meta(json);
  meta['rotation_degrees'] = degrees;
  final quarter = degrees == 90 || degrees == 270;
  meta['display_width'] = quarter ? meta['height'] : meta['width'];
  meta['display_height'] = quarter ? meta['width'] : meta['height'];
}

/// Metadata of a healthy clip with one field replaced.
VideoMetadata _metadata({
  int sizeBytes = 4000000,
  int? durationMs = 12000,
  int? width = 640,
  int? height = 360,
  int? rotation = 90,
  double? frameRate = 25,
  int? bitDepth = 8,
}) => VideoMetadata(
  sizeBytes: sizeBytes,
  durationMs: durationMs,
  container: 'mp4',
  videoCodec: 'h264',
  width: width,
  height: height,
  rotationDegrees: rotation,
  frameRate: frameRate,
  bitDepth: bitDepth,
  hasVideoTrack: true,
  hasAudioTrack: false,
  decodeSupport: DecodeSupport.supported,
  source: MetadataSource.synthetic,
);

VideoClip _clip(
  VideoRole role,
  VideoMetadata metadata, {
  DateTime? rights,
  bool withRights = true,
  double? luma,
}) => VideoClip(
  id: 'clip-${role.name}',
  role: role,
  metadata: metadata,
  validation: validateVideo(metadata, _limits),
  answers: const QualityAnswers(
    singlePerson: Answer.yes,
    fullBody: Answer.yes,
    lighting: Answer.yes,
  ),
  rightsAcknowledgedAt: withRights ? (rights ?? _now) : null,
  measuredMeanLuma: luma,
);

VideoInputSession _session(VideoClip personal, [VideoClip? reference]) =>
    VideoInputSession(
      sessionId: 'session-1',
      dominantFoot: DominantFoot.right,
      personal: personal,
      reference: reference ?? _clip(VideoRole.reference, _metadata()),
      processingConsentAt: _now,
      angleSimilar: Answer.yes,
    );

void main() {
  test('the contract example itself is readable', () {
    expect(_read(_golden()).status, ManifestStatus.ready);
  });

  group('B1: the reader refuses metadata that cannot exist', () {
    for (final fps in [-5, 0, -0.5]) {
      test('frame_rate_fps $fps', () {
        final json = _golden();
        _meta(json)['frame_rate_fps'] = fps;
        expect(() => _read(json), _refused);
      });
    }
    for (final depth in [-5, -1, 0]) {
      test('bit_depth $depth', () {
        final json = _golden();
        _meta(json)['bit_depth'] = depth;
        expect(() => _read(json), _refused);
      });
    }
    for (final degrees in [-5, 45, -90, 360, 1]) {
      test('rotation_degrees $degrees with a matching display size', () {
        final json = _golden();
        _rotate(json, degrees);
        expect(() => _read(json), _refused);
      });
    }

    for (final fps in [23.976, 29.97, 25, 240]) {
      test('frame_rate_fps $fps stays valid', () {
        final json = _golden();
        _meta(json)['frame_rate_fps'] = fps;
        expect(_read(json).personal.metadata.frameRate, fps.toDouble());
      });
    }
    for (final depth in [8, 10, 12]) {
      test('bit_depth $depth stays valid', () {
        final json = _golden();
        _meta(json)['bit_depth'] = depth;
        expect(_read(json).personal.metadata.bitDepth, depth);
      });
    }
    for (final degrees in [0, 90, 180, 270]) {
      test('rotation_degrees $degrees stays valid', () {
        final json = _golden();
        _rotate(json, degrees);
        expect(_read(json).personal.metadata.rotationDegrees, degrees);
      });
    }

    test('unknown values stay unknown, never turned into a number', () {
      final json = _golden();
      _meta(json)['frame_rate_fps'] = null;
      _meta(json)['bit_depth'] = null;
      _rotate(json, null);
      _clipJson(json, 'personal')['quality_flags'] = [
        {'code': 'frame_rate_unknown', 'severity': 'info', 'source': 'unknown'},
      ];
      final read = _read(json);
      expect(read.personal.metadata.frameRate, isNull);
      expect(read.personal.metadata.bitDepth, isNull);
      expect(read.personal.metadata.rotationDegrees, isNull);
      expect(read.toJson(), json);
    });

    for (final (field, value) in [
      ('width', null),
      ('width', -640),
      ('height', 0),
      ('duration_ms', 0),
      ('duration_ms', -1),
      ('duration_ms', null),
      ('size_bytes', 0),
      ('size_bytes', -1),
    ]) {
      test('$field $value cannot be written down as accepted', () {
        final json = _golden();
        _meta(json)[field] = value;
        final meta = _meta(json);
        meta['display_width'] = meta['height'];
        meta['display_height'] = meta['width'];
        expect(() => _read(json), _refused);
      });
    }

    test('a display size that contradicts the rotation', () {
      final json = _golden();
      _meta(json)['display_width'] = _meta(json)['width'];
      _meta(json)['display_height'] = _meta(json)['height'];
      expect(() => _read(json), _refused);
    });

    test('"no video track" cannot be written down as accepted', () {
      final json = _golden();
      _meta(json)['has_video_track'] = false;
      expect(() => _read(json), _refused);
    });
  });

  group('B1: the same rules judge a clip, a session and a new manifest', () {
    final bad = <String, VideoMetadata>{
      'frame rate -5': _metadata(frameRate: -5),
      'frame rate 0': _metadata(frameRate: 0),
      'frame rate NaN': _metadata(frameRate: double.nan),
      'frame rate infinite': _metadata(frameRate: double.infinity),
      'bit depth -5': _metadata(bitDepth: -5),
      'bit depth 0': _metadata(bitDepth: 0),
      'rotation -5': _metadata(rotation: -5),
      'rotation 45': _metadata(rotation: 45),
    };
    for (final MapEntry(key: name, value: metadata) in bad.entries) {
      test('$name: rejected, never ready, never written', () {
        expect(validateVideo(metadata, _limits).accepted, isFalse);
        final session = _session(_clip(VideoRole.personal, metadata));
        expect(session.isReady(_limits), isFalse);
        expect(
          assessSession(session, _limits, now: _now),
          isNot(isA<SessionReady>()),
        );
        expect(
          VideoManifest.build(session, _limits, now: _now),
          isNull,
          reason: 'a manifest must never carry impossible metadata',
        );
      });
    }

    test('unknown optional values do not reject a healthy clip', () {
      final unknown = _metadata(
        frameRate: null,
        bitDepth: null,
        rotation: null,
      );
      expect(validateVideo(unknown, _limits).accepted, isTrue);
      final built = VideoManifest.build(
        _session(_clip(VideoRole.personal, unknown)),
        _limits,
        now: _now,
      )!;
      expect(built.status, ManifestStatus.ready);
      expect(
        VideoManifest.fromJson(
          jsonDecode(jsonEncode(built.toJson())) as Map<String, Object?>,
        ).toJson(),
        built.toJson(),
      );
    });
  });

  group('B2: a time must be a real UTC instant', () {
    const bad = [
      '2026-02-29T09:00:00Z',
      '2026-02-31T09:00:00Z',
      '2026-04-31T09:00:00Z',
      '2026-00-10T09:00:00Z',
      '2026-13-01T09:00:00Z',
      '2026-12-00T09:00:00Z',
      '2026-12-32T09:00:00Z',
      '2026-12-18T24:00:00Z',
      '2026-12-18T25:00:00Z',
      '2026-12-18T09:60:00Z',
      '2026-12-18T09:00:60Z',
      '2026-12-18T09:00:00',
      '2026-12-18T09:00:00+00:00',
      '2026-12-18 09:00:00Z',
      '20261218T090000Z',
      '2026-12-18T09:00Z',
      '2026-12-18Z',
      '2026-12-18T09:00:00.1234567Z',
      '2026-12-18T09:00:00.Z',
      ' 2026-12-18T09:00:00Z',
      '2026-12-18T09:00:00Z ',
      '2026-12-18T09:00:00Z\n',
      '',
    ];
    final places = <String, void Function(Map<String, Object?>, Object?)>{
      'created_at': (json, v) => json['created_at'] = v,
      'processing_consent.granted_at': (json, v) =>
          (json['processing_consent']! as Map<String, Object?>)['granted_at'] =
              v,
      'rights_acknowledged_at': (json, v) =>
          _clipJson(json, 'reference')['rights_acknowledged_at'] = v,
    };
    for (final MapEntry(key: place, value: put) in places.entries) {
      for (final text in bad) {
        test('$place refuses ${jsonEncode(text)}', () {
          final json = _golden();
          put(json, text);
          expect(() => _read(json), _refused);
        });
      }
      for (final other in <Object>[
        1766048400,
        true,
        ['2026'],
      ]) {
        test('$place refuses a ${other.runtimeType}', () {
          final json = _golden();
          put(json, other);
          expect(() => _read(json), _refused);
        });
      }
    }

    for (final (text, expected) in [
      ('2028-02-29T09:00:00Z', DateTime.utc(2028, 2, 29, 9)),
      ('2026-12-31T23:59:59Z', DateTime.utc(2026, 12, 31, 23, 59, 59)),
      ('2026-12-18T09:00:00.5Z', DateTime.utc(2026, 12, 18, 9, 0, 0, 500)),
      ('2026-12-18T09:00:00.123Z', DateTime.utc(2026, 12, 18, 9, 0, 0, 123)),
      (
        '2026-12-18T09:00:00.123456Z',
        DateTime.utc(2026, 12, 18, 9, 0, 0, 123, 456),
      ),
    ]) {
      test('$text is read as that instant', () {
        final json = _golden();
        json['created_at'] = text;
        expect(_read(json).createdAt, expected);
      });
    }

    test('a missing created_at is refused', () {
      expect(() => _read(_golden()..remove('created_at')), _refused);
    });

    test(
      'consent and rights may be null only where the contract allows it',
      () {
        final json = _golden();
        (json['processing_consent']! as Map<String, Object?>)['granted_at'] =
            null;
        expect(() => _read(json), _refused, reason: 'ready needs consent');
      },
    );
  });

  group('B5: a measurement needs consent and the rights of that clip', () {
    /// A refused pair: the reference is too long, the personal video is fine.
    Map<String, Object?> rejectedPair() {
      final json = _golden();
      json['status'] = 'rejected';
      _meta(json, 'reference')['duration_ms'] = 61000;
      _clipJson(json, 'reference')['validation'] = {
        'status': 'rejected',
        'rejection_reasons': ['duration_exceeded'],
      };
      return json;
    }

    test('a rejected pair with a measured, acknowledged clip is readable', () {
      expect(_read(rejectedPair()).personal.measuredMeanLuma, 0.42);
    });

    test('the same pair without the rights of that clip is refused', () {
      final json = rejectedPair();
      _clipJson(json, 'personal')['rights_acknowledged_at'] = null;
      expect(() => _read(json), _refused);
    });

    test('no measurement needs neither rights nor consent', () {
      final json = rejectedPair();
      _clipJson(json, 'personal')['rights_acknowledged_at'] = null;
      _clipJson(json, 'personal')['measured_brightness'] = null;
      (json['processing_consent']! as Map<String, Object?>)['granted_at'] =
          null;
      expect(_read(json).status, ManifestStatus.rejected);
    });

    test('a measurement without consent is refused', () {
      final json = rejectedPair();
      (json['processing_consent']! as Map<String, Object?>)['granted_at'] =
          null;
      expect(() => _read(json), _refused);
    });

    test('a measurement on the rejected clip is refused', () {
      final json = rejectedPair();
      _clipJson(json, 'reference')['measured_brightness'] = {
        'mean_luma': 0.5,
        'method': kBrightnessMethod,
      };
      expect(() => _read(json), _refused);
    });

    for (final (name, value) in <(String, Object)>[
      ('an unknown method', {'mean_luma': 0.5, 'method': 'guess'}),
      ('no value', {'method': kBrightnessMethod}),
      ('a value over 1', {'mean_luma': 1.01, 'method': kBrightnessMethod}),
      ('a value below 0', {'mean_luma': -0.01, 'method': kBrightnessMethod}),
      (
        'a value that is text',
        {'mean_luma': 'dark', 'method': kBrightnessMethod},
      ),
      ('a bare number', 0.5),
    ]) {
      test('$name is refused', () {
        final json = rejectedPair();
        _clipJson(json, 'personal')['measured_brightness'] = value;
        expect(() => _read(json), _refused);
      });
    }

    test('the writer drops a measurement of a clip without rights', () {
      final unacknowledged = _clip(
        VideoRole.personal,
        _metadata(),
        withRights: false,
        luma: 0.5,
      );
      final tooLong = _clip(VideoRole.reference, _metadata(durationMs: 61000));
      final manifest = VideoManifest.build(
        _session(unacknowledged, tooLong),
        _limits,
        now: _now,
      )!;
      expect(manifest.status, ManifestStatus.rejected);
      expect(manifest.personal.measuredMeanLuma, isNull);
      expect(manifest.toJson()['personal_video'], isA<Map<String, Object?>>());
      expect(
        (manifest.toJson()['personal_video']!
            as Map<String, Object?>)['measured_brightness'],
        isNull,
      );
    });
  });
}
