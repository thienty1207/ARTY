// The parts of the selection against values that come from neither implementation: literals of
// Python's own math module, geometry by hand, and the constants of the engine.
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:arty/features/motion/domain/numbers.dart' as numbers;
import 'package:arty/features/motion/domain/pose_landmarks.dart';
import 'package:arty/features/motion/domain/selection/arithmetic.dart';
import 'package:arty/features/motion/domain/selection/bodies.dart' as bodies;
import 'package:arty/features/motion/domain/selection/pictures.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:arty/features/motion/domain/selection/tracks.dart';
import 'package:flutter_test/flutter_test.dart';

const PictureSize _size = (width: 1000, height: 1000);

/// A picture that is a function of the position.
class _Picture implements FrameEyes {
  _Picture(this.paint);

  List<int> Function(int x, int y) paint;
  Object? error;

  @override
  Future<List<List<Pose>>> look(List<Region> regions) async {
    if (error case final error?) throw error;
    return [for (final _ in regions) const []];
  }

  @override
  Future<Uint8List> colours(Int32List xy) async => Uint8List.fromList([
    for (var i = 0; i < xy.length; i += 2) ...paint(xy[i], xy[i + 1]),
  ]);
}

List<int> Function(int, int) _plain(int grey) =>
    (_, _) => [grey, grey, grey];

/// 1000 pixels from the neck to the feet, with the middle of the torso in the middle.
const _body = bodies.Readable(0, (x: 500, y: 500), [], 1000);

Pose _pose(double x, double y, {double visibility = 1, double presence = 1}) =>
    Pose(
      Float64List.fromList([
        for (var i = 0; i < 33; i++) ...[x, y, 0, visibility, presence],
      ]),
    );

/// Upright, with everything, the wrists or the nose moved by shares of the picture.
Pose _figure({double right = 0, double wristsDown = 0, double noseRight = 0}) {
  const heights = {
    bodies.shoulders: 0.4,
    bodies.elbows: 0.45,
    bodies.wrists: 0.5,
    bodies.hips: 0.5,
    bodies.knees: 0.6,
    bodies.ankles: 0.7,
  };
  final values = Float64List(33 * 5);
  void put(int i, double x, double y) =>
      values.setAll(5 * i, [x + right, y, 0, 0.9, 0.9]);
  for (var i = 0; i < 33; i++) {
    put(i, 0.5, 0.35);
  }
  put(bodies.nose, 0.5 + noseRight, 0.35);
  for (final MapEntry(key: joints, value: y) in heights.entries) {
    final down = joints == bodies.wrists ? wristsDown : 0;
    put(joints.first, 0.45, y + down);
    put(joints.last, 0.55, y + down);
  }
  return Pose(values);
}

