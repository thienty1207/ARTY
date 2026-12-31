// A fake of the generated PoseSessionHostApi. It plays made frames, or the frames of a recorded
// case of tests/contract/subject_cases.v1.json.gz, and can be late, fail or be cancelled.
import 'dart:async';
import 'dart:typed_data';

import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import '../motion/subject_cases.dart';

/// Somebody upright: shoulders 0.4, hips 0.5, ankles 0.7, between 0.48 and 0.52 across (of the
/// middle [at]), all of it moved down by [lower]. The box of his landmarks is 0.48, 0.35, 0.52, 0.7.
Float64List standing({
  double at = 0.5,
  double lower = 0,
  double visibility = 0.9,
}) {
  final values = Float64List(33 * 5);
  for (var i = 0; i < 33; i++) {
    final down = switch (i) {
      <= 10 => 0.35,
      11 || 12 => 0.4,
      <= 22 => 0.45,
      23 || 24 => 0.5,
      25 || 26 => 0.6,
      _ => 0.7,
    };
    values.setAll(5 * i, [at + (i.isEven ? 0.02 : -0.02), down + lower]);
    values.setAll(5 * i + 2, [0.0, visibility, 0.9]);
  }
  return values;
}

/// What the model often reports of one person who is alone (P17-24): in the whole picture a second
/// body, a little lower, and one body where it is shown his place only.
List<Float64List> oneBodyTooMany(PixelRegion region) =>
    region.width > 700 ? [standing(), standing(lower: 0.08)] : [standing()];

/// The smallest JPEG-like bytes: the tests never decode them.
final Uint8List somePicture = Uint8List.fromList([0xff, 0xd8, 0xff, 0xd9]);

/// One clip on the native side. All sessions of the fake see the same.
class FakePoseApi extends Fake implements PoseSessionHostApi {
  FakePoseApi({
    this.width = 1000,
    this.height = 1000,
    List<int>? timesUs,
    List<Float64List>? poses,
  }) : timesUs = timesUs ?? [1000000, 1040000, 1080000, 1120000],
       poses = poses ?? [standing()],
       _scene = null;

  /// The recorded case [name]: its frames, and its answers to every look.
  factory FakePoseApi.recorded(String name) {
    final scene = loadSubjectCases().singleWhere((c) => c['name'] == name);
    return FakePoseApi._recorded(scene);
  }

  FakePoseApi._recorded(Json scene)
    : width = sizeOf(scene).width,
      height = sizeOf(scene).height,
      timesUs = [for (final f in objects(scene['frames'])) f['us']! as int],
      poses = [],
      _scene = scene;

  final int width;
  final int height;
  final List<int> timesUs;
  List<Float64List> poses;
  final Json? _scene;
  RecordedEyes? _eyes;

  /// Every call, as `name sessionId`.
  final List<String> log = [];

  /// A call of this name does not answer before the completer does.
  final Map<String, Completer<void>> gates = {};

  /// A call of this name fails.
  final Map<String, PlatformException> failures = {};

  /// Times given by the decoder that are not those of the list, by frame index.
  final Map<int, int> otherTimesUs = {};

  /// How many frames the decoder gives, when not all.
  int? frames;

  final List<List<PixelRegion>> looked = [];
  int _next = 0;

  /// The frame from which nobody is seen while following, or null. A shown frame still has him.
  int? goneFrom;

  /// What is seen in a region while following, when it is not [poses] everywhere.
  List<Float64List> Function(PixelRegion region)? seenIn;

  /// Clips at these paths cannot be read while they are followed.
  final Set<String> badPaths = {};
  final Map<String, String> _paths = {};

  /// The bytes of a shown picture.
  Uint8List picture = somePicture;

  Future<void> _call(String name, String id) async {
    log.add('$name $id');
    final gate = gates[name];
    if (gate != null) await gate.future;
    final failure = failures[name];
    if (failure != null) throw failure;
  }

  Iterable<String> calls(String name) =>
      log.where((line) => line.startsWith('$name '));

  @override
  Future<OpenedClip> open(String sessionId, String path) async {
    await _call('open', sessionId);
    _paths[sessionId] = path;
    return OpenedClip(
      width: width,
      height: height,
      rotationDegrees: 0,
      sourceTimesUs: Int64List.fromList(timesUs),
      mimeType: 'video/avc',
      decoderName: 'a decoder',
    );
  }

  @override
  Future<ShownPicture> showFrame(
    String sessionId,
    int index,
    int maxSide,
    String variant,
  ) async {
    await _call('showFrame', sessionId);
    return ShownPicture(
      // A buffer of its own for every frame, as over the channel.
      jpeg: Uint8List.fromList(picture),
      width: width,
      height: height,
      sourceTimeUs: otherTimesUs[index] ?? timesUs[index],
      seen: SeenPoses(poses: poses),
    );
  }

  @override
  Future<FollowingStarted> startFollowing(
    String sessionId,
    String variant,
  ) async {
    await _call('startFollowing', sessionId);
    _next = 0;
    if (_scene case final scene?) _eyes = RecordedEyes(scene);
    return FollowingStarted(
      modelId: 'a model',
      modelVersion: '1',
      modelSha256: '0' * 64,
      runtime: 'none',
      runtimeVersion: '0',
      maxPoses: 2,
      decoderName: 'a decoder',
      decoderVersion: 'api0',
    );
  }

  @override
  Future<NextFrame?> next(String sessionId) async {
    await _call('next', sessionId);
    if (badPaths.contains(_paths[sessionId])) {
      throw PlatformException(code: 'decode_failed');
    }
    if (_next >= (frames ?? timesUs.length)) return null;
    final index = _next++;
    if (_scene case final scene?) {
      final frame = objects(scene['frames'])[index];
      if (frame.containsKey('calls')) _eyes!.show(frame);
    }
    return NextFrame(
      index: index,
      sourceTimeUs:
          otherTimesUs[index] ??
          (index < timesUs.length ? timesUs[index] : timesUs.last + 40000),
      asListed: index < timesUs.length && !otherTimesUs.containsKey(index),
      converter: 'libyuv',
    );
  }

  @override
  Future<List<SeenPoses>> look(
    String sessionId,
    List<PixelRegion> regions,
  ) async {
    await _call('look', sessionId);
    looked.add(regions);
    if (_eyes case final eyes?) {
      final answers = await eyes.look([
        for (final r in regions) Region(r.left, r.top, r.width, r.height),
      ]);
      return [
        for (final answer in answers)
          SeenPoses(poses: [for (final pose in answer) pose.values]),
      ];
    }
    final gone = goneFrom != null && _next - 1 >= goneFrom!;
    return [
      for (final region in regions)
        SeenPoses(
          poses: gone ? <Float64List>[] : seenIn?.call(region) ?? poses,
        ),
    ];
  }

  @override
  Future<Uint8List> colours(String sessionId, Int32List xy) async {
    await _call('colours', sessionId);
    if (_eyes case final eyes?) return eyes.colours(xy);
    return Uint8List(xy.length ~/ 2 * 3)..fillRange(0, xy.length ~/ 2 * 3, 128);
  }

  @override
  Future<void> cancel(String sessionId) async => log.add('cancel $sessionId');

  @override
  Future<void> close(String sessionId) async => log.add('close $sessionId');
}
