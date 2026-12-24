/// PoseSequence v1, the input of the motion engine: the same document and the same rules as
/// the Python reference (`backend/app/modules/pose/domain.py`). Unknown fields, wrong types and
/// a sequence that contradicts its own frames are refused.
library;

import 'pose_landmarks.dart';

/// A document that is not a valid PoseSequence v1 (or not the contract it claims).
class PoseFormatException implements Exception {
  PoseFormatException(this.message);

  final String message;

  @override
  String toString() => 'PoseFormatException: $message';
}

enum FrameStatus {
  pose('pose'),
  noPose('no_pose'),
  multiplePeople('multiple_people'),
  noTimestamp('no_timestamp'),
  badTimestamp('bad_timestamp');

  const FrameStatus(this.wireName);

  final String wireName;

  /// Frames with a usable time that the model looked at.
  bool get analysed => this == pose || this == noPose || this == multiplePeople;

  static FrameStatus parse(Object? value) => values.firstWhere(
    (s) => s.wireName == value,
    orElse: () => throw PoseFormatException('unknown frame status $value'),
  );
}

const _unusableReasons = {
  'non_finite',
  'low_presence',
  'low_visibility',
  'out_of_frame',
};
const _roles = {'personal', 'reference', 'single'};
const _sources = {'python_reference', 'android_native', 'fake'};

class PoseFrame {
  PoseFrame({
    required this.index,
    required this.sourcePtsMs,
    required this.ptsMs,
    required this.status,
    required this.posesDetected,
    required this.landmarks,
    required this.unusable,
  });

  final int index;
  final int? sourcePtsMs;
  final int? ptsMs;
  final FrameStatus status;
  final int? posesDetected;

  /// 33 rows of [x, y, z, visibility, presence]; only for [FrameStatus.pose].
  final List<List<double?>>? landmarks;
  final Map<String, List<int>>? unusable;

  /// Landmark indexes that must not be measured.
  Set<int> get unusableIndexes => {
    for (final indexes in (unusable ?? const {}).values) ...indexes,
  };

  static PoseFrame _parse(Object? data) {
    final map = _object(
      data,
      required: const {
        'index',
        'source_pts_ms',
        'pts_ms',
        'status',
        'poses_detected',
      },
      optional: const {'landmarks', 'unusable'},
    );
    final status = FrameStatus.parse(map['status']);
    final rows = map['landmarks'];
    List<List<double?>>? landmarks;
    if (rows != null) {
      landmarks = [
        for (final row in _list(rows))
          [for (final value in _list(row)) _optionalDouble(value)],
      ];
    }
    final reasons = map['unusable'];
    Map<String, List<int>>? unusable;
    if (reasons != null) {
      if (reasons is! Map<String, Object?>) {
        throw PoseFormatException('unusable must be an object');
      }
      unusable = {
        for (final entry in reasons.entries)
          if (_unusableReasons.contains(entry.key))
            entry.key: [for (final i in _list(entry.value)) _int(i)]
          else
            entry.key: throw PoseFormatException(
              'unknown unusable reason ${entry.key}',
            ),
      };
    }
    if (status == FrameStatus.pose) {
      if (landmarks == null ||
          landmarks.length != landmarkCount ||
          landmarks.any((row) => row.length != 5)) {
        throw PoseFormatException(
          'a pose frame carries 33 landmarks of 5 values',
        );
      }
    } else if (landmarks != null || unusable != null) {
      throw PoseFormatException('only a frame with one pose carries landmarks');
    }
    return PoseFrame(
      index: _int(map['index']),
      sourcePtsMs: _optionalInt(map['source_pts_ms']),
      ptsMs: _optionalInt(map['pts_ms']),
      status: status,
      posesDetected: _optionalInt(map['poses_detected']),
      landmarks: landmarks,
      unusable: unusable,
    );
  }
}

