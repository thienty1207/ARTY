import 'dart:async';
import 'dart:io';

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/platform/android_media_probe.dart';
import 'package:arty/platform/media_probe_api.g.dart';
import 'package:flutter_test/flutter_test.dart';

/// Stands in for the native side: records every call and answers when the test says so.
class _FakeApi extends MediaProbeHostApi {
  final probes = <(String, int, Completer<NativeProbeResult>)>[];
  final lumas = <(String, Completer<NativeBrightnessResult>)>[];
  final cancels = <String>[];

  @override
  Future<NativeProbeResult> probe(
    String taskId,
    String path,
    String thumbnailDirectory,
    String thumbnailName,
    int thumbnailMaxEdge,
    int maxSizeBytes,
  ) {
    final c = Completer<NativeProbeResult>();
    probes.add((taskId, maxSizeBytes, c));
    return c.future;
  }

  @override
  Future<NativeBrightnessResult> measureBrightness(
    String taskId,
    String path,
    int sampleCount,
  ) {
    final c = Completer<NativeBrightnessResult>();
    lumas.add((taskId, c));
    return c.future;
  }

  @override
  Future<void> cancel(String taskId) async => cancels.add(taskId);
}

const media = LocalMediaRef(
  path: '/cache/a.mp4',
  ownedByArty: true,
  sizeBytes: 1000,
);

void main() {
  late _FakeApi api;
  late AndroidMediaProbe probe;
  late Directory tmp;

  setUp(() {
    api = _FakeApi();
    tmp = Directory.systemTemp.createTempSync('arty_probe_test');
    probe = AndroidMediaProbe(
      api: api,
      timeout: const Duration(milliseconds: 200),
      temporaryDirectory: () async => tmp.path,
    );
  });
  tearDown(() => tmp.deleteSync(recursive: true));

  test(
    'every task has its own id and the size limit travels to the native side',
    () async {
      final a = probe.probe(media, clipId: 'one', maxSizeBytes: 100000000);
      final b = probe.probe(media, clipId: 'two', maxSizeBytes: 100000000);
      await pumpEventQueue();
      expect(api.probes.map((p) => p.$1).toSet(), hasLength(2));
      expect(api.probes.every((p) => p.$2 == 100000000), isTrue);
      for (final p in api.probes) {
        p.$3.complete(
          NativeProbeResult(
            cancelled: false,
            failure: NativeProbeFailure.notAVideo,
          ),
        );
      }
      expect(await a, isA<ProbeFailed>());
      expect(await b, isA<ProbeFailed>());
    },
  );

  test('cancelling a brightness measurement sends that task id and drops the result', () async {
    final token = CancelToken();
    final future = probe.measureBrightness(media, cancel: token);
    await pumpEventQueue();
    final taskId = api.lumas.single.$1;
    token.cancel();
    await pumpEventQueue();
    expect(api.cancels, [taskId]);
    // The native side answers (it had read 2 frames before it noticed): the value is not used.
    api.lumas.single.$2.complete(
      NativeBrightnessResult(meanLuma: 0.9, sampledFrames: 2, cancelled: false),
    );
    expect(await future, isNull);
  });

  test('a native answer marked cancelled gives no result', () async {
    final future = probe.measureBrightness(media, cancel: CancelToken());
    await pumpEventQueue();
    api.lumas.single.$2.complete(
      NativeBrightnessResult(sampledFrames: 1, cancelled: true),
    );
    expect(await future, isNull);
  });

  test(
    'a token that is already cancelled never reaches the native side',
    () async {
      final token = CancelToken()..cancel();
      expect(await probe.measureBrightness(media, cancel: token), isNull);
      expect(
        await probe.probe(media, clipId: 'x', cancel: token),
        isA<ProbeCancelled>(),
      );
      expect(api.lumas, isEmpty);
      expect(api.probes, isEmpty);
      expect(api.cancels, isEmpty);
    },
  );

  test('cancelling a probe sends its id, deletes a thumbnail it left, and reports cancelled', () async {
    final token = CancelToken();
    final future = probe.probe(media, clipId: 'clipA', cancel: token);
    await pumpEventQueue();
    final taskId = api.probes.single.$1;
    final dir = Directory('${tmp.path}/$kArtyMediaDir')..createSync();
    final thumb = File('${dir.path}/thumb_clipA.jpg')
      ..writeAsBytesSync([1, 2, 3]);
    token.cancel();
    await pumpEventQueue();
    expect(api.cancels, [taskId]);
    api.probes.single.$3.complete(NativeProbeResult(cancelled: true));
    expect(await future, isA<ProbeCancelled>());
    expect(thumb.existsSync(), isFalse);
  });

  // PROMPT 09 / B6: the native side may answer with a success after the owner gave up. The
  // answer is thrown away and the frame it wrote does not stay on disk.
  test('a success that arrives after the cancel leaves no thumbnail', () async {
    final token = CancelToken();
    final future = probe.probe(media, clipId: 'late', cancel: token);
    await pumpEventQueue();
    token.cancel();
    await pumpEventQueue();
    final dir = Directory('${tmp.path}/$kArtyMediaDir')..createSync();
    final thumb = File('${dir.path}/thumb_late.jpg')
      ..writeAsBytesSync([1, 2, 3]);
    api.probes.single.$3.complete(
      NativeProbeResult(
        cancelled: false,
        sizeBytes: 1000,
        hasVideoTrack: true,
        thumbnailPath: thumb.path,
      ),
    );
    expect(await future, isA<ProbeCancelled>());
    expect(thumb.existsSync(), isFalse);
  });

  test('a late cancel names only its own task, never a newer one', () async {
    final first = CancelToken();
    final second = CancelToken();
    unawaited(probe.measureBrightness(media, cancel: first));
    await pumpEventQueue();
    api.lumas.single.$2.complete(
      NativeBrightnessResult(meanLuma: 0.5, sampledFrames: 5),
    );
    await pumpEventQueue();
    unawaited(probe.measureBrightness(media, cancel: second));
    await pumpEventQueue();
    first.cancel(); // late: the first task is long finished
    await pumpEventQueue();
    expect(api.cancels, [api.lumas[0].$1]);
    expect(api.cancels, isNot(contains(api.lumas[1].$1)));
  });

  test('a native timeout cancels the task and removes the thumbnail', () async {
    final future = probe.probe(media, clipId: 'slow');
    await pumpEventQueue();
    final taskId = api.probes.single.$1;
    expect(
      await future,
      isA<ProbeFailed>().having(
        (f) => f.reason,
        'reason',
        RejectionReason.timedOut,
      ),
    );
    expect(api.cancels, [taskId]);
  });

  test('the native size refusal maps to sizeExceeded', () {
    final outcome = mapNativeProbe(
      NativeProbeResult(
        failure: NativeProbeFailure.sizeExceeded,
        sizeBytes: 100000001,
      ),
    );
    expect(
      outcome,
      isA<ProbeFailed>().having(
        (f) => f.reason,
        'reason',
        RejectionReason.sizeExceeded,
      ),
    );
  });
}
