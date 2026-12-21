import 'dart:async';

import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

/// A scripted world: every pick, probe and brightness call is a completer the test resolves,
/// so the order in which asynchronous results arrive is under the test's control.
class World {
  World({Duration backstop = const Duration(seconds: 45)}) {
    picker = FakeVideoPicker(
      onPick: (role) {
        final c = Completer<PickOutcome>();
        picks.add((role, c));
        return c.future;
      },
    );
    probe = FakeMediaProbe(
      onProbe: (media, id) {
        final c = Completer<ProbeOutcome>();
        probes.add((media.path, id, c));
        return c.future;
      },
      onBrightness: (media) {
        final c = Completer<double?>();
        brightness.add((media.path, c));
        return c.future;
      },
    );
    files = FakeClipFiles();
    var n = 0;
    container = ProviderContainer(
      overrides: [
        videoPickerProvider.overrideWithValue(picker),
        probeBackstopProvider.overrideWithValue(backstop),
        mediaProbeProvider.overrideWithValue(probe),
        clipFilesProvider.overrideWithValue(files),
        idGeneratorProvider.overrideWithValue(() => 'id-${n++}'),
        clockProvider.overrideWithValue(() => DateTime.utc(2026, 12, 18, 9)),
      ],
    );
    sub = container.listen(videoInputControllerProvider, (_, _) {});
  }

  late final FakeVideoPicker picker;
  late final FakeMediaProbe probe;
  late final FakeClipFiles files;
  late final ProviderContainer container;
  late final ProviderSubscription<VideoInputState> sub;
  final picks = <(VideoRole, Completer<PickOutcome>)>[];
  final probes = <(String, String, Completer<ProbeOutcome>)>[];
  final brightness = <(String, Completer<double?>)>[];

  VideoInputController get controller =>
      container.read(videoInputControllerProvider.notifier);
  VideoInputState get state => container.read(videoInputControllerProvider);

  void dispose() => container.dispose();
}

LocalMediaRef media(String name, {bool owned = true}) =>
    LocalMediaRef(path: '/cache/$name.mp4', ownedByArty: owned, sizeBytes: 100);

ProbeOutcome good({int? durationMs = 12000, int sizeBytes = 4000000}) =>
    ProbeSucceeded(
      syntheticMetadata(durationMs: durationMs, sizeBytes: sizeBytes),
      thumbnail: const ThumbnailRef(width: 90, height: 160, synthetic: true),
    );

/// Picks one clip all the way: picker returns [name], probe returns [outcome].
Future<void> pickClip(
  World w,
  VideoRole role,
  String name, {
  ProbeOutcome? outcome,
  bool rights = true,
}) async {
  final before = w.picks.length;
  final probesBefore = w.probes.length;
  final future = w.controller.pick(role, rightsAcknowledged: rights);
  await pumpEventQueue();
  if (w.picks.length == before) return; // refused before the picker opened
  w.picks.last.$2.complete(Picked(media(name)));
  await pumpEventQueue();
  if (w.probes.length > probesBefore) {
    w.probes.last.$3.complete(outcome ?? good());
  }
  await future;
}

/// Both clips chosen, answered, consent given, foot and angle set.
Future<void> readyUp(World w, {double? luma}) async {
  await pickClip(w, VideoRole.personal, 'mine');
  await pickClip(w, VideoRole.reference, 'ref');
  // Consent belongs to the pair on screen (Prompt 08), so it is given after both are chosen.
  w.controller.setProcessingConsent(true);
  await pumpEventQueue();
  for (final item in List.of(w.brightness)) {
    if (!item.$2.isCompleted) item.$2.complete(luma);
  }
  await pumpEventQueue();
  for (final role in VideoRole.values) {
    w.controller.setAnswer(role, Question.singlePerson, Answer.yes);
    w.controller.setAnswer(role, Question.fullBody, Answer.yes);
    w.controller.setAnswer(role, Question.lighting, Answer.yes);
  }
  w.controller.setAngleSimilar(Answer.yes);
  w.controller.setDominantFoot(DominantFoot.right);
}

/// Runs the main action on a session that must be ready and returns its manifest.
VideoManifest readyManifest(World w) {
  final outcome = w.controller.prepare();
  expect(outcome, isA<SessionReady>());
  return (outcome as SessionReady).manifest;
}