class FrameCoverage {
  const FrameCoverage({
    required this.framesDecoded,
    required this.framesAnalyzed,
    required this.framesWithOnePose,
    required this.framesNoPose,
    required this.framesMultiplePeople,
    required this.framesWithoutUsableTimestamp,
    required this.poseRatio,
  });

  final int framesDecoded;
  final int framesAnalyzed;
  final int framesWithOnePose;
  final int framesNoPose;
  final int framesMultiplePeople;
  final int framesWithoutUsableTimestamp;

  /// frames_with_one_pose / frames_decoded; frames without a pose stay in the denominator.
  final double? poseRatio;
}

class PoseSequence {
  PoseSequence._({
    required this.clipId,
    required this.role,
    required this.displayWidth,
    required this.displayHeight,
    required this.durationMs,
    required this.frames,
    required this.coverage,
    required this._json,
  });

  final String clipId;
  final String role;
  final int displayWidth;
  final int displayHeight;
  final int durationMs;
  final List<PoseFrame> frames;
  final FrameCoverage coverage;
  final Map<String, Object?> _json;

  /// The document this sequence was read from.
  Map<String, Object?> toJson() => Map.unmodifiable(_json);

  static PoseSequence fromJson(Object? data) {
    final map = _object(
      data,
      required: const {
        'clip_id',
        'role',
        'source',
        'model',
        'decoder',
        'thresholds',
        'num_poses',
        'display_width',
        'display_height',
        'start_source_pts_ms',
        'duration_ms',
        'frames',
        'coverage',
      },
      optional: const {'schema_version', 'coordinate_space', 'landmark_set'},
    );
    _constant(map, 'schema_version', 1);
    _constant(map, 'coordinate_space', 'display_normalized');
    _constant(map, 'landmark_set', 'mediapipe_pose_33');
    final role = _string(map['role']);
    if (!_roles.contains(role)) throw PoseFormatException('unknown role $role');
    if (!_sources.contains(_string(map['source']))) {
      throw PoseFormatException('unknown source ${map['source']}');
    }
    _model(map['model']);
    _decoder(map['decoder']);
    _thresholds(map['thresholds']);
    _int(map['num_poses']);
    _optionalInt(map['start_source_pts_ms']);
    final sequence = PoseSequence._(
      clipId: _string(map['clip_id']),
      role: role,
      displayWidth: _int(map['display_width']),
      displayHeight: _int(map['display_height']),
      durationMs: _int(map['duration_ms']),
      frames: List.unmodifiable([
        for (final frame in _list(map['frames'])) PoseFrame._parse(frame),
      ]),
      coverage: _coverage(map['coverage']),
      json: map,
    );
    sequence._statesWhatItsFramesShow();
    return sequence;
  }

  /// The engine reads the coverage and the times, so they must follow from the frames.
  void _statesWhatItsFramesShow() {
    for (var i = 0; i < frames.length; i++) {
      if (frames[i].index != i) {
        throw PoseFormatException('frame indexes must count from 0 in order');
      }
    }
    int? previous;
    for (final frame in frames) {
      if (frame.status.analysed) {
        final time = frame.ptsMs;
        if (time == null || (previous == null ? time != 0 : time <= previous)) {
          throw PoseFormatException(
            'times of analysed frames must start at 0 and increase',
          );
        }
        previous = time;
      } else if (frame.ptsMs != null) {
        throw PoseFormatException(
          'a frame without a usable time has no pts_ms',
        );
      }
    }
    int count(bool Function(FrameStatus) test) =>
        frames.where((f) => test(f.status)).length;
    final one = count((s) => s == FrameStatus.pose);
    final c = coverage;
    if (c.framesDecoded != frames.length ||
        c.framesAnalyzed != count((s) => s.analysed) ||
        c.framesWithOnePose != one ||
        c.framesNoPose != count((s) => s == FrameStatus.noPose) ||
        c.framesMultiplePeople !=
            count((s) => s == FrameStatus.multiplePeople) ||
        c.framesWithoutUsableTimestamp != count((s) => !s.analysed)) {
      throw PoseFormatException('coverage does not match the frames');
    }
    final ratio = c.poseRatio;
    if ((ratio == null) != frames.isEmpty ||
        (ratio != null && (ratio - one / frames.length).abs() > 5e-5 + 1e-9)) {
      throw PoseFormatException('coverage does not match the frames');
    }
    if (durationMs != (previous ?? 0)) {
      throw PoseFormatException('duration_ms must be the last analysed time');
    }
  }
}

