// The PoseSequence of the chosen person: the one Python makes from the same answers, and by hand
// what has to happen with times, missing poses and the reasons for them.
import 'dart:typed_data';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/selection/pictures.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';
import 'subject_cases.dart';

ClipFacts _facts({int rotationDegrees = 0}) => ClipFacts(
  clipId: 'single',
  role: 'single',
  rotationDegrees: rotationDegrees,
  codec: 'video/avc',
  decoderName: 'a decoder',
  decoderVersion: 'api0',
  modelId: 'a model',
  modelVariant: 'lite',
  modelVersion: '1',
  modelSha256: '0' * 64,
  runtime: 'none',
  runtimeVersion: '0',
  maxPoses: 2,
);

/// Sees the same poses in every region, and one grey everywhere.
class _Eyes implements FrameEyes {
  _Eyes(this.poses);

  List<Pose> poses;

  @override
  Future<List<List<Pose>>> look(List<Region> regions) async => [
    for (final _ in regions) poses,
  ];

  @override
  Future<Uint8List> colours(Int32List xy) async =>
      Uint8List(xy.length ~/ 2 * 3)..fillRange(0, xy.length ~/ 2 * 3, 128);
}

const PictureSize _size = (width: 1000, height: 1000);

/// Somebody upright in the middle of the picture: shoulders at 0.4, hips at 0.5, ankles at 0.7.
Pose _standing({double Function(double)? y}) {
  final values = Float64List(33 * 5);
  for (var i = 0; i < 33; i++) {
    final down = switch (i) {
      <= 10 => 0.35,
      11 || 12 => 0.4,
      <= 22 => 0.45,
      23 || 24 => 0.5,
      25 || 26 => 0.6,
      _ => 0.7,
    };
    values.setAll(5 * i, [i.isEven ? 0.52 : 0.48, y?.call(down) ?? down]);
    values.setAll(5 * i + 2, [0.0, 0.9, 0.9]);
  }
  return Pose(values);
}

(ClipFollower, _Eyes) _follower({int choiceMs = 0, List<Pose>? poses}) {
  final eyes = _Eyes(poses ?? [_standing()]);
  final subject = SelectedSubject(
    [PointChoice(choiceMs, x: 0.5, y: 0.45)],
    eyes: eyes,
    size: _size,
  );
  return (ClipFollower(_facts(), subject), eyes);
}

Matcher _refuses(String code) => throwsA(
  isA<MotionInputException>().having((error) => error.code, 'code', code),
);

void main() {
  group('the sequence is the one Python makes', () {
    // The model, the decoder and the thresholds' owner are facts of each program, not results.
    const facts = {'model', 'decoder', 'num_poses'};
    for (final scene in loadSubjectCases()) {
      final expected = scene['sequence'] as Json?;
      if (expected == null) continue;
      test('${scene['name']}', () async {
        final eyes = RecordedEyes(scene);
        final follower = ClipFollower(
          _facts(),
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
        final followed = follower.finish();
        Json results(Json sequence) => {
          for (final MapEntry(:key, :value) in sequence.entries)
            if (!facts.contains(key)) key: value,
        };
        expect(
          differences(
            results(followed.sequence.toJson()),
            results(expected),
            'sequence',
          ),
          isEmpty,
        );
        expect(
          [
            for (final frame in objects(followed.selection['frames']))
              [
                for (final key in const ['pts_ms', 'state', 'reason', 'region'])
                  frame[key],
              ],
          ],
          [
            for (final frame in objects(scene['frames']))
              if (frame['step'] case final List<Object?> step)
                [frame['pts_ms'], ...step],
          ],
        );
      });
    }
  });

  test('a frame without him has no landmarks and says why', () async {
    final (follower, eyes) = _follower(choiceMs: 40);
    await follower.add(1000000);
    await follower.add(1040000);
    eyes.poses = [];
    await follower.add(1080000);
    final followed = follower.finish();

    final [before, chosen, gone] = followed.sequence.frames;
    expect(before.status, FrameStatus.noPose);
    expect(chosen.status, FrameStatus.pose);
    expect(gone.status, FrameStatus.noPose);
    expect(gone.landmarks, isNull);
    expect(gone.posesDetected, 0);
    expect((gone.sourcePtsMs, gone.ptsMs), (1080, 80));
    expect(followed.sequence.coverage.poseRatio, 0.3333);
    expect(followed.selection['method'], 'subject_select');
    expect(followed.selection['method_version'], 3);
    expect(
      [
        for (final frame in objects(followed.selection['frames']))
          (frame['index'], frame['state'], frame['reason']),
      ],
      [
        (0, 'before_selection', 'before_selection'),
        (1, 'following', null),
        (2, 'unsure', 'nobody_there'),
      ],
    );
  });

  test('a frame without a usable time stays in the coverage', () async {
    final (follower, _) = _follower();
    // Half a millisecond counts upwards; 40.4 ms and 40.0 ms are the same millisecond.
    for (final us in [null, 500, 40400, 41499, 0]) {
      await follower.add(us);
    }
    final followed = follower.finish();
    expect(
      [
        for (final frame in followed.sequence.frames)
          (frame.sourcePtsMs, frame.ptsMs, frame.status.wireName),
      ],
      [
        (null, null, 'no_timestamp'),
        (1, 0, 'pose'),
        (40, 39, 'pose'),
        (41, 40, 'pose'),
        (0, null, 'bad_timestamp'),
      ],
    );
    expect(followed.sequence.coverage.framesWithoutUsableTimestamp, 2);
    expect(followed.sequence.coverage.poseRatio, 0.6);
    expect(
      [for (final f in objects(followed.selection['frames'])) f['index']],
      [1, 2, 3],
    );
  });

  test(
    'nothing of a pose with the hips above the shoulders is usable',
    () async {
      final (follower, _) = _follower(
        poses: [_standing(y: (down) => 0.9 - down)],
      );
      await follower.add(0);
      final frame = follower.finish().sequence.frames.single;
      expect(frame.unusable!.keys, ['upside_down']);
      expect(frame.usableLandmarks, isEmpty);
    },
  );

  test('a clip that is too long, too dense or empty is refused', () async {
    expect(_follower().$1.finish, _refuses('no_frames'));

    final (long, _) = _follower();
    await long.add(0);
    await long.add(59999000);
    await expectLater(long.add(60000000), _refuses('clip_too_long'));

    final (dense, _) = _follower(choiceMs: 59999);
    for (var i = 0; i < 60 * 240; i++) {
      await dense.add(i * 4000);
    }
    await expectLater(dense.add(59000000), _refuses('too_many_frames'));
  });

  test('a stored picture that was turned has its own width and height', () {
    final subject = SelectedSubject(
      [PointChoice(0, x: 0.5, y: 0.45)],
      eyes: _Eyes([]),
      size: (width: 720, height: 1280),
    );
    final follower = ClipFollower(_facts(rotationDegrees: 90), subject);
    return follower.add(0).then((_) {
      final followed = follower.finish();
      final decoder = followed.sequence.toJson()['decoder']! as Json;
      expect((decoder['coded_width'], decoder['coded_height']), (1280, 720));
    });
  });
}
