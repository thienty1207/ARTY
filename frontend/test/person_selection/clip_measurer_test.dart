// One clip measured through the native pose session: the frames of recorded cases come out as the
// sequence Python makes of them, and every way it can end.
import 'dart:async';

import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import '../motion/motion_cases.dart';
import '../motion/subject_cases.dart';
import 'pose_api_fake.dart';

Json _scene(String name) =>
    loadSubjectCases().singleWhere((c) => c['name'] == name);

List<SubjectChoice> _choices(String name) =>
    objects(_scene(name)['choices']).map(choiceOf).toList();

SessionClipMeasurer _measurer(FakePoseApi api, [FollowingRunner? runner]) =>
    SessionClipMeasurer(PoseSessions(api), runner ?? FollowingHere(api));

MeasureRequest _request(
  List<SubjectChoice> choices, {
  List<BoxChoice> shown = const [],
}) => MeasureRequest(
  path: 'clip.mp4',
  clipId: 'single',
  role: VideoRole.personal,
  choices: choices,
  shown: shown,
);

final _anyone = [PointChoice(0, x: 0.5, y: 0.45)];

Future<ClipOutcome> _measure(FakePoseApi api, List<SubjectChoice> choices) =>
    _measurer(api).measure(_request(choices)).outcome;

/// What the engine measures of [sequence], without the facts of the program that made it.
Json _results(Json sequence) => {
  for (final MapEntry(:key, :value) in sequence.entries)
    if (!const {
      'model',
      'decoder',
      'num_poses',
      'clip_id',
      'role',
    }.contains(key))
      key: value,
};

/// Made in the worker isolate, so it captures only the name.
PoseSessionHostApi Function(RootIsolateToken?) _recorded(String name) =>
    (_) => FakePoseApi.recorded(name);

void _expectThePythonSequence(ClipOutcome outcome, String name) {
  final followed = (outcome as ClipComplete).followed;
  expect(
    differences(
      _results(followed.sequence.toJson()),
      _results(_scene(name)['sequence']! as Json),
      'sequence',
    ),
    isEmpty,
  );
  expect(followed.sequence.role, 'personal');
  expect(followed.selection['method_version'], SelectedSubject.version);
}

/// [standing] as the app shows him at [timeMs].
BoxChoice _shownAt(int timeMs) =>
    BoxChoice(timeMs, left: 0.48, top: 0.35, right: 0.52, bottom: 0.7);

