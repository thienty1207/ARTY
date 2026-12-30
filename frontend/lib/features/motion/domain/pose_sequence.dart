/// PoseSequence v1, the input of the motion engine: the same document and the same rules as
/// the Python reference (`backend/app/modules/pose/domain.py`). Unknown fields, wrong types and
/// a sequence that contradicts its own frames are refused, contradictions with the codes of the
/// contracts README of SPEC-003. A document that lacks evidence is read, and
/// [PoseFrame.usableLandmarks] keeps what lacks it away from every measurement.
library;

import 'dart:math' as math;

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
  _upsideDown,
};
const _upsideDown = 'upside_down';

/// Rows are written with 5 decimals, but producers compare the thresholds before rounding.
const _rounding = 5e-6 + 1e-9;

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

  /// The landmarks that may be measured: not marked unusable, and no value is missing.
  /// The only place that decides this; every measurement takes its landmarks from here.
  List<int> get usableLandmarks {
    final flagged = {
      for (final indexes in (unusable ?? const {}).values) ...indexes,
    };
    final rows = landmarks ?? const [];
    return [
      for (var i = 0; i < rows.length; i++)
        if (!flagged.contains(i) && !rows[i].contains(null)) i,
    ];
  }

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
    required this.sampling,
    required this.poseRatio,
  });

  final int framesDecoded;
  final int framesAnalyzed;
  final int framesWithOnePose;
  final int framesNoPose;
  final int framesMultiplePeople;
  final int framesWithoutUsableTimestamp;
  final String sampling;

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
    final codedSize = _decoder(map['decoder']);
    final thresholds = _thresholds(map['thresholds']);
    final numPoses = _int(map['num_poses']);
    final start = _optionalInt(map['start_source_pts_ms']);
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
    sequence._doesNotContradictItself(codedSize, thresholds, numPoses, start);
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

  void _doesNotContradictItself(
    (int, int) codedSize,
    _Thresholds thresholds,
    int numPoses,
    int? declaredStart,
  ) {
    final (codedWidth, codedHeight) = codedSize;
    if ([
      displayWidth,
      displayHeight,
      codedWidth,
      codedHeight,
    ].any((size) => size <= 0)) {
      throw PoseFormatException(
        'invalid_dimensions: widths and heights must be positive',
      );
    }
    if (thresholds.edgeMargin < 0 ||
        !_isConfidence(thresholds.minVisibility) ||
        !_isConfidence(thresholds.minPresence)) {
      throw PoseFormatException('invalid_thresholds: outside their range');
    }
    if (numPoses < 1) {
      throw PoseFormatException(
        'invalid_num_poses: at least one pose must be asked for',
      );
    }
    if (clipId.isEmpty) throw PoseFormatException('invalid_clip_id: empty');
    if (coverage.sampling != 'all_frames') {
      throw PoseFormatException('invalid_sampling: v1 analyses all frames');
    }
    int? start;
    for (final frame in frames) {
      start ??= frame.sourcePtsMs;
    }
    if (declaredStart != start) {
      throw PoseFormatException(
        'source_time_mismatch: start_source_pts_ms is not the first time',
      );
    }
    int? previous;
    for (final frame in frames) {
      final where = 'frame ${frame.index}';
      if (!_timeFits(frame, start, previous)) {
        throw PoseFormatException('source_time_mismatch: $where');
      }
      previous = frame.ptsMs ?? previous;
      if (!_countFits(frame, numPoses)) {
        throw PoseFormatException('pose_count_mismatch: $where');
      }
      _checkLandmarks(where, frame, thresholds);
    }
  }
}

/// [previous] is the last analysed time before this frame.
bool _timeFits(PoseFrame frame, int? start, int? previous) {
  final source = frame.sourcePtsMs;
  if (source == null || start == null) {
    return source == null && frame.status == FrameStatus.noTimestamp;
  }
  final elapsed = source - start;
  // The times are 64-bit, their difference may not be: then it wraps and changes sign.
  final wrapped = (source < start) != (elapsed < 0);
  return switch (frame.status) {
    FrameStatus.noTimestamp => false,
    FrameStatus.badTimestamp =>
      source < start || (!wrapped && previous != null && elapsed <= previous),
    _ => !wrapped && frame.ptsMs == elapsed,
  };
}

bool _countFits(PoseFrame frame, int numPoses) {
  final count = frame.posesDetected;
  return switch (frame.status) {
    FrameStatus.pose => count == 1,
    FrameStatus.noPose => count == 0,
    FrameStatus.multiplePeople =>
      count != null && count >= 2 && count <= numPoses,
    FrameStatus.noTimestamp || FrameStatus.badTimestamp => count == null,
  };
}

bool _isConfidence(double value) => value >= 0 && value <= 1;

