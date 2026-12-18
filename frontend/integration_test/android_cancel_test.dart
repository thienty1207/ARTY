// Native cancellation on a real Android runtime (PROMPT-05 A1, ADR-023): withdrawing consent must
// stop the native worker, not only hide its result. Runs on an emulator or device:
//   flutter test integration_test/android_cancel_test.dart -d <android id>
// Same fixtures and delivery as android_probe_test.dart. Synthetic video only.
import 'dart:convert';
import 'dart:io';

import 'package:arty/platform/android_media_probe.dart';
import 'package:arty/platform/media_probe_api.g.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:path_provider/path_provider.dart';

Future<Directory> fixtureDir() async =>
    Directory('${(await getApplicationSupportDirectory()).path}/fixtures');

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  final api = MediaProbeHostApi();
  final evidence = <String, Object?>{};
  late String path;
  late String over;

  setUpAll(() async {
    final dir = await fixtureDir();
    final ready = File('${dir.path}/READY');
    final deadline = DateTime.now().add(const Duration(minutes: 3));
    while (!ready.existsSync() && DateTime.now().isBefore(deadline)) {
      await Future<void>.delayed(const Duration(seconds: 2));
    }
    path = '${dir.path}/duration_60s.mp4';
    over = '${dir.path}/size_over_100mb.mp4';
  });

  tearDownAll(() {
    // ignore: avoid_print
    print('S002_CANCEL_EVIDENCE ${jsonEncode(evidence)}');
  });

  Future<NativeBrightnessResult> timed(
    String id,
    String file,
    int frames,
    String label,
  ) async {
    final watch = Stopwatch()..start();
    final r = await api.measureBrightness(id, file, frames);
    evidence['$label.ms'] = watch.elapsedMilliseconds;
    evidence['$label.sampledFrames'] = r.sampledFrames;
    evidence['$label.cancelled'] = r.cancelled == true;
    return r;
  }

  test(
    'baseline: an uncancelled measurement reads every requested frame',
    () async {
      final r = await timed('base-1', path, 12, 'baseline');
      expect(r.cancelled, isNot(true));
      expect(r.sampledFrames, 12);
      expect(r.meanLuma, isNotNull);
    },
  );

  test('a running measurement stops before reading all its frames', () async {
    final baseMs = evidence['baseline.ms']! as int;
    final future = timed('run-1', path, 12, 'running');
    await Future<void>.delayed(Duration(milliseconds: (baseMs * 0.3).round()));
    await api.cancel('run-1');
    final r = await future;
    expect(r.cancelled, isTrue, reason: 'the worker noticed the cancel');
    expect(r.meanLuma, isNull, reason: 'a cancelled task returns no value');
    expect(
      r.sampledFrames,
      lessThan(12),
      reason: 'it stopped before the last frame',
    );
    expect(
      evidence['running.ms']! as int,
      lessThan(baseMs),
      reason: 'and did not run to the end',
    );
  });

  test(
    'the worker is free again right after a cancel (nothing keeps reading)',
    () async {
      final baseMs = evidence['baseline.ms']! as int;
      final future = timed('run-2', path, 12, 'cancelled2');
      await Future<void>.delayed(
        Duration(milliseconds: (baseMs * 0.2).round()),
      );
      await api.cancel('run-2');
      await future;
      final next = await timed('after-1', path, 12, 'afterCancel');
      expect(next.sampledFrames, 12);
      // If the cancelled task had kept reading, this one would have waited behind it.
      expect(
        evidence['afterCancel.ms']! as int,
        lessThan((baseMs * 1.8).round()),
      );
    },
  );

  test('a task still waiting for the worker is dropped at once, without reading a frame', () async {
    final slow = timed('q-first', path, 12, 'queuedBlocker');
    await Future<void>.delayed(const Duration(milliseconds: 30));
    final watch = Stopwatch()..start();
    final queued = api.measureBrightness('q-second', path, 12);
    await Future<void>.delayed(const Duration(milliseconds: 10));
    await api.cancel('q-second');
    final r = await queued;
    evidence['queued.replyMs'] = watch.elapsedMilliseconds;
    evidence['queued.sampledFrames'] = r.sampledFrames;
    expect(r.cancelled, isTrue);
    expect(r.sampledFrames, 0, reason: 'it never started');
    final first = await slow;
    expect(
      first.cancelled,
      isNot(true),
      reason: 'cancelling one task leaves the other alone',
    );
    expect(first.sampledFrames, 12);
    expect(
      watch.elapsedMilliseconds,
      greaterThanOrEqualTo(evidence['queued.replyMs']! as int),
    );
    expect(
      evidence['queued.replyMs']! as int,
      lessThan(evidence['queuedBlocker.ms']! as int),
      reason: 'answered before the blocking task finished',
    );
  });

  test('a cancel for a finished or unknown task does nothing', () async {
    final r = await api.measureBrightness('done-1', path, 3);
    expect(r.cancelled, isNot(true));
    await api.cancel('done-1'); // already finished
    await api.cancel('never-existed');
    final again = await api.measureBrightness('done-2', path, 3);
    expect(again.cancelled, isNot(true));
    expect(again.sampledFrames, 3);
  });

  test(
    'a cancelled probe returns nothing and leaves no thumbnail behind',
    () async {
      final tmp = (await getTemporaryDirectory()).path;
      final dir = '$tmp/$kArtyMediaDir';
      final future = api.probe(
        'p-1',
        path,
        dir,
        'thumb_cancelled',
        480,
        100000000,
      );
      await api.cancel('p-1');
      final r = await future;
      expect(r.cancelled, isTrue);
      expect(r.thumbnailPath, isNull);
      expect(File('$dir/thumb_cancelled.jpg').existsSync(), isFalse);
    },
  );

  test(
    'a file over the size limit is refused before it is opened or thumbnailed',
    () async {
      final tmp = (await getTemporaryDirectory()).path;
      final dir = '$tmp/$kArtyMediaDir';
      final r = await api.probe('p-2', over, dir, 'thumb_over', 480, 100000000);
      expect(r.failure, NativeProbeFailure.sizeExceeded);
      expect(r.sizeBytes, 100000001);
      expect(r.durationMs, isNull, reason: 'no track was read');
      expect(r.thumbnailPath, isNull);
      expect(File('$dir/thumb_over.jpg').existsSync(), isFalse);
    },
  );

  test('exactly 100 000 000 bytes is still read', () async {
    final tmp = (await getTemporaryDirectory()).path;
    final dir = '${(await fixtureDir()).path}/size_exact_100mb.mp4';
    final r = await api.probe(
      'p-3',
      dir,
      '$tmp/$kArtyMediaDir',
      'thumb_exact',
      480,
      100000000,
    );
    expect(r.failure, isNull);
    expect(r.sizeBytes, 100000000);
    expect(r.durationMs, isNotNull);
  });
}
