// W18: whose clip is it, and whose contact mark. The session rules and their codes are in
// tests/evidence/SPEC-003/contracts/README.md ("Phiên hai clip"); they hold for analyzeSession
// and in the isolate.
//
// Assumed seam for the isolate, with no new API: a startMotionAnalysis list of exactly two
// requests, one holding a personal pose and one a reference pose, is a session. Other lists (one
// clip, or a batch of the same clip as motion_cancellation_test.dart runs) stay as they are.
import 'dart:convert';

import 'package:arty/features/motion/application/analyze_motion.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/domain/motion_result.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:flutter_test/flutter_test.dart';

import 'motion_cases.dart';

Matcher _refusedWith(String code) =>
    throwsA(isA<MotionInputException>().having((e) => e.code, 'code', code));

/// Either the reader refuses the empty id or the session does; both name it.
final _refusedEmptyId = throwsA(
  predicate<Object>(
    (e) => '$e'.contains('invalid_clip_id') || '$e'.contains('clip_id_invalid'),
    'names the empty clip id',
  ),
);

const _badIds = [
  'a clip',
  'clip_1',
  '../etc/passwd',
  'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', // 65
  'clip-é',
  'clip-1\n',
];

void main() {
  final shared = casesOf(loadMotionCases(), 'sessions').first;

  /// One of the shared session's clips, renamed or recast.
  PoseSequence clip(String which, {String? id, String? role}) {
    final document =
        jsonDecode(jsonEncode(shared[which])) as Map<String, Object?>;
    if (id != null) document['clip_id'] = id;
    if (role != null) document['role'] = role;
    return PoseSequence.fromJson(document);
  }

  PoseSequence personal([String? id]) => clip('personal', id: id);
  PoseSequence reference([String? id]) => clip('reference', id: id);

  List<(String, int?)> marks(List<ClipMotion> results) => [
    for (final r in results) (r.clipId, r.contact.ptsMs),
  ];

  /// The session is refused with [code] and no clip was started.
  void expectRefusedBeforeAnalysis(
    String code, {
    required PoseSequence first,
    required PoseSequence second,
    Map<String, int> contacts = const {},
  }) {
    final steps = <String>[];
    expect(
      () => analyzeSession(
        personal: first,
        reference: second,
        contacts: contacts,
        onStep: steps.add,
      ),
      _refusedWith(code),
    );
    expect(steps, isEmpty, reason: 'a clip was started');
  }

  group('ids', () {
    test('as reported: one id and one mark would reach both clips', () {
      expectRefusedBeforeAnalysis(
        'clip_id_duplicate',
        first: personal('clip-same'),
        second: reference('clip-same'),
        contacts: {'clip-same': 1500},
      );
    });

    test('one id without a mark is refused too', () {
      expectRefusedBeforeAnalysis(
        'clip_id_duplicate',
        first: personal('clip-same'),
        second: reference('clip-same'),
      );
    });

    for (final id in _badIds) {
      for (final which in ['personal', 'reference']) {
        test('${jsonEncode(id)} as the $which id is refused', () {
          expectRefusedBeforeAnalysis(
            'clip_id_invalid',
            first: which == 'personal' ? personal(id) : personal(),
            second: which == 'reference' ? reference(id) : reference(),
          );
        });
      }
    }

    test('an empty id is refused', () {
      expect(
        () => analyzeSession(personal: personal(''), reference: reference()),
        _refusedEmptyId,
      );
    });

    test('the edges of the id form are accepted', () {
      for (final id in ['a', 'A' * 64, 'clip-1']) {
        final results = analyzeSession(
          personal: personal(id),
          reference: reference(),
        );
        expect(results.first.clipId, id);
      }
    });

    test('two ids with the same content are accepted', () {
      final results = analyzeSession(
        personal: personal('clip-a'),
        reference: clip('personal', id: 'clip-b', role: 'reference'),
        contacts: {'clip-b': 500},
      );
      expect(marks(results), [('clip-a', null), ('clip-b', 500)]);
    });
  });

  group('roles', () {
    for (final (first, second) in [
      ('reference', 'personal'),
      ('personal', 'personal'),
      ('reference', 'reference'),
      ('single', 'single'),
      ('personal', 'single'),
    ]) {
      test('$first then $second is refused', () {
        expectRefusedBeforeAnalysis(
          'role_mismatch',
          first: clip('personal', role: first),
          second: clip('reference', role: second),
        );
      });
    }
  });

  group('contact marks', () {
    final p = personal().clipId;
    final r = reference().clipId;

    for (final (name, contacts, expected)
        in <(String, Map<String, int>, List<int?>)>[
          ('no mark', {}, [null, null]),
          ('the personal clip only', {p: 500}, [500, null]),
          ('the reference only', {r: 700}, [null, 700]),
          ('two different marks', {p: 500, r: 700}, [500, 700]),
        ]) {
      test('$name: each mark reaches the clip it names', () {
        final results = analyzeSession(
          personal: personal(),
          reference: reference(),
          contacts: contacts,
        );
        expect(marks(results), [(p, expected[0]), (r, expected[1])]);
      });
    }

    for (final which in ['personal', 'reference']) {
      PoseSequence chosen() => which == 'personal' ? personal() : reference();

      test('the first and last instant of the $which clip are accepted', () {
        for (final ptsMs in [0, chosen().durationMs]) {
          final results = analyzeSession(
            personal: personal(),
            reference: reference(),
            contacts: {chosen().clipId: ptsMs},
          );
          expect(
            marks(results).where((m) => m.$1 == chosen().clipId).single.$2,
            ptsMs,
          );
        }
      });

      for (final side in ['before', 'after']) {
        test('a mark $side the $which clip is refused before analysis', () {
          expectRefusedBeforeAnalysis(
            'contact_mark_outside_clip',
            first: personal(),
            second: reference(),
            contacts: {
              chosen().clipId: side == 'before' ? -1 : chosen().durationMs + 1,
            },
          );
        });
      }
    }

    test('a mark for a clip that is not in the session is refused', () {
      expectRefusedBeforeAnalysis(
        'contact_unknown_clip',
        first: personal(),
        second: reference(),
        contacts: {p: 500, 'another-clip': 500},
      );
    });
  });

  group('nothing is shared', () {
    test('the dominant foot describes the personal clip only', () {
      final results = analyzeSession(
        personal: personal(),
        reference: reference(),
        dominantFoot: Side.right,
      );
      expect(results[0].kickingSide.dominantFoot, Side.right);
      expect(results[1].kickingSide.dominantFoot, isNull);
    });

    test('a clip on its own gives what it gives in the session', () {
      final session = analyzeSession(
        personal: personal(),
        reference: reference(),
        contacts: {reference().clipId: 700},
      );
      expect(
        jsonEncode(analyzeClip(reference(), contactPtsMs: 700).toJson()),
        jsonEncode(session[1].toJson()),
      );
    });

    for (final first in ['cancelled between the clips', 'refused']) {
      test('a new session after one $first inherits nothing', () {
        final contacts = {personal().clipId: 500, reference().clipId: 700};
        if (first == 'refused') {
          expect(
            () => analyzeSession(
              personal: personal(),
              reference: reference(),
              contacts: {...contacts, reference().clipId: -1},
            ),
            throwsA(isA<MotionInputException>()),
          );
        } else {
          final cancellation = MotionCancellation();
          var started = 0;
          expect(
            () => analyzeSession(
              personal: personal(),
              reference: reference(),
              contacts: contacts,
              cancellation: cancellation,
              onStep: (step) {
                if (step == 'start' && ++started == 2) cancellation.cancel();
              },
            ),
            throwsA(isA<MotionCancelled>()),
          );
        }
        final results = analyzeSession(
          personal: personal(),
          reference: reference(),
        );
        expect(marks(results), [
          (personal().clipId, null),
          (reference().clipId, null),
        ]);
      });
    }
  });

  group('in the isolate', () {
    Future<List<ClipMotion>> run(List<ClipRequest> requests) async {
      final job = await startMotionAnalysis(requests);
      return job.result;
    }

    test('two clips with one id are refused', () async {
      await expectLater(
        run([
          ClipRequest(personal('clip-same'), contactPtsMs: 1500),
          ClipRequest(reference('clip-same')),
        ]),
        _refusedWith('clip_id_duplicate'),
      );
    });

    test('an id outside the manifest form is refused', () async {
      await expectLater(
        run([ClipRequest(personal()), ClipRequest(reference('clip_1'))]),
        _refusedWith('clip_id_invalid'),
      );
    });

    test('the reference before the personal clip is refused', () async {
      await expectLater(
        run([ClipRequest(reference()), ClipRequest(personal())]),
        _refusedWith('role_mismatch'),
      );
    });

    test('a mark outside the second clip is refused', () async {
      await expectLater(
        run([
          ClipRequest(personal()),
          ClipRequest(reference(), contactPtsMs: -1),
        ]),
        _refusedWith('contact_mark_outside_clip'),
      );
    });

    test('each clip keeps its own mark and foot', () async {
      final results = await run([
        ClipRequest(personal(), dominantFoot: Side.right),
        ClipRequest(reference(), contactPtsMs: 700),
      ]);
      expect(marks(results), [
        (personal().clipId, null),
        (reference().clipId, 700),
      ]);
      expect(results[1].kickingSide.dominantFoot, isNull);
    });

    test('one clip on its own needs no session', () async {
      final results = await run([ClipRequest(reference(), contactPtsMs: 700)]);
      expect(marks(results), [(reference().clipId, 700)]);
    });
  });
}
