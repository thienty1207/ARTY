import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:flutter_test/flutter_test.dart';

import '../support/video_world.dart';

/// PROMPT 09 / B6. Every temporary file of an attempt is released exactly once, in whatever
/// order the answer, the removal and the leaving of the screen happen. `FakeClipFiles` records
/// each call, so a second release of the same file shows up as a second entry.

/// A pick that is still running. A record carries it, because a `Future<Future>` would be
/// flattened and awaited by the caller of the helper.
typedef _Running = ({Future<void> done});

/// Starts a pick of [name] for [role] and leaves the probe unanswered.
Future<_Running> _probing(World w, VideoRole role, String name) async {
  final future = w.controller.pick(role, rightsAcknowledged: true);
  await pumpEventQueue();
  w.picks.last.$2.complete(Picked(media(name)));
  await pumpEventQueue();
  return (done: future);
}

int _released(World w, String name) =>
    w.files.releasedMedia.where((p) => p == '/cache/$name.mp4').length;

void main() {
  for (final (verdict, outcome) in <(String, ProbeOutcome Function())>[
    ('a usable video', good),
    ('a refused video', () => good(durationMs: 61000)),
  ]) {
    // The answer arrives first and the removal right after it, in the same turn: the answer is
    // then stale, although the task was never cancelled in time.
    test('$verdict answered just before Remove is released once', () async {
      final w = World();
      addTearDown(w.dispose);
      final running = await _probing(w, VideoRole.personal, 'x');
      w.probes.last.$3.complete(outcome());
      await w.controller.remove(VideoRole.personal);
      await running.done;
      await pumpEventQueue();
      expect(_released(w, 'x'), 1);
      expect(w.files.releasedClips, hasLength(1));
      expect(w.state.session.personal, isNull);
    });

    test('$verdict answered just before the screen is left', () async {
      final w = World();
      final running = await _probing(w, VideoRole.personal, 'x');
      w.probes.last.$3.complete(outcome());
      w.dispose();
      await running.done;
      await pumpEventQueue();
      expect(_released(w, 'x'), 1);
    });
  }

  test('removing while the file is read releases it once', () async {
    final w = World();
    addTearDown(w.dispose);
    final running = await _probing(w, VideoRole.personal, 'x');
    await w.controller.remove(VideoRole.personal);
    w.probes.last.$3.complete(good()); // late: ignored
    await running.done;
    await pumpEventQueue();
    expect(_released(w, 'x'), 1);
    expect(w.files.releasedClips, isEmpty, reason: 'no clip ever existed');
  });

  test('leaving while the file is read releases it once', () async {
    final w = World();
    final running = await _probing(w, VideoRole.personal, 'x');
    w.dispose();
    await running.done;
    await pumpEventQueue();
    expect(_released(w, 'x'), 1);
  });

  test('quick replaces release every abandoned file once', () async {
    final w = World();
    addTearDown(w.dispose);
    final running = <Future<void>>[];
    for (var i = 0; i < 5; i++) {
      running.add((await _probing(w, VideoRole.personal, 'r$i')).done);
      if (i < 4) await w.controller.remove(VideoRole.personal);
    }
    for (final probe in w.probes) {
      probe.$3.complete(good());
    }
    await Future.wait(running);
    await pumpEventQueue();
    for (var i = 0; i < 4; i++) {
      expect(_released(w, 'r$i'), 1, reason: 'r$i');
    }
    expect(_released(w, 'r4'), 0, reason: 'the last one is held');
    expect(w.state.session.personal!.media!.path, '/cache/r4.mp4');
  });

  test('a probe that times out releases its file once', () async {
    final w = World(backstop: const Duration(milliseconds: 20));
    addTearDown(w.dispose);
    final running = await _probing(w, VideoRole.personal, 'slow');
    await running.done;
    await pumpEventQueue();
    expect(_released(w, 'slow'), 1);
  });

  test(
    'a file both slots point at survives while one of them holds it',
    () async {
      final w = World();
      addTearDown(w.dispose);
      await pickClip(w, VideoRole.personal, 'same');
      await pickClip(w, VideoRole.reference, 'same');
      await w.controller.remove(VideoRole.personal);
      expect(_released(w, 'same'), 0);
      await w.controller.remove(VideoRole.reference);
      expect(_released(w, 'same'), 1);
    },
  );
}
