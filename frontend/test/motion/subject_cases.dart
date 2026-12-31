// The recorded decisions about the chosen person (tests/contract/subject_cases.v1.json.gz, written
// by backend/tests/support/subject_cases.py), and the native side that answers from them.
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:arty/features/motion/domain/selection/pictures.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';

typedef Json = Map<String, Object?>;

/// `ARTY_SUBJECT_CASES` names another file, such as many drawn scenes that are not kept.
List<Json> loadSubjectCases() {
  final path =
      Platform.environment['ARTY_SUBJECT_CASES'] ??
      '../tests/contract/subject_cases.v1.json.gz';
  final text = utf8.decode(gzip.decode(File(path).readAsBytesSync()));
  final document = jsonDecode(text) as Json;
  if (document['schema'] != 'arty.subject_cases/1') {
    throw StateError('unknown schema ${document['schema']}');
  }
  return objects(document['cases']);
}

List<Json> objects(Object? list) => (list! as List<Object?>).cast<Json>();

List<int> integers(Object? list) => (list! as List<Object?>).cast<int>();

PictureSize sizeOf(Json scene) {
  final [width, height] = integers(scene['size']);
  return (width: width, height: height);
}

SubjectChoice choiceOf(Json data) {
  final timeMs = data['time_ms']! as int;
  double at(Object? shape, String side) =>
      ((shape! as Json)[side]! as num).toDouble();
  if (data['point'] case final point?) {
    return PointChoice(timeMs, x: at(point, 'x'), y: at(point, 'y'));
  }
  final box = data['box'];
  return BoxChoice(
    timeMs,
    left: at(box, 'left'),
    top: at(box, 'top'),
    right: at(box, 'right'),
    bottom: at(box, 'bottom'),
  );
}

Pose poseOf(Object? values) => Pose(
  Float64List.fromList([
    for (final value in (values! as List<Object?>).cast<num?>())
      value?.toDouble() ?? double.nan,
  ]),
);

class UnexpectedCall implements Exception {
  UnexpectedCall(this.message);

  final String message;

  @override
  String toString() => 'UnexpectedCall: $message';
}

/// Answers the recorded calls of one frame, in their order and only for the same region or
/// positions. Python asks for one region at a time; one call here may carry several, and the
/// colours that Python asked for between them come after it.
class RecordedEyes implements FrameEyes {
  RecordedEyes(Json scene)
    : _palette = [
        for (final colour
            in (scene['palette']! as List<Object?>).cast<String>())
          [
            for (final at in const [0, 2, 4])
              int.parse(colour.substring(at, at + 2), radix: 16),
          ],
      ];

  final List<List<int>> _palette;
  List<Json> _left = [];
  int calls = 0;
  int looks = 0;
  int regions = 0;

  void show(Json frame) => _left = [...objects(frame['calls'])];

  /// What Python asked for and Dart did not.
  List<String> get unasked => [for (final call in _left) _kind(call)];

  static String _kind(Json call) =>
      call.containsKey('look') ? 'look ${call['look']}' : 'colours';

  @override
  Future<List<List<Pose>>> look(List<Region> regions) async {
    calls++;
    looks++;
    this.regions += regions.length;
    if (regions.isEmpty || regions.length > 4) {
      throw UnexpectedCall('${regions.length} regions in one call');
    }
    return [
      for (final (i, region) in regions.indexed)
        _look(region, i == 0 ? 0 : _left.indexWhere((c) => c['look'] != null)),
    ];
  }

  List<Pose> _look(Region region, int at) {
    final call = at >= 0 && at < _left.length ? _left.removeAt(at) : null;
    if (call == null || '${call['look']}' != '$region') {
      throw UnexpectedCall(
        'look $region instead of ${call == null ? 'nothing' : _kind(call)}',
      );
    }
    return [for (final pose in call['poses']! as List<Object?>) poseOf(pose)];
  }

  @override
  Future<Uint8List> colours(Int32List xy) async {
    calls++;
    final call = _left.isEmpty ? null : _left.removeAt(0);
    if (call == null || call.containsKey('look')) {
      throw UnexpectedCall(
        'colours instead of ${call == null ? 'nothing' : _kind(call)}',
      );
    }
    var i = 0;
    for (final grid in (call['at']! as List<Object?>).cast<List<Object?>>()) {
      final [columns, rows] = [integers(grid[0]), integers(grid[1])];
      for (final y in rows) {
        for (final x in columns) {
          if (i + 1 >= xy.length || xy[i] != x || xy[i + 1] != y) {
            throw UnexpectedCall('position ${i ~/ 2} is not ($x, $y)');
          }
          i += 2;
        }
      }
    }
    if (i != xy.length) throw UnexpectedCall('${xy.length ~/ 2} positions');
    return Uint8List.fromList([
      for (final one in (call['rgb']! as String).codeUnits)
        ..._palette[one - 48],
    ]);
  }
}
