import 'package:arty/features/preview/video_input_fakes.dart';
import 'package:arty/features/video_input/application/video_input_controller.dart';
import 'package:arty/features/video_input/application/video_input_providers.dart';
import 'package:arty/features/video_input/application/video_input_state.dart';
import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_manifest.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/presentation/video_input_view.dart';
import 'package:arty/features/video_input/presentation/video_zone.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/pump_app.dart';
import '../support/strict_taps.dart';

/// PROMPT 06 / A1, B1, B2. Everything here starts from the real screen and presses what a user
/// presses. Nothing calls `prepare()`, injects a `SessionRejected` or uses a preview scenario:
/// the only things faked are the adapters (picker, probe, files), which is where the platform
/// is.
///
/// The question these tests answer: when the second clip makes the pair unusable, does the
/// controller that the screen really uses hold a `rejected` manifest, without the user having to
/// reach Confirm (which a rejected clip makes unreachable)?

class _Env {
  /// Metadata for each role's NEXT pick. A role not listed gets a healthy 12 s clip.
  final Map<VideoRole, List<ProbeOutcome>> script = {};
  final List<String> picked = [];
  final files = FakeClipFiles();
  late final FakeMediaProbe probe = FakeMediaProbe(
    onProbe: (media, id) async {
      final role = media.path.contains('/personal_')
          ? VideoRole.personal
          : VideoRole.reference;
      final queue = script[role];
      if (queue != null && queue.isNotEmpty) return queue.removeAt(0);
      return _healthy();
    },
    onBrightness: (_) async => 0.5,
  );
  int _n = 0;

  static ProbeOutcome _healthy() => ProbeSucceeded(
    syntheticMetadata(),
    thumbnail: const ThumbnailRef(width: 90, height: 160, synthetic: true),
  );

  static ProbeOutcome tooLong() => ProbeSucceeded(
    syntheticMetadata(durationMs: 61000),
    thumbnail: const ThumbnailRef(width: 90, height: 160, synthetic: true),
  );

  static ProbeOutcome tooBig() => ProbeSucceeded(
    syntheticMetadata(sizeBytes: 150000000),
    thumbnail: const ThumbnailRef(width: 90, height: 160, synthetic: true),
  );

  List<Override> get overrides => [
    videoPickerProvider.overrideWithValue(
      FakeVideoPicker(
        onPick: (role) async {
          final name = '${role.name}_${_n++}';
          picked.add(name);
          return Picked(
            LocalMediaRef(path: '/cache/$name.mp4', ownedByArty: true),
          );
        },
      ),
    ),
    mediaProbeProvider.overrideWithValue(probe),
    clipFilesProvider.overrideWithValue(files),
  ];
}

Finder _zone(VideoRole role) =>
    find.byWidgetPredicate((w) => w is VideoZone && w.role == role);

final _sheetCheckbox = find.descendant(
  of: find.byType(BottomSheet),
  matching: find.byType(CheckboxListTile),
);

/// The user's own gesture: open the zone of [role], confirm the rights box, let the picker and
/// the probe answer. Works for an empty zone ("Choose video") and a filled one ("Replace video").
Future<void> chooseFor(
  WidgetTester tester,
  VideoRole role, {
  bool replace = false,
}) async {
  final button = find.descendant(
    of: _zone(role),
    matching: find.text(replace ? 'Replace video' : 'Choose video'),
  );
  await tester.ensureVisible(button);
  await tester.tap(button);
  await tester.pumpAndSettle();
  await tester.tap(_sheetCheckbox);
  await tester.pumpAndSettle();
  await tester.tap(
    find.descendant(
      of: find.byType(BottomSheet),
      matching: find.widgetWithText(FilledButton, 'Continue'),
    ),
  );
  await tester.pumpAndSettle();
}

VideoInputState _state(WidgetTester tester) {
  final container = ProviderScope.containerOf(
    tester.element(find.byType(VideoInputView)),
  );
  return container.read(videoInputControllerProvider);
}

Future<void> _open(WidgetTester tester, _Env env) async {
  await pumpArty(tester, overrides: env.overrides);
  await tester.tap(find.text('Analyze technique'));
  await tester.pumpAndSettle();
}

bool _continueEnabled(WidgetTester tester) =>
    tester
        .widget<FilledButton>(find.widgetWithText(FilledButton, 'Continue'))
        .onPressed !=
    null;

