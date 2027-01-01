// The reader of the choose-person screens over the native pose session.
import 'dart:async';

import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_frame_reader.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'pose_api_fake.dart';

SessionFrameReader _reader(FakePoseApi api) =>
    SessionFrameReader(PoseSessions(api), 'clip.mp4');

Matcher _fails(String code, [ReadCause? cause]) =>
    throwsA(ClipReadFailure(code, cause: cause));

void main() {
  test('the timeline is that of the clip the session opened', () async {
    final timeline = await _reader(FakePoseApi()).open();
    expect(timeline.moments, const [
      FrameMoment(frameIndex: 0, timeMs: 0),
      FrameMoment(frameIndex: 1, timeMs: 40),
      FrameMoment(frameIndex: 2, timeMs: 80),
      FrameMoment(frameIndex: 3, timeMs: 120),
    ]);
  });

  test(
    'a frame has its own moment and a box around each person, in shares',
    () async {
      final api = FakePoseApi(
        width: 2000,
        poses: [standing(), standing(at: 0.2)],
      );
      final reader = _reader(api);
      await reader.open();
      final shown = await reader.frameAt(2);
      expect(shown.moment, const FrameMoment(frameIndex: 2, timeMs: 80));
      expect(shown.picture, isA<Image>());
      expect(shown.people, hasLength(2));
      final boxes = [...shown.people]..sort((a, b) => a.left.compareTo(b.left));
      for (final (box, left) in [(boxes[0], 0.18), (boxes[1], 0.48)]) {
        expect(box.left, closeTo(left, 1e-9));
        expect(box.top, closeTo(0.35, 1e-9));
        expect(box.right, closeTo(left + 0.04, 1e-9));
        expect(box.bottom, closeTo(0.7, 1e-9));
      }
      // The same frame, the same boxes: the choice is found again.
      expect((await reader.frameAt(2)).people, shown.people);
    },
  );

  test('somebody the engine cannot measure, or reported twice, is offered once or not', () async {
    final reader = _reader(
      FakePoseApi(
        poses: [standing(), standing(), standing(at: 0.8, visibility: 0.2)],
      ),
    );
    await reader.open();
    expect((await reader.frameAt(0)).people, hasLength(1));
  });

  // W44. Nobody answers the channel where the build or the platform has no native engine, as on an
  // iPhone today. That is ARTY's own gap, and another video would not help.
  test('a platform without the engine is not blamed on the video', () async {
    TestWidgetsFlutterBinding.ensureInitialized();
    final reader = SessionFrameReader(
      PoseSessions(PoseSessionHostApi()),
      'clip.mp4',
    );
    await expectLater(reader.open(), _fails('engine_missing'));
    final reason = unreadableReasonFor(const ClipReadFailure('engine_missing'));
    expect(reason, UnreadableReason.appFault);
    expect(reason!.canReplace, isFalse);
    await reader.close();
  });

  test('a picture of another time than the frame is a failure', () async {
    final api = FakePoseApi()..otherTimesUs[1] = 999;
    final reader = _reader(api);
    await reader.open();
    await expectLater(reader.frameAt(1), _fails('decode_failed'));
  });

  test('native errors keep their code and their proven cause', () async {
    final api = FakePoseApi()
      ..failures['open'] = PlatformException(
        code: 'file_missing',
        details: 'permission',
      );
    await expectLater(
      _reader(api).open(),
      _fails('file_missing', ReadCause.permission),
    );
    final other = FakePoseApi()
      ..failures['showFrame'] = PlatformException(
        code: 'unsupported_pixel_format',
        details: 'hdrTransfer',
      );
    final reader = _reader(other);
    await reader.open();
    await expectLater(
      reader.frameAt(0),
      _fails('unsupported_pixel_format', ReadCause.hdrTransfer),
    );
  });

  test(
    'closing while a frame is read: once, and the late answer is cancelled',
    () async {
      final api = FakePoseApi()..gates['showFrame'] = Completer<void>();
      final reader = _reader(api);
      await reader.open();
      final late = expectLater(reader.frameAt(0), _fails('cancelled'));
      await reader.close();
      await reader.close();
      api.gates['showFrame']!.complete();
      await late;
      expect(api.calls('close'), hasLength(1));
      await expectLater(reader.frameAt(0), _fails('cancelled'));
      expect(api.calls('showFrame'), hasLength(1));
    },
  );

  test(
    'a reader closed while it opens stays closed and opens nothing again',
    () async {
      final api = FakePoseApi()..gates['open'] = Completer<void>();
      final reader = _reader(api);
      final opening = expectLater(reader.open(), _fails('cancelled'));
      await reader.close();
      api.gates['open']!.complete();
      await opening;
      expect(api.calls('close'), hasLength(1));
      final never = FakePoseApi();
      final unopened = _reader(never);
      await unopened.close();
      await expectLater(unopened.open(), _fails('cancelled'));
      expect(never.log, isEmpty);
    },
  );

  test(
    'one session at a time: another reader closes the one before first',
    () async {
      final api = FakePoseApi();
      final sessions = PoseSessions(api);
      final first = SessionFrameReader(sessions, 'a.mp4');
      final second = SessionFrameReader(sessions, 'b.mp4');
      await first.open();
      await second.open();
      expect(
        [for (final line in api.log) line.split(' ').first],
        ['open', 'close', 'open'],
      );
      await expectLater(first.frameAt(0), _fails('cancelled'));
      await first.close();
      expect(api.calls('close'), hasLength(1));
      await second.frameAt(0);
    },
  );
}
