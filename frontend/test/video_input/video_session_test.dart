import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:flutter_test/flutter_test.dart';

const limits = VideoInputLimits.defaults;
final t0 = DateTime.utc(2026, 12, 18, 9);

VideoMetadata goodMeta() => const VideoMetadata(
  sizeBytes: 4000000,
  durationMs: 12000,
  container: 'mp4',
  videoCodec: 'h264',
  width: 360,
  height: 640,
  rotationDegrees: 0,
  frameRate: 25,
  hasVideoTrack: true,
  hasAudioTrack: false,
  decodeSupport: DecodeSupport.supported,
  source: MetadataSource.androidNative,
);

VideoClip clip(
  VideoRole role, {
  VideoMetadata? metadata,
  QualityAnswers answers = const QualityAnswers(
    singlePerson: Answer.yes,
    fullBody: Answer.yes,
    lighting: Answer.yes,
  ),
  DateTime? rights,
  double? luma,
}) {
  final m = metadata ?? goodMeta();
  return VideoClip(
    id: 'clip-${role.name}',
    role: role,
    metadata: m,
    validation: validateVideo(m, limits),
    answers: answers,
    rightsAcknowledgedAt: rights ?? t0,
    measuredMeanLuma: luma,
  );
}

VideoInputSession readySession() => VideoInputSession(
  sessionId: 'session-1',
  dominantFoot: DominantFoot.right,
  personal: clip(VideoRole.personal),
  reference: clip(VideoRole.reference),
  processingConsentAt: t0,
  angleSimilar: Answer.yes,
);

Set<ReadinessIssue> issues(VideoInputSession s, {bool busy = false}) =>
    s.readiness(limits, checksRunning: busy).map((b) => b.issue).toSet();

void main() {
  test('a complete session is ready', () {
    final s = readySession();
    expect(s.readiness(limits), isEmpty);
    expect(s.isReady(limits), isTrue);
  });

  test('a fresh session lists everything that is missing and is not ready', () {
    final s = VideoInputSession(sessionId: 's');
    expect(
      issues(s),
      containsAll([
        ReadinessIssue.clipMissing,
        ReadinessIssue.processingConsentMissing,
        ReadinessIssue.dominantFootMissing,
        ReadinessIssue.angleAnswerMissing,
      ]),
    );
    expect(s.isReady(limits), isFalse);
  });

  test('one clip is never enough', () {
    final s = readySession().copyWith(clearReference: true);
    expect(issues(s), {ReadinessIssue.clipMissing});
    expect(s.readiness(limits).single.role, VideoRole.reference);
  });

  group('S002-T03 branches, each on its own', () {
    test('missing processing consent blocks ready', () {
      final s = readySession().copyWith(clearProcessingConsent: true);
      expect(issues(s), {ReadinessIssue.processingConsentMissing});
    });
    test('missing rights acknowledgement on a clip blocks ready', () {
      final s = readySession().copyWith(
        reference: VideoClip(
          id: 'r',
          role: VideoRole.reference,
          metadata: goodMeta(),
          validation: validateVideo(goodMeta(), limits),
          answers: const QualityAnswers(
            singlePerson: Answer.yes,
            fullBody: Answer.yes,
            lighting: Answer.yes,
          ),
        ),
      );
      expect(issues(s), {ReadinessIssue.rightsMissing});
    });
    test(
      '"whole body not visible" blocks ready and is a user-reported flag',
      () {
        final s = readySession().copyWith(
          personal: clip(
            VideoRole.personal,
            answers: const QualityAnswers(
              singlePerson: Answer.yes,
              fullBody: Answer.no,
              lighting: Answer.yes,
            ),
          ),
        );
        expect(issues(s), {ReadinessIssue.fullBodyNotConfirmed});
        final flag = s.personal!
            .flags(limits)
            .singleWhere((f) => f.code == QualityFlagCode.notFullBodyReported);
        expect(flag.source, FlagSource.userReported);
        expect(flag.severity, FlagSeverity.warning);
      },
    );
    test('"not sure" about the whole body also blocks ready', () {
      final s = readySession().copyWith(
        reference: clip(
          VideoRole.reference,
          answers: const QualityAnswers(
            singlePerson: Answer.yes,
            fullBody: Answer.unsure,
            lighting: Answer.yes,
          ),
        ),
      );
      expect(issues(s), {ReadinessIssue.fullBodyNotConfirmed});
      expect(s.readiness(limits).single.role, VideoRole.reference);
    });
    test('more than one person blocks ready', () {
      final s = readySession().copyWith(
        personal: clip(
          VideoRole.personal,
          answers: const QualityAnswers(
            singlePerson: Answer.no,
            fullBody: Answer.yes,
            lighting: Answer.yes,
          ),
        ),
      );
      expect(issues(s), {ReadinessIssue.singlePersonNotConfirmed});
    });
    test('unanswered questions block ready', () {
      final s = readySession().copyWith(
        personal: clip(VideoRole.personal, answers: const QualityAnswers()),
      );
      expect(issues(s), {ReadinessIssue.qualityAnswersMissing});
    });
  });

  test('poor light and different angles warn but do not block', () {
    final s = readySession().copyWith(
      personal: clip(
        VideoRole.personal,
        answers: const QualityAnswers(
          singlePerson: Answer.yes,
          fullBody: Answer.yes,
          lighting: Answer.no,
        ),
      ),
      angleSimilar: Answer.unsure,
    );
    expect(s.isReady(limits), isTrue);
    expect(
      s.personal!.flags(limits).map((f) => f.code),
      contains(QualityFlagCode.lowLightReported),
    );
    expect(
      s.sessionFlags().map((f) => f.code),
      contains(QualityFlagCode.angleUnsureReported),
    );
  });

  test(
    'measured low light is a measured warning; the user may still continue',
    () {
      final c = clip(VideoRole.personal, luma: 0.05);
      final flag = c
          .flags(limits)
          .singleWhere((f) => f.code == QualityFlagCode.lowLightMeasured);
      expect(flag.source, FlagSource.measured);
      expect(readySession().copyWith(personal: c).isReady(limits), isTrue);
    },
  );

  test('no brightness flag when brightness was not measured', () {
    expect(
      clip(VideoRole.personal).flags(limits).map((f) => f.code),
      isNot(contains(QualityFlagCode.lowLightMeasured)),
    );
  });

  test('a rejected clip blocks ready and names the clip', () {
    final bad = goodMeta();
    final s = readySession().copyWith(
      personal: clip(
        VideoRole.personal,
        metadata: VideoMetadata(
          sizeBytes: 100000001,
          durationMs: bad.durationMs,
          hasVideoTrack: true,
          decodeSupport: DecodeSupport.supported,
          source: MetadataSource.androidNative,
          width: 360,
          height: 640,
          container: 'mp4',
          frameRate: 25,
        ),
      ),
    );
    expect(issues(s), {ReadinessIssue.clipRejected});
    expect(s.readiness(limits).single.role, VideoRole.personal);
  });

  test('a check still running blocks ready', () {
    expect(issues(readySession(), busy: true), {ReadinessIssue.checksRunning});
  });

  test('copyWith replacing a clip does not touch the other clip', () {
    final s = readySession();
    final replaced = s.copyWith(personal: clip(VideoRole.personal));
    expect(identical(replaced.reference, s.reference), isTrue);
  });
}