void main() {
  failOnMissedTaps();

  group('rejected pair reached through the real screen', () {
    for (final order in [
      (
        'personal ok, then reference too long',
        [VideoRole.personal, VideoRole.reference],
        VideoRole.reference,
      ),
      (
        'reference too long, then personal ok',
        [VideoRole.reference, VideoRole.personal],
        VideoRole.reference,
      ),
      (
        'personal too long, then reference ok',
        [VideoRole.personal, VideoRole.reference],
        VideoRole.personal,
      ),
      (
        'reference ok, then personal too long',
        [VideoRole.reference, VideoRole.personal],
        VideoRole.personal,
      ),
    ]) {
      final (label, sequence, bad) = order;
      testWidgets(label, (tester) async {
        final env = _Env();
        env.script[bad] = [_Env.tooLong()];
        await _open(tester, env);
        // Nothing yet: no manifest of any kind.
        expect(_state(tester).manifest, isNull);

        await chooseFor(tester, sequence[0]);
        // One clip only (even a rejected one): there is no pair to describe.
        expect(
          _state(tester).manifest,
          isNull,
          reason: 'a single clip never makes a manifest',
        );

        await chooseFor(tester, sequence[1]);
        final state = _state(tester);

        // The controller the screen uses holds the rejected manifest.
        final manifest = state.manifest;
        expect(manifest, isNotNull, reason: 'rejected manifest must exist');
        expect(manifest!.status, ManifestStatus.rejected);
        final badClip = bad == VideoRole.personal
            ? manifest.personal
            : manifest.reference;
        final goodClip = bad == VideoRole.personal
            ? manifest.reference
            : manifest.personal;
        expect(badClip.rejections, [RejectionReason.durationExceeded]);
        expect(goodClip.rejections, isEmpty);
        expect(manifest.processingConsentAt, isNull);
        expect(manifest.dominantFoot, isNull);

        // The user sees the pair refused, and cannot go on as if it were ready.
        expect(find.text("These videos can't be compared yet"), findsOneWidget);
        expect(find.text('Videos ready'), findsNothing);
        expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
        expect(_continueEnabled(tester), isFalse);
        // Still on Add: no step was skipped.
        expect(find.text('Step 2 of 3: Review'), findsNothing);
        expect(find.text('Step 3 of 3: Confirm'), findsNothing);
        // Nothing was started: no brightness measuring for the rejected clip, and no clip of it
        // keeps a copy of the video.
        final rejectedClip = _state(tester).session.clipFor(bad)!;
        expect(rejectedClip.rejected, isTrue);
        expect(rejectedClip.media, isNull);
      });
    }

    testWidgets('both clips refused: each keeps its own reason', (
      tester,
    ) async {
      final env = _Env();
      env.script[VideoRole.personal] = [_Env.tooBig()];
      env.script[VideoRole.reference] = [_Env.tooLong()];
      await _open(tester, env);
      await chooseFor(tester, VideoRole.personal);
      await chooseFor(tester, VideoRole.reference);
      final manifest = _state(tester).manifest!;
      expect(manifest.status, ManifestStatus.rejected);
      expect(manifest.personal.rejections, [RejectionReason.sizeExceeded]);
      expect(manifest.reference.rejections, [RejectionReason.durationExceeded]);
      expect(find.textContaining('longer than 60 seconds'), findsWidgets);
      expect(find.textContaining('larger than'), findsWidgets);
    });

    testWidgets('replacing the refused clip with a usable one recovers', (
      tester,
    ) async {
      final env = _Env();
      env.script[VideoRole.reference] = [_Env.tooLong()];
      await _open(tester, env);
      await chooseFor(tester, VideoRole.personal);
      await chooseFor(tester, VideoRole.reference);
      expect(_state(tester).manifest?.status, ManifestStatus.rejected);

      await chooseFor(tester, VideoRole.reference, replace: true);
      final state = _state(tester);
      expect(state.manifest, isNull, reason: 'the old rejection is gone');
      expect(state.session.reference!.rejected, isFalse);
      expect(find.text("These videos can't be compared yet"), findsNothing);
      // The old one's files were released, and the user is not pushed forward.
      expect(find.text('Step 1 of 3: Add videos'), findsOneWidget);
      expect(_continueEnabled(tester), isTrue);
      // Ready is not claimed: the user has not confirmed anything yet.
      expect(find.text('Videos ready'), findsNothing);
    });

    testWidgets('removing a clip withdraws the rejected manifest', (
      tester,
    ) async {
      final env = _Env();
      env.script[VideoRole.reference] = [_Env.tooLong()];
      await _open(tester, env);
      await chooseFor(tester, VideoRole.personal);
      await chooseFor(tester, VideoRole.reference);
      expect(_state(tester).manifest?.status, ManifestStatus.rejected);

      await tester.tap(
        find.descendant(
          of: _zone(VideoRole.personal),
          matching: find.text('Remove'),
        ),
      );
      await tester.pumpAndSettle();
      expect(_state(tester).manifest, isNull);
      expect(find.text("These videos can't be compared yet"), findsNothing);
      // The refused clip is still explained at its own zone.
      expect(find.textContaining('longer than 60 seconds'), findsWidgets);
    });

    testWidgets(
      'a file that cannot be read makes no manifest and no metadata',
      (tester) async {
        final env = _Env();
        env.script[VideoRole.reference] = [
          const ProbeFailed(RejectionReason.unreadable),
        ];
        await _open(tester, env);
        await chooseFor(tester, VideoRole.personal);
        await chooseFor(tester, VideoRole.reference);
        final state = _state(tester);
        expect(state.manifest, isNull);
        expect(state.session.reference, isNull, reason: 'no invented clip');
        expect(state.reference.failure, RejectionReason.unreadable);
      },
    );

    testWidgets('two usable clips do not make a manifest by themselves', (
      tester,
    ) async {
      final env = _Env();
      await _open(tester, env);
      await chooseFor(tester, VideoRole.personal);
      await chooseFor(tester, VideoRole.reference);
      expect(_state(tester).manifest, isNull);
      expect(find.text('Videos ready'), findsNothing);
    });
  });
}
