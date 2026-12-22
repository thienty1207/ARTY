import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

VideoMetadata meta({
  int sizeBytes = 5000000,
  int? durationMs = 12000,
  String? container = 'mp4',
  String? codec = 'h264',
  int? width = 1080,
  int? height = 1920,
  bool hasVideoTrack = true,
  DecodeSupport decode = DecodeSupport.supported,
}) => VideoMetadata(
  sizeBytes: sizeBytes,
  durationMs: durationMs,
  container: container,
  videoCodec: codec,
  width: width,
  height: height,
  rotationDegrees: 0,
  frameRate: 30,
  hasVideoTrack: hasVideoTrack,
  hasAudioTrack: false,
  decodeSupport: decode,
  source: MetadataSource.androidNative,
);

const limits = VideoInputLimits.defaults;

Set<RejectionReason> rejectionsOf(VideoMetadata m) =>
    validateVideo(m, limits).rejections.toSet();

void main() {
  group('limits are the Owner-approved defaults', () {
    test('60 s and 100 MB per clip, recommended 10-30 s', () {
      expect(limits.maxDurationMs, 60000);
      expect(limits.maxSizeBytes, 100000000);
      expect(limits.recommendedMinDurationMs, 10000);
      expect(limits.recommendedMaxDurationMs, 30000);
    });
  });

  group('duration boundaries (no rounding before the decision)', () {
    test('0 ms is invalid, not "too short"', () {
      expect(rejectionsOf(meta(durationMs: 0)), {
        RejectionReason.durationInvalid,
      });
    });
    test('negative is invalid', () {
      expect(rejectionsOf(meta(durationMs: -1)), {
        RejectionReason.durationInvalid,
      });
    });
    test('unknown duration is unreadable and never ready', () {
      expect(rejectionsOf(meta(durationMs: null)), {
        RejectionReason.durationUnreadable,
      });
    });
    for (final ms in [9999, 10000, 30000, 59999, 60000]) {
      test('$ms ms is accepted', () {
        expect(validateVideo(meta(durationMs: ms), limits).accepted, isTrue);
      });
    }
    test('60001 ms is rejected as exceeded', () {
      expect(rejectionsOf(meta(durationMs: 60001)), {
        RejectionReason.durationExceeded,
      });
    });
    test('under 10 s is only advice', () {
      final r = validateVideo(meta(durationMs: 9999), limits);
      expect(r.accepted, isTrue);
      expect(
        r.flags.map((f) => f.code),
        contains(QualityFlagCode.shorterThanRecommended),
      );
    });
    test('10 s and 30 s raise no length advice; 30.001 s does', () {
      for (final ms in [10000, 30000]) {
        expect(
          validateVideo(meta(durationMs: ms), limits).flags.map((f) => f.code),
          isNot(contains(QualityFlagCode.shorterThanRecommended)),
        );
      }
      expect(
        validateVideo(meta(durationMs: 30001), limits).flags.map((f) => f.code),
        contains(QualityFlagCode.longerThanRecommended),
      );
    });
  });

  group('size boundaries, per clip', () {
    test('0 byte is an empty file', () {
      expect(rejectionsOf(meta(sizeBytes: 0)), {RejectionReason.emptyFile});
    });
    for (final bytes in [1, 99999999, 100000000]) {
      test('$bytes bytes is accepted', () {
        expect(validateVideo(meta(sizeBytes: bytes), limits).accepted, isTrue);
      });
    }
    test('100000001 bytes is rejected', () {
      expect(rejectionsOf(meta(sizeBytes: 100000001)), {
        RejectionReason.sizeExceeded,
      });
    });
    test('the limit is per clip: two maximum clips are each fine', () {
      expect(
        validateVideo(meta(sizeBytes: 100000000), limits).accepted,
        isTrue,
      );
      expect(
        validateVideo(meta(sizeBytes: 100000000), limits).accepted,
        isTrue,
      );
    });
  });

  group('content checks', () {
    test('no video track is rejected', () {
      expect(rejectionsOf(meta(hasVideoTrack: false)), {
        RejectionReason.noVideoTrack,
      });
    });
    test('missing dimensions are not ready', () {
      expect(rejectionsOf(meta(width: null)), {
        RejectionReason.dimensionsUnreadable,
      });
      expect(rejectionsOf(meta(height: 0)), {
        RejectionReason.dimensionsUnreadable,
      });
    });
    test('mp4 and mov are the supported containers', () {
      for (final c in ['mp4', 'mov']) {
        expect(validateVideo(meta(container: c), limits).accepted, isTrue);
      }
      expect(rejectionsOf(meta(container: 'webm')), {
        RejectionReason.containerUnsupported,
      });
    });
    test('an unknown container does not by itself reject a decodable clip', () {
      expect(validateVideo(meta(container: null), limits).accepted, isTrue);
    });
    test(
      'a codec the device cannot decode is rejected, distinct from corrupt',
      () {
        expect(rejectionsOf(meta(decode: DecodeSupport.unsupported)), {
          RejectionReason.codecUnsupported,
        });
      },
    );
    test('unknown decode support is advice, not a pass or a failure', () {
      final r = validateVideo(meta(decode: DecodeSupport.unknown), limits);
      expect(r.accepted, isTrue);
      expect(
        r.flags.map((f) => f.code),
        contains(QualityFlagCode.decodeSupportUnknown),
      );
    });
    test('several problems are all reported', () {
      expect(rejectionsOf(meta(sizeBytes: 100000001, durationMs: 60001)), {
        RejectionReason.sizeExceeded,
        RejectionReason.durationExceeded,
      });
    });
  });

  group('display geometry', () {
    test('a 90 degree rotation swaps the displayed width and height', () {
      final m = VideoMetadata(
        sizeBytes: 1,
        durationMs: 1000,
        width: 640,
        height: 360,
        rotationDegrees: 90,
        hasVideoTrack: true,
        decodeSupport: DecodeSupport.supported,
        source: MetadataSource.androidNative,
      );
      expect((m.displayWidth, m.displayHeight), (360, 640));
      expect(m.isPortrait, isTrue);
    });
    test(
      'unknown rotation is treated as unrotated geometry but stays null',
      () {
        final m = VideoMetadata(
          sizeBytes: 1,
          durationMs: 1000,
          width: 640,
          height: 360,
          hasVideoTrack: true,
          decodeSupport: DecodeSupport.supported,
          source: MetadataSource.videoPlayer,
        );
        expect(m.rotationDegrees, isNull);
        expect((m.displayWidth, m.displayHeight), (640, 360));
      },
    );
  });
}
