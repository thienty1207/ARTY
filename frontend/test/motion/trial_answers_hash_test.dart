// The hash by which two builds of the trial are compared (integration_test/support): the vectors of
// FIPS 180-4, and what it must and must not notice.
import 'dart:convert';

import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../integration_test/support/pose_trial_support.dart';
import 'subject_cases.dart';

Future<FollowedClip> _followed(Json scene, {String clipId = 'a'}) async {
  final eyes = RecordedEyes(scene);
  final follower = ClipFollower(
    ClipFacts(
      clipId: clipId,
      role: 'single',
      modelId: 'm',
      modelVariant: 'lite',
      modelVersion: '1',
      modelSha256: 'f' * 64,
      runtime: 'r',
      runtimeVersion: '1',
      maxPoses: 2,
      decoderName: 'd',
      decoderVersion: '1',
      codec: 'h264',
      rotationDegrees: 0,
    ),
    SelectedSubject(
      objects(scene['choices']).map(choiceOf),
      eyes: eyes,
      size: sizeOf(scene),
    ),
  );
  for (final frame in objects(scene['frames'])) {
    if (frame.containsKey('calls')) eyes.show(frame);
    await follower.add(frame['us'] as int?);
  }
  return follower.finish();
}

void main() {
  test('SHA-256 gives the published digests', () {
    for (final (text, digest) in [
      ('', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
      (
        'abc',
        'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
      ),
      (
        'abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq',
        '248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1',
      ),
      (
        'a' * 1000000,
        'cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0',
      ),
    ]) {
      expect(sha256Of(text), digest);
    }
  });

  test('the answers of a clip are all of it but the name of the run', () async {
    final scene = loadSubjectCases().firstWhere((s) => s['sequence'] != null);
    final clip = await _followed(scene);
    final whole = answersSha256(ClipComplete(clip));
    expect(whole, matches(RegExp(r'^[0-9a-f]{64}$')));
    expect(
      answersSha256(ClipComplete(await _followed(scene, clipId: 'b'))),
      whole,
    );

    const at = FrameMoment(frameIndex: 3, timeMs: 100);
    final others = {
      whole,
      answersSha256(ClipLost(at, LostReason.alike, clip)),
      answersSha256(ClipLost(at, LostReason.hidden, clip)),
      answersSha256(
        ClipLost(
          const FrameMoment(frameIndex: 4, timeMs: 100),
          LostReason.alike,
          clip,
        ),
      ),
      answersSha256(ClipNobody(at, SubjectReason.nobodyThere, clip)),
      answersSha256(const ClipNobody(at, SubjectReason.nobodyThere, null)),
      answersSha256(const ClipFailed(ClipReadFailure('decode_failed'))),
      answersSha256(const ClipFailed(ClipReadFailure('convert_failed'))),
      answersSha256(const ClipCancelled()),
    };
    expect(others, hasLength(9));
  });

  test('one reason, one landmark or one region more or less is seen', () async {
    final scene = loadSubjectCases().firstWhere((s) => s['sequence'] != null);
    final clip = await _followed(scene);
    final whole = answersSha256(ClipComplete(clip));
    final frames = objects(clip.selection['frames']);
    for (final (key, other) in const [('reason', 'x'), ('region', null)]) {
      final at = frames.indexWhere((f) => f[key] != other);
      final changed = FollowedClip(clip.sequence, {
        ...clip.selection,
        'frames': [
          for (final (i, frame) in frames.indexed)
            i == at ? {...frame, key: other} : frame,
        ],
      });
      expect(answersSha256(ClipComplete(changed)), isNot(whole), reason: key);
    }

    // The last decimal a sequence keeps, of one landmark in one frame.
    final json = jsonDecode(jsonEncode(clip.sequence.toJson())) as Json;
    final pose = objects(json['frames'])
        .firstWhere((f) => f['status'] == 'pose');
    final point = (pose['landmarks']! as List).last as List;
    point[0] = (point[0] as num) + 0.00001;
    expect(
      answersSha256(
        ClipComplete(FollowedClip(PoseSequence.fromJson(json), clip.selection)),
      ),
      isNot(whole),
    );
  });
}