/// The confidences are possible, and each reason is the one the values give.
void _checkLandmarks(String where, PoseFrame frame, _Thresholds thresholds) {
  final rows = frame.landmarks ?? const [];
  for (var i = 0; i < rows.length; i++) {
    final visibility = rows[i][3];
    final presence = rows[i][4];
    if ((visibility != null && !_isConfidence(visibility)) ||
        (presence != null && !_isConfidence(presence))) {
      throw PoseFormatException('invalid_confidence: $where, landmark $i');
    }
  }
  final flags = <int, String>{};
  for (final MapEntry(key: reason, value: indexes)
      in (frame.unusable ?? const <String, List<int>>{}).entries) {
    for (final i in indexes) {
      if (i < 0 || i >= landmarkCount || flags.containsKey(i)) {
        throw PoseFormatException('invalid_unusable: $where, landmark $i');
      }
      flags[i] = reason;
    }
  }
  for (var i = 0; i < rows.length; i++) {
    if (!_reasonFits(flags[i], rows[i], thresholds)) {
      throw PoseFormatException('unusable_mismatch: $where, landmark $i');
    }
  }
  _checkUpsideDown(where, rows, flags);
}

/// The flag is on every landmark without another reason, and their hips are above their shoulders.
/// A frame without the flag is read: it may be older than the rule (P17-19).
void _checkUpsideDown(
  String where,
  List<List<double?>> rows,
  Map<int, String> flags,
) {
  final turned = [
    for (var i = 0; i < rows.length; i++)
      if (flags[i] == _upsideDown) i,
  ];
  if (turned.isEmpty) return;
  for (var i = 0; i < rows.length; i++) {
    if (!flags.containsKey(i) && !rows[i].contains(null)) {
      throw PoseFormatException('unusable_mismatch: $where, landmark $i');
    }
  }
  // y grows downwards; a side is the mean of the one or two points it has.
  double? height(String joint) {
    final ys = [
      for (final side in const ['left', 'right'])
        if (flags[landmarkIndex['${side}_$joint']!] == _upsideDown)
          rows[landmarkIndex['${side}_$joint']!][1]!,
    ];
    return ys.isEmpty ? null : ys.reduce((a, b) => a + b) / ys.length;
  }

  final shoulders = height('shoulder');
  final hips = height('hip');
  // Both heights were rounded. Asked this way round, so that NaN is refused too.
  if (shoulders == null ||
      hips == null ||
      !(shoulders - hips >= -2 * _rounding)) {
    throw PoseFormatException(
      'unusable_mismatch: $where, landmark ${turned.first}',
    );
  }
}

/// Whether a producer following `extract.unusable_reason` could have written [flag].
/// `upside_down` is about the whole pose: here it only means that no other reason is certain.
bool _reasonFits(String? flag, List<double?> row, _Thresholds thresholds) {
  final [x, y, z, visibility, presence] = row;
  if (x == null ||
      y == null ||
      z == null ||
      visibility == null ||
      presence == null) {
    return flag == null || flag == 'non_finite';
  }
  final outside = math.max(math.max(-x, x - 1), math.max(-y, y - 1));
  for (final (reason, beyond) in [
    ('low_presence', thresholds.minPresence - presence),
    ('low_visibility', thresholds.minVisibility - visibility),
    ('out_of_frame', outside - thresholds.edgeMargin),
  ]) {
    if (flag == reason) return beyond >= -_rounding;
    if (beyond > _rounding) return false; // comes first and is certain
  }
  return flag == null || flag == _upsideDown;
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

/// The coded width and height.
(int, int) _decoder(Object? data) {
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
  return (_int(map['coded_width']), _int(map['coded_height']));
}

typedef _Thresholds = ({
  double minVisibility,
  double minPresence,
  double edgeMargin,
});

_Thresholds _thresholds(Object? data) {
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
  _string(map['source']);
  return (
    minVisibility: _double(map['min_visibility']),
    minPresence: _double(map['min_presence']),
    edgeMargin: _double(map['edge_margin']),
  );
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
  return FrameCoverage(
    framesDecoded: _int(map['frames_decoded']),
    framesAnalyzed: _int(map['frames_analyzed']),
    framesWithOnePose: _int(map['frames_with_one_pose']),
    framesNoPose: _int(map['frames_no_pose']),
    framesMultiplePeople: _int(map['frames_multiple_people']),
    framesWithoutUsableTimestamp: _int(map['frames_without_usable_timestamp']),
    sampling: _string(map['sampling']),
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
  if (!map.containsKey(key)) return;
  final value = map[key];
  // 1.0 == 1 in Dart, but a contract integer is never read from a double.
  if (value != expected || (expected is int && value is! int)) {
    throw PoseFormatException('$key must be $expected');
  }
}

List<Object?> _list(Object? value) => value is List<Object?>
    ? value
    : throw PoseFormatException('expected a list');

/// Half a surrogate pair is no character: such a text cannot be written as UTF-8. `runes` joins the
/// pairs, so what is left in the surrogate range stands alone.
String _string(Object? value) {
  if (value is! String) throw PoseFormatException('expected a string');
  if (value.runes.any((rune) => rune >= 0xD800 && rune <= 0xDFFF)) {
    throw PoseFormatException('invalid_text: expected whole characters');
  }
  return value;
}

/// `jsonDecode` reads an integer beyond 64 bits as a double, so it is refused here too.
int _int(Object? value) => value is int
    ? value
    : throw PoseFormatException('invalid_integer: expected a 64-bit integer');

int? _optionalInt(Object? value) => value == null ? null : _int(value);

double _double(Object? value) => value is num && value.isFinite
    ? value.toDouble()
    : throw PoseFormatException('expected a finite number');

double? _optionalDouble(Object? value) => value == null ? null : _double(value);