void main() {
  group('numbers', () {
    test('distances are those of math.dist, where a plain root is not', () {
      // Printed by CPython 3.14; sqrt(dx * dx + dy * dy) misses each by one last bit.
      for (final (ax, ay, bx, by, expected) in const [
        (
          -9.2245477572841,
          1.5503626945159663,
          -9.40354907978518,
          1.3823386590452966,
          0.24550672078984795,
        ),
        (
          221.72624911086393,
          373.6999324371958,
          -83.19138007103146,
          455.833144140757,
          315.78572648340185,
        ),
        (
          2.4813996995034655,
          1.7504406959030485,
          -2.1366126503669363,
          0.12244000548631695,
          4.8965727107389,
        ),
      ]) {
        expect(distance((x: ax, y: ay), (x: bx, y: by)), expected);
      }
      expect(distance((x: 1, y: 2), (x: 4, y: 6)), 5);
      expect(distance((x: 1, y: 2), (x: 1, y: 2)), 0);
    });

    test('sums are those of sum(), which keeps what a plain sum loses', () {
      expect(sumOf([1e16, 1, -1e16]), 1);
      expect(sumOf(const []), 0);
    });

    test('the middle is the median of the engine', () {
      for (final values in const [
        [3.0],
        [4.0, 1.0],
        [5.0, 1.0, 3.0],
        [0.1, 0.7, 0.2, 0.4],
      ]) {
        expect(middleOf(values), numbers.median(values));
      }
    });
  });

  test('the landmarks have the indexes of the engine', () {
    expect(bodies.nose, landmarkIndex['nose']);
    for (final (joint, indexes) in const [
      ('ear', bodies.ears),
      ('shoulder', bodies.shoulders),
      ('elbow', bodies.elbows),
      ('wrist', bodies.wrists),
      ('hip', bodies.hips),
      ('knee', bodies.knees),
      ('ankle', bodies.ankles),
    ]) {
      expect(indexes, [
        landmarkIndex['left_$joint'],
        landmarkIndex['right_$joint'],
      ]);
    }
  });

  group('regions', () {
    test('a point is looked at in a quarter, a half and the whole', () {
      // Squares of 0.25 and 0.5 of the long side around (192, 540), cut off at the left edge.
      expect(
        PointChoice(
          0,
          x: 0.1,
          y: 0.5,
        ).startRegions((width: 1920, height: 1080)),
        const [
          Region(0, 300, 432, 480),
          Region(0, 60, 672, 960),
          Region(0, 0, 1920, 1080),
        ],
      );
    });

    test('a box gets half its long side on every side', () {
      expect(
        BoxChoice(
          0,
          left: 0.4,
          top: 0.25,
          right: 0.5,
          bottom: 0.5,
        ).startRegions(_size),
        const [Region(275, 125, 350, 500)],
      );
    });

    test('a choice is a time and shares of the picture, in order', () {
      expect(() => PointChoice(0, x: 1.01, y: 0.5), throwsArgumentError);
      expect(() => PointChoice(0, x: double.nan, y: 0), throwsArgumentError);
      expect(
        () => BoxChoice(0, left: 0.5, top: 0, right: 0.5, bottom: 1),
        throwsArgumentError,
      );
      expect(() => PointChoice(-1, x: 0.5, y: 0.5), throwsArgumentError);
      for (final times in const [
        <int>[],
        [40, 40],
        [40, 0],
      ]) {
        expect(
          () => SelectedSubject(
            [for (final time in times) PointChoice(time, x: 0.5, y: 0.5)],
            eyes: _Picture(_plain(0)),
            size: _size,
          ),
          throwsArgumentError,
        );
      }
    });
  });

  group('a landmark', () {
    const region = Region(200, 0, 600, 1000);

    test('outside the region, in the picture, was not seen', () {
      for (final (x, isSeen) in const [
        (0.199, false),
        (0.2, true),
        (0.5, true),
        (0.8, true),
        (0.801, false),
        (1.02, false), // the engine still takes it for a place in the picture
        (1.021, true), // beyond the picture: `out_of_frame` says it better
      ]) {
        final seen = _pose(x, 0.5).seenIn(region, _size);
        expect(seen.x(0).isNaN, !isSeen, reason: '$x');
        expect(seen.presence(0).isNaN, !isSeen, reason: '$x');
      }
      // No edge of the region that is an edge of the picture hides anything.
      expect(_pose(0.5, 1.01).seenIn(region, _size).y(0), 1.01);
    });

    test('is not usable for one reason, in the order of the engine', () {
      expect(_pose(0.5, 0.5).unusableReason(0), isNull);
      expect(_pose(0.5, 1.02).unusableReason(0), isNull);
      expect(_pose(0.5, 1.021).unusableReason(0), 'out_of_frame');
      expect(
        _pose(2, 0.5, visibility: 0.49).unusableReason(0),
        'low_visibility',
      );
      expect(
        _pose(2, 0.5, visibility: 0.49, presence: 0.49).unusableReason(0),
        'low_presence',
      );
      expect(
        _pose(double.nan, 0.5, presence: 0.1).unusableReason(0),
        'non_finite',
      );
    });
  });

  group('the shirt', () {
    Future<bool> isSame(
      List<int> Function(int, int) worn,
      List<int> Function(int, int) now,
    ) async {
      final picture = _Picture(worn);
      final torso = TorsoPatch(picture, _size);
      await torso.remember(_body);
      picture.paint = now;
      return torso.isSame(_body);
    }

    /// Red to the left of [x], blue to the right of it.
    List<int> Function(int, int) halves(int x, {bool turned = false}) =>
        (px, _) => (px < x) != turned ? [255, 0, 0] : [0, 0, 255];

    test('without a pattern is told by its shade, up to 40 steps', () async {
      expect(await isSame(_plain(100), _plain(140)), isTrue);
      expect(await isSame(_plain(100), _plain(141)), isFalse);
      expect(await isSame(_plain(100), _plain(60)), isTrue);
    });

    test('with a pattern is told by the pattern, a little aside too', () async {
      expect(await isSame(halves(500), halves(500)), isTrue);
      expect(await isSame(halves(500), halves(560)), isTrue);
      expect(await isSame(halves(500), halves(500, turned: true)), isFalse);
      expect(await isSame(halves(500), _plain(85)), isFalse);
    });

    test('has a pattern from 0.35 of its brightness on', () async {
      List<int> Function(int, int) greys(int left, int right) => (x, _) {
        final grey = x < 500 ? left : right;
        return [grey, grey, grey];
      };
      // Mean 150: 50 from it is less than 52.5 and 60 is more. For a dark one 25 steps count.
      expect(await isSame(greys(100, 200), greys(200, 100)), isTrue);
      expect(await isSame(greys(90, 210), greys(210, 90)), isFalse);
      expect(await isSame(greys(6, 54), greys(54, 6)), isTrue);
      expect(await isSame(greys(4, 56), greys(56, 4)), isFalse);
    });

    test('is one of the last four', () async {
      final picture = _Picture(_plain(0));
      final torso = TorsoPatch(picture, _size);
      expect(await torso.isSame(_body), isFalse);
      for (final grey in [0, 100, 100, 100]) {
        picture.paint = _plain(grey);
        await torso.remember(_body);
      }
      picture.paint = _plain(0);
      expect(await torso.isSame(_body), isTrue);
      picture.paint = _plain(100);
      await torso.remember(_body);
      picture.paint = _plain(0);
      expect(await torso.isSame(_body), isFalse);
    });
  });

  test('a posture may change by 0.06 body lengths, and 0.5 a second', () {
    // The wrists are one of six parts, so that they may move six times as far.
    for (final (ms, wrists, isSame) in const [
      (0, 0.35, true), // 0.0583
      (0, 0.37, false), // 0.0617
      (40, 0.47, true), // 0.0783 of 0.08
      (40, 0.49, false), // 0.0817
    ]) {
      final still = bodies.Body.of(_figure(), 0, _size)!;
      final down = wrists * still.measured.height / _size.height;
      final now = bodies.Body.of(_figure(wristsDown: down), ms, _size)!;
      expect(bodies.isSamePosture(still, now), isSame, reason: '$ms $wrists');
    }
  });

  test('a face may turn by 0.015 body lengths, and 0.3 a second', () {
    for (final (ms, nose, isSame) in const [
      (0, 0.014, true),
      (0, 0.016, false),
      (40, 0.026, true), // of 0.027
      (40, 0.028, false),
    ]) {
      final still = bodies.Body.of(_figure(), 0, _size)!;
      final right = nose * still.measured.height / _size.width;
      final now = bodies.Body.of(_figure(noseRight: right), ms, _size)!;
      expect(bodies.isSamePosture(still, now), isSame, reason: '$ms $nose');
    }
  });

  test('a size may change by a factor of e^0.25, and e^4 a second', () {
    for (final (ms, change, isSame) in const [
      (0, 0.24, true),
      (0, 0.26, false),
      (0, -0.24, true),
      (0, -0.26, false),
      (40, 0.40, true), // of 0.41
      (40, 0.42, false),
    ]) {
      bodies.Readable sized(int ms, double size) => bodies.Readable(
        ms,
        (x: 0, y: 0),
        [29 * size, 25 * size, null],
        100 * size,
      );
      expect(
        bodies.isSameSize(sized(0, 1), sized(ms, math.exp(change))),
        isSame,
        reason: '$ms $change',
      );
    }
  });

  test('speed is measured over the last 210 ms', () {
    // 0.2 body lengths in 210 ms, so that he gets 0.12 + (0.95 + 5.6 * 0.04) * 0.04 = 0.167 in
    // 40 ms. With that sighting too old, his speed is unknown: 0.12 + 2.2 * 0.04 = 0.208.
    final height = bodies.Body.of(_figure(), 0, _size)!.measured.height;
    bodies.Body at(int ms, double lengths) => bodies.Body.of(
      _figure(right: lengths * height / _size.width),
      ms,
      _size,
    )!;
    for (final (ms, isReached) in const [(210, false), (211, true)]) {
      final track = Track(at(0, 0))
        ..see(at(0, 0))
        ..see(at(ms, 0.2));
      expect(track.reaches(at(ms + 40, 0.39)), isReached, reason: '$ms');
    }
  });

  test('a quarter of his sightings in the shirt make him a double', () {
    expect(isAlike(inHisShirt: 2, sightings: 8, doubt: 0), isTrue);
    expect(isAlike(inHisShirt: 2, sightings: 9, doubt: 0), isFalse);
  });

  test('questions come one at a time and end with an error', () async {
    SelectedSubject subject(_Picture picture) => SelectedSubject(
      [PointChoice(0, x: 0.5, y: 0.5)],
      eyes: picture,
      size: _size,
    );

    final busy = subject(_Picture(_plain(0)));
    final first = busy.detect(0);
    await expectLater(busy.detect(40), throwsStateError);
    expect(await first, isNull);

    final broken = subject(_Picture(_plain(0))..error = 'no decoder');
    await expectLater(broken.detect(0), throwsA('no decoder'));
    await expectLater(broken.detect(40), throwsStateError);
  });
}