void _model(Object? data) {
  final map = _object(
    data,
    required: const {
      'model_id',
      'variant',
      'version',
      'sha256',
      'runtime',
      'runtime_version',
    },
  );
  for (final value in map.values) {
    _string(value);
  }
}

void _decoder(Object? data) {
  final map = _object(
    data,
    required: const {
      'name',
      'version',
      'codec',
      'rotation_degrees',
      'coded_width',
      'coded_height',
    },
  );
  _string(map['name']);
  _string(map['version']);
  if (map['codec'] != null) _string(map['codec']);
  if (!const {0, 90, 180, 270}.contains(_int(map['rotation_degrees']))) {
    throw PoseFormatException('rotation must be a quarter turn');
  }
  _int(map['coded_width']);
  _int(map['coded_height']);
}

void _thresholds(Object? data) {
  final map = _object(
    data,
    required: const {
      'version',
      'min_visibility',
      'min_presence',
      'edge_margin',
      'source',
    },
  );
  _int(map['version']);
  _double(map['min_visibility']);
  _double(map['min_presence']);
  _double(map['edge_margin']);
  _string(map['source']);
}

FrameCoverage _coverage(Object? data) {
  final map = _object(
    data,
    required: const {
      'frames_decoded',
      'frames_analyzed',
      'frames_with_one_pose',
      'frames_no_pose',
      'frames_multiple_people',
      'frames_without_usable_timestamp',
      'sampling',
      'pose_ratio',
    },
  );
  _string(map['sampling']);
  return FrameCoverage(
    framesDecoded: _int(map['frames_decoded']),
    framesAnalyzed: _int(map['frames_analyzed']),
    framesWithOnePose: _int(map['frames_with_one_pose']),
    framesNoPose: _int(map['frames_no_pose']),
    framesMultiplePeople: _int(map['frames_multiple_people']),
    framesWithoutUsableTimestamp: _int(map['frames_without_usable_timestamp']),
    poseRatio: _optionalDouble(map['pose_ratio']),
  );
}

Map<String, Object?> _object(
  Object? data, {
  required Set<String> required,
  Set<String> optional = const {},
}) {
  if (data is! Map<String, Object?>) {
    throw PoseFormatException('expected an object');
  }
  for (final key in required) {
    if (!data.containsKey(key)) throw PoseFormatException('missing $key');
  }
  for (final key in data.keys) {
    if (!required.contains(key) && !optional.contains(key)) {
      throw PoseFormatException('unknown field $key');
    }
  }
  return data;
}

void _constant(Map<String, Object?> map, String key, Object expected) {
  if (map.containsKey(key) && map[key] != expected) {
    throw PoseFormatException('$key must be $expected');
  }
}

List<Object?> _list(Object? value) => value is List<Object?>
    ? value
    : throw PoseFormatException('expected a list');

String _string(Object? value) =>
    value is String ? value : throw PoseFormatException('expected a string');

int _int(Object? value) =>
    value is int ? value : throw PoseFormatException('expected an integer');

int? _optionalInt(Object? value) => value == null ? null : _int(value);

double _double(Object? value) => value is num && value.isFinite
    ? value.toDouble()
    : throw PoseFormatException('expected a finite number');

double? _optionalDouble(Object? value) => value == null ? null : _double(value);
