// Cancellation publishes nothing, at any step, between clips and after the last step; in an
// isolate it interrupts the running computation; and nothing is left behind for the next run.
import 'dart:convert';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/reliability.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';
import 'motion_inputs.dart';

void main() {
  final document = loadMotionCases();
  final session = casesOf(document, 'sessions').first;
  final personal = PoseSequence.fromJson(session['personal']);
  final reference = PoseSequence.fromJson(session['reference']);

  String run({
    MotionCancellation? cancellation,
    void Function(String)? onStep,
  }) => jsonEncode([
    for (final r in analyzeSession(
      personal: personal,
      reference: reference,
      dominantFoot: Side.right,
      cancellation: cancellation,
      onStep: onStep,
    ))
      r.toJson(),
  ]);

  final baseline = run();

  test('the steps of two clips, in order', () {
    final steps = <String>[];
    run(onStep: steps.add);
    const clip = ['start', 'metrics', 'kicking_side', 'phases', 'observations'];
    expect(steps, [...clip, ...clip, 'publish']);
  });

  // Every cancellation point: during the first clip, during the second and before publishing.
  for (var at = 0; at < 11; at++) {
    test(
      'cancelled at step $at: nothing is returned, nothing runs after it',
      () {
        final cancellation = MotionCancellation();
        final seen = <String>[];
        expect(
          () => run(
            cancellation: cancellation,
            onStep: (step) {
              seen.add(step);
              if (seen.length == at + 1) cancellation.cancel();
            },
          ),
          throwsA(isA<MotionCancelled>()),
        );
        expect(seen, hasLength(at + 1));
        expect(run(), baseline, reason: 'no state may be left behind');
      },
    );
  }

  test('cancelled before it starts: nothing is analysed', () {
    final seen = <String>[];
    expect(
      () => run(cancellation: MotionCancellation()..cancel(), onStep: seen.add),
      throwsA(isA<MotionCancelled>()),
    );
    expect(seen, isEmpty);
  });

  test('a latched cancellation is not undone', () {
    final cancellation = MotionCancellation()..cancel();
    expect(cancellation.isCancelled, isTrue);
    expect(cancellation.check, throwsA(isA<MotionCancelled>()));
  });

  test('the isolate gives the same result as a direct call', () async {
    final job = await startMotionAnalysis([
      ClipRequest(personal, dominantFoot: Side.right),
      ClipRequest(reference),
    ]);
    final results = await job.result;
    expect(jsonEncode([for (final r in results) r.toJson()]), baseline);
    await job.exited;
  });

  test(
    'asked for reliable values only, the isolate refuses the others',
    () async {
      final requests = [
        ClipRequest(personal, dominantFoot: Side.right),
        ClipRequest(reference),
      ];
      final motions = analyzeSession(
        personal: personal,
        reference: reference,
        dominantFoot: Side.right,
      );
      final expected = [
        for (final (i, clip) in [personal, reference].indexed)
          gate(motions[i], assess(clip, motions[i])),
      ];
      final wanted = jsonEncode([for (final r in expected) r.toJson()]);
      expect(
        wanted,
        isNot(baseline),
        reason: 'the case must have such a value',
      );
      final job = await startMotionAnalysis(requests, reliableOnly: true);
      final results = await job.result;
      expect(jsonEncode([for (final r in results) r.toJson()]), wanted);
      await job.exited;
    },
  );

  // Compared with the same three clips run to the end in an isolate (copying included), so that
  // the check holds on a slow or busy machine.
  test('cancel interrupts a long computation in the isolate', () async {
    final long = PoseSequence.fromJson(
      kickClip(session['personal'], seconds: 600, fps: 30),
    );
    final requests = [
      for (var i = 0; i < 3; i++) ClipRequest(long, dominantFoot: Side.right),
    ];
    final whole = Stopwatch()..start();
    final complete = await startMotionAnalysis(requests);
    expect(await complete.result, hasLength(3));
    await complete.exited;
    whole.stop();
    final job = await startMotionAnalysis(requests);
    await Future<void>.delayed(const Duration(milliseconds: 50));
    final waited = Stopwatch()..start();
    job.cancel();
    await expectLater(job.result, throwsA(isA<MotionCancelled>()));
    await job.exited.timeout(const Duration(seconds: 30));
    waited.stop();
    // A kill that waited for the computation would take about as long as the whole run.
    expect(
      waited.elapsed,
      lessThan(whole.elapsed ~/ 2),
      reason: 'whole run ${whole.elapsed}, after cancel ${waited.elapsed}',
    );
    final again = await startMotionAnalysis([
      ClipRequest(personal, dominantFoot: Side.right),
      ClipRequest(reference),
    ]);
    expect(
      jsonEncode([for (final r in await again.result) r.toJson()]),
      baseline,
    );
  });

  test('a refused request keeps its code across the isolate', () async {
    final job = await startMotionAnalysis([
      ClipRequest(personal, dominantFoot: Side.right, contactPtsMs: 99999),
    ]);
    await expectLater(
      job.result,
      throwsA(
        isA<MotionInputException>().having(
          (e) => e.code,
          'code',
          'contact_mark_outside_clip',
        ),
      ),
    );
    await job.exited;
  });

  test('a session rejects mixed-up roles and marks for unknown clips', () {
    expect(
      () => analyzeSession(personal: reference, reference: personal),
      throwsA(isA<MotionInputException>()),
    );
    expect(
      () => analyzeSession(
        personal: personal,
        reference: reference,
        contacts: {'other': 100},
      ),
      throwsA(isA<MotionInputException>()),
    );
  });
}