void main() {
  test(
    'a followed clip is the sequence Python makes, with true progress',
    () async {
      final api = FakePoseApi.recorded('one_person_walks');
      final progress = <(int, int)>[];
      final job = _measurer(api).measure(
        _request(_choices('one_person_walks')),
        onProgress: (done, total) => progress.add((done, total)),
      );
      _expectThePythonSequence(await job.outcome, 'one_person_walks');
      expect(progress, [for (var i = 1; i <= 28; i++) (i, 28)]);
      expect(api.calls('open'), hasLength(1));
      expect(api.calls('close'), hasLength(1));
    },
  );

  // W48. The answer is there; a native side that hangs must not keep it.
  test(
    'a session that never says it is closed does not hold the answer',
    () async {
      final api = FakePoseApi.recorded('one_person_walks')
        ..gates['close'] = Completer<void>();
      final job = _measurer(api)
          .measure(_request(_choices('one_person_walks')));
      _expectThePythonSequence(
        await job.outcome.timeout(const Duration(seconds: 20)),
        'one_person_walks',
      );
    },
  );

  test('the same in a background isolate', () async {
    final api = FakePoseApi.recorded('one_person_walks');
    final progress = <int>[];
    final job =
        _measurer(
          api,
          FollowingInIsolate(connect: _recorded('one_person_walks')),
        ).measure(
          _request(_choices('one_person_walks')),
          onProgress: (done, total) => progress.add(done),
        );
    _expectThePythonSequence(await job.outcome, 'one_person_walks');
    expect(progress, [for (var i = 1; i <= 28; i++) i]);
    expect(api.calls('next'), isEmpty, reason: 'asked in the worker isolate');
    expect(api.calls('close'), hasLength(1));
  });

  group('lost for good', () {
    final times = [for (var i = 0; i < 60; i++) 1000000 + i * 40000];
    FakePoseApi gone() => FakePoseApi(timesUs: times)..goneFrom = 10;

    test(
      'it is said at once, and every frame of the file is accounted for',
      () async {
        final api = gone();
        final outcome = await _measure(api, _anyone) as ClipLost;
        // Seen last at frame 9; more than 500 ms later he is lost.
        expect(outcome.at.frameIndex, 22);
        expect(outcome.reason, LostReason.hidden);
        expect(
          api.calls('next'),
          hasLength(23),
          reason: 'the rest is not decoded',
        );
        final frames = outcome.kept.sequence.frames;
        expect(frames, hasLength(60));
        expect(
          [for (final f in frames) f.ptsMs],
          [for (var i = 0; i < 60; i++) i * 40],
        );
        expect(
          frames.where((f) => f.status == FrameStatus.pose),
          hasLength(10),
        );
        expect(api.calls('close'), hasLength(1));
      },
    );

    test('not while he can still be found by a later choice', () async {
      final api = gone();
      final later = PointChoice(1600, x: 0.5, y: 0.45);
      final outcome =
          await _measure(api, [_anyone.single, later]) as ClipNobody;
      expect(outcome.at.timeMs, 1600);
      expect(outcome.kept, isNotNull);
      expect(api.calls('next').length, greaterThan(40));
    });
  });

  group('one body too many around the person', () {
    test(
      'the box the app showed settles it, with progress that only grows',
      () async {
        final api = FakePoseApi()..seenIn = oneBodyTooMany;
        final progress = <int>[];
        final outcome = await _measurer(api)
            .measure(
              _request(_anyone, shown: [_shownAt(0)]),
              onProgress: (done, _) => progress.add(done),
            )
            .outcome;
        final followed = (outcome as ClipComplete).followed;
        expect(
          followed.sequence.frames.map((f) => f.status),
          everyElement(FrameStatus.pose),
        );
        expect(progress, [1, 2, 3, 4]);
        expect(api.calls('open'), hasLength(1));
        expect(api.calls('startFollowing'), hasLength(2));
        expect(api.calls('close'), hasLength(1));
      },
    );

    test(
      'nobody in the box: it stays more than one, for he was shown',
      () async {
        final api = FakePoseApi()..seenIn = oneBodyTooMany;
        api.seenIn = (region) =>
            region.width > 700 ? oneBodyTooMany(region) : [];
        final outcome =
            await _measurer(api)
                    .measure(_request(_anyone, shown: [_shownAt(0)]))
                    .outcome
                as ClipNobody;
        expect(outcome.reason, SubjectReason.moreThanOneThere);
        expect(outcome.at.timeMs, 0);
        expect(api.calls('startFollowing'), hasLength(2));
      },
    );

    test('without the box it is said', () async {
      final api = FakePoseApi()..seenIn = oneBodyTooMany;
      final outcome = await _measure(api, _anyone) as ClipNobody;
      expect(outcome.reason, SubjectReason.moreThanOneThere);
      expect(api.calls('startFollowing'), hasLength(1));
    });

    test('a choice that starts is not asked again', () async {
      final api = FakePoseApi();
      final outcome = await _measurer(api)
          .measure(_request(_anyone, shown: [_shownAt(0)]))
          .outcome;
      expect(outcome, isA<ClipComplete>());
      expect(api.calls('startFollowing'), hasLength(1));
    });

    test('two in the box too: once more, and then it is said', () async {
      final api = FakePoseApi(poses: [standing(), standing(lower: 0.08)]);
      final outcome =
          await _measurer(api)
                  .measure(
                    _request(
                      _anyone,
                      shown: [
                        BoxChoice(
                          0,
                          left: 0.4,
                          top: 0.3,
                          right: 0.6,
                          bottom: 0.9,
                        ),
                      ],
                    ),
                  )
                  .outcome
              as ClipNobody;
      expect(outcome.reason, SubjectReason.moreThanOneThere);
      expect(api.calls('startFollowing'), hasLength(2));
    });

    test('an earlier choice is settled too when a later one follows', () async {
      final api = FakePoseApi()..seenIn = oneBodyTooMany;
      final outcome = await _measurer(api)
          .measure(
            _request(
              [_anyone.single, PointChoice(80, x: 0.5, y: 0.45)],
              shown: [_shownAt(0), _shownAt(80)],
            ),
          )
          .outcome;
      final followed = (outcome as ClipComplete).followed;
      expect(
        followed.sequence.frames.map((f) => f.status),
        everyElement(FrameStatus.pose),
      );
      expect(api.calls('startFollowing'), hasLength(3));
    });
  });

  test('a worker that dies without an answer is a failure', () async {
    final job = _measurer(
      FakePoseApi(),
      FollowingInIsolate(connect: _recorded('no such case')),
    ).measure(_request(_anyone));
    final outcome = await job.outcome as ClipFailed;
    expect(outcome.failure.code, 'unknown');
  });

  test(
    'cancel in a background isolate answers at once and closes once',
    () async {
      final api = FakePoseApi.recorded('one_person_walks');
      final job = _measurer(
        api,
        FollowingInIsolate(connect: _recorded('one_person_walks')),
      ).measure(_request(_choices('one_person_walks')));
      job.cancel();
      expect(await job.outcome, isA<ClipCancelled>());
      await pumpEventQueue();
      expect(api.calls('close'), hasLength(1));
    },
  );

  test(
    'a loss says when and why, and keeps every frame before it measured',
    () async {
      const name = 'chosen_again_after_a_meeting';
      final outcome = await _measure(FakePoseApi.recorded(name), [
        _choices(name).first,
      ]);
      final lost = outcome as ClipLost;
      expect(lost.at.timeMs, 733);
      expect(lost.reason, LostReason.alike);
      final frames = lost.kept.sequence.frames;
      expect(frames, hasLength(48));
      expect(frames[lost.at.frameIndex].ptsMs, 733);
      expect(
        frames
            .skip(lost.at.frameIndex)
            .where((f) => f.status == FrameStatus.pose),
        isEmpty,
      );
      expect(frames.first.status, FrameStatus.pose);
    },
  );

  test('chosen again after the loss, he is followed to the end', () async {
    const name = 'chosen_again_after_a_meeting';
    final outcome = await _measure(FakePoseApi.recorded(name), _choices(name));
    final followed = (outcome as ClipComplete).followed;
    expect(followed.selection['choices'], hasLength(2));
    expect(followed.sequence.frames.last.status, FrameStatus.pose);
  });

  test('out of sight for too long is lost as hidden', () async {
    final outcome = await _measure(
      FakePoseApi.recorded('hidden_600_ms'),
      _choices('hidden_600_ms'),
    );
    expect((outcome as ClipLost).reason, LostReason.hidden);
    expect(outcome.at.timeMs, 720);
  });

  test('nobody at the start ends at once, with nothing to keep', () async {
    final api = FakePoseApi.recorded('nobody_at_all');
    final outcome = await _measure(api, _choices('nobody_at_all'));
    final nobody = outcome as ClipNobody;
    expect(nobody.reason, SubjectReason.nobodyThere);
    expect(nobody.at, const FrameMoment(frameIndex: 0, timeMs: 0));
    expect(nobody.kept, isNull);
    expect(api.calls('next'), hasLength(1));
    expect(api.calls('close'), hasLength(1));
  });

  test('nobody at a second choice keeps what was measured before', () async {
    final outcome = await _measure(FakePoseApi(), [
      ..._anyone,
      PointChoice(80, x: 0.05, y: 0.05),
    ]);
    final nobody = outcome as ClipNobody;
    expect(nobody.at.timeMs, 80);
    expect(
      [for (final f in nobody.kept!.sequence.frames) f.status],
      [
        FrameStatus.pose,
        FrameStatus.pose,
        FrameStatus.noPose,
        FrameStatus.noPose,
      ],
    );
  });

  test('errors of the native side are failures with code and cause', () async {
    for (final (call, code, details, cause) in [
      ('open', 'file_missing', 'permission', ReadCause.permission),
      ('open', 'unsupported_container', null, null),
      (
        'startFollowing',
        'decode_unsupported',
        'decoderUnavailable',
        ReadCause.decoderUnavailable,
      ),
      ('next', 'decode_failed', 'cutOff', ReadCause.cutOff),
      ('look', 'inference_failed', null, null),
    ]) {
      final api = FakePoseApi()
        ..failures[call] = PlatformException(code: code, details: details);
      final outcome = await _measure(api, _anyone);
      expect(
        (outcome as ClipFailed).failure,
        ClipReadFailure(code, cause: cause),
        reason: call,
      );
      expect(api.calls('close'), hasLength(1), reason: call);
    }
  });

  test('other frames than the file lists are a failure', () async {
    final other = FakePoseApi()..otherTimesUs[2] = 1085000;
    final fewer = FakePoseApi()..frames = 3;
    final more = FakePoseApi()..frames = 4;
    more.timesUs.removeLast();
    for (final api in [other, fewer, more]) {
      final outcome = await _measure(api, _anyone);
      expect((outcome as ClipFailed).failure.code, 'decode_failed');
    }
  });

  test(
    'cancel while a look is open: cancelled at once, a late answer is nothing',
    () async {
      final api = FakePoseApi()..gates['look'] = Completer<void>();
      final progress = <int>[];
      final job = _measurer(api)
          .measure(_request(_anyone), onProgress: (d, t) => progress.add(d));
      await pumpEventQueue();
      expect(api.calls('look'), hasLength(1));
      job.cancel();
      job.cancel();
      expect(await job.outcome, isA<ClipCancelled>());
      expect(api.calls('close'), hasLength(1));
      final asked = api.log.length;
      api.gates['look']!.complete();
      await pumpEventQueue();
      expect(progress, isEmpty);
      expect(api.log, hasLength(asked));
    },
  );

  test('cancel while the clip opens starts no following', () async {
    final api = FakePoseApi()..gates['open'] = Completer<void>();
    final job = _measurer(api).measure(_request(_anyone));
    job.cancel();
    expect(await job.outcome, isA<ClipCancelled>());
    api.gates['open']!.complete();
    await pumpEventQueue();
    expect(api.calls('startFollowing'), isEmpty);
    expect(api.calls('close'), hasLength(1));
  });

  test(
    'a session taken by somebody else is cancelled, not a failure',
    () async {
      final api = FakePoseApi()..gates['next'] = Completer<void>();
      final sessions = PoseSessions(api);
      final job = SessionClipMeasurer(
        sessions,
        FollowingHere(api),
      ).measure(_request(_anyone));
      await pumpEventQueue();
      sessions.start();
      api.failures['next'] = PlatformException(code: 'not_open');
      api.gates['next']!.complete();
      expect(await job.outcome, isA<ClipCancelled>());
    },
  );

  test('a region not wholly in the picture answers with nobody', () async {
    final api = FakePoseApi(width: 100, height: 100);
    final eyes = SessionEyes(api, 's', (width: 100, height: 100));
    final answers = await eyes.look(const [
      Region(0, 0, 100, 100),
      Region(90, 0, 20, 10),
      Region(-1, 0, 10, 10),
      Region(0, 0, 10, 0),
    ]);
    expect(answers.map((poses) => poses.length), [1, 0, 0, 0]);
    expect(api.looked.single, hasLength(1));
    expect(await eyes.look(const [Region(0, 99, 1, 2)]), [isEmpty]);
    expect(api.looked, hasLength(1));
  });
}
