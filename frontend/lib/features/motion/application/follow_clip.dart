/// From the frames of one clip, one after the other, to the PoseSequence of the chosen person that
/// the engine measures. The rules for the times, the landmarks and the coverage are those of
/// `extract_pose` in backend/app/modules/pose/extract.py.
///
/// The native side is behind [FrameEyes]; only the trial has one, over the bridge (ADR-033).
library;

import '../domain/numbers.dart';
import '../domain/pose_landmarks.dart';
import '../domain/pose_sequence.dart';
import '../domain/selection/regions.dart';
import '../domain/selection/selected_subject.dart';
import 'analyze_motion.dart';

/// `MAX_DURATION_MS` (ADR-023) and `MAX_FRAMES` of extract.py.
const _maxDurationMs = 60000;
const _maxFrames = 60 * 240;
const _decimals = 5;

/// What the file, the decoder and the model are, as the native side reports them.
class ClipFacts {
  const ClipFacts({
    required this.clipId,
    required this.role,
    required this.rotationDegrees,
    required this.codec,
    required this.decoderName,
    required this.decoderVersion,
    required this.modelId,
    required this.modelVariant,
    required this.modelVersion,
    required this.modelSha256,
    required this.runtime,
    required this.runtimeVersion,
    required this.maxPoses,
  });

  final String clipId;

  /// `personal`, `reference` or `single`.
  final String role;

  /// The clockwise turn that made the stored picture upright.
  final int rotationDegrees;
  final String? codec;
  final String decoderName;
  final String decoderVersion;
  final String modelId;
  final String modelVariant;
  final String modelVersion;
  final String modelSha256;
  final String runtime;
  final String runtimeVersion;

  /// The most poses the model was asked for in one region.
  final int maxPoses;
}

class FollowedClip {
  const FollowedClip(this.sequence, this.selection);

  /// The input of `analyzeClip`. A frame where he was not followed has no pose.
  final PoseSequence sequence;

  /// How the person was chosen and why a frame has no pose of him. It stays beside the sequence,
  /// because PoseSequence v1 has no field for it:
  ///
  ///     {method, method_version, choices: [arty.subject_selection v1],
  ///      frames: [{index, pts_ms, state, reason, region}]}
  ///
  /// `frames` holds the frames with a usable time; the sequence itself says what is wrong with the
  /// others.
  final Map<String, Object?> selection;
}

/// Asks the subject about every frame with a usable time and keeps what he answers.
class ClipFollower {
  ClipFollower(this.facts, this._subject);

  final ClipFacts facts;
  final SelectedSubject _subject;
  final List<_Frame> _frames = [];
  int? _originMs;
  int? _previousMs;

  /// The next frame of the clip, which the eyes of the subject see now. [sourceTimeUs] is the
  /// file's own time of it, null when it has none. No frame may be left out: the coverage counts
  /// them all.
  Future<void> add(int? sourceTimeUs) async {
    if (_frames.length >= _maxFrames) {
      throw MotionInputException('too_many_frames');
    }
    if (sourceTimeUs == null) {
      _frames.add(const _Frame(FrameStatus.noTimestamp));
      return;
    }
    // Half a millisecond upwards, as ClipTimeline: the choice was made on those times.
    final sourceMs = (sourceTimeUs / 1000 + 0.5).floor();
    final ptsMs = sourceMs - (_originMs ??= sourceMs);
    if (ptsMs >= _maxDurationMs) throw MotionInputException('clip_too_long');
    if (ptsMs < 0 || ptsMs <= (_previousMs ?? -1)) {
      _frames.add(_Frame(FrameStatus.badTimestamp, sourceMs: sourceMs));
      return;
    }
    _previousMs = ptsMs;
    final pose = await _subject.detect(ptsMs);
    _frames.add(
      _Frame(
        pose == null ? FrameStatus.noPose : FrameStatus.pose,
        sourceMs: sourceMs,
        ptsMs: ptsMs,
        pose: pose,
      ),
    );
  }

  /// After the last frame.
  FollowedClip finish() {
    if (_frames.isEmpty) throw MotionInputException('no_frames');
    return FollowedClip(PoseSequence.fromJson(_sequence()), _selection());
  }

  Map<String, Object?> _sequence() {
    int count(FrameStatus status) =>
        _frames.where((frame) => frame.status == status).length;
    final withPose = count(FrameStatus.pose);
    final analysed = withPose + count(FrameStatus.noPose);
    final (:width, :height) = _subject.size;
    final isTurned = facts.rotationDegrees % 180 != 0;
    return {
      'schema_version': 1,
      'clip_id': facts.clipId,
      'role': facts.role,
      'source': 'android_native',
      'coordinate_space': 'display_normalized',
      'landmark_set': 'mediapipe_pose_33',
      'model': {
        'model_id': facts.modelId,
        'variant': facts.modelVariant,
        'version': facts.modelVersion,
        'sha256': facts.modelSha256,
        'runtime': facts.runtime,
        'runtime_version': facts.runtimeVersion,
      },
      'decoder': {
        'name': facts.decoderName,
        'version': facts.decoderVersion,
        'codec': facts.codec,
        'rotation_degrees': facts.rotationDegrees,
        'coded_width': isTurned ? height : width,
        'coded_height': isTurned ? width : height,
      },
      'thresholds': {
        'version': 1,
        'min_visibility': Pose.minConfidence,
        'min_presence': Pose.minConfidence,
        'edge_margin': Pose.edgeMargin,
        'source':
            "MediaPipe's default confidence of 0.5; experimental, not validated "
            'on ARTY data',
      },
      'num_poses': facts.maxPoses,
      'display_width': width,
      'display_height': height,
      'start_source_pts_ms': _originMs,
      'duration_ms': _previousMs ?? 0,
      'frames': [
        for (final (index, frame) in _frames.indexed) frame.toJson(index),
      ],
      'coverage': {
        'frames_decoded': _frames.length,
        'frames_analyzed': analysed,
        'frames_with_one_pose': withPose,
        'frames_no_pose': analysed - withPose,
        'frames_multiple_people':
            0, // of several, the subject names one or none
        'frames_without_usable_timestamp': _frames.length - analysed,
        'sampling': 'all_frames',
        'pose_ratio': roundHalfEven(withPose / _frames.length, 4),
      },
    };
  }

  Map<String, Object?> _selection() {
    final steps = _subject.trace.iterator;
    return {
      'method': 'subject_select',
      'method_version': SelectedSubject.version,
      'choices': [for (final choice in _subject.choices) _choice(choice)],
      'frames': [
        for (final (index, frame) in _frames.indexed)
          if (frame.ptsMs != null && steps.moveNext())
            {
              'index': index,
              'pts_ms': steps.current.ptsMs,
              'state': steps.current.state.wireName,
              'reason': steps.current.reason?.wireName,
              'region': switch (steps.current.region) {
                final region? => [
                  region.left,
                  region.top,
                  region.width,
                  region.height,
                ],
                null => null,
              },
            },
      ],
    };
  }
}

Map<String, Object?> _choice(SubjectChoice choice) => {
  'schema': 'arty.subject_selection',
  'version': 1,
  'time_ms': choice.timeMs,
  'point': choice is PointChoice ? {'x': choice.x, 'y': choice.y} : null,
  'box': choice is BoxChoice
      ? {
          'left': choice.left,
          'top': choice.top,
          'right': choice.right,
          'bottom': choice.bottom,
        }
      : null,
};

class _Frame {
  const _Frame(this.status, {this.sourceMs, this.ptsMs, this.pose});

  final FrameStatus status;
  final int? sourceMs;
  final int? ptsMs;
  final Pose? pose;

  Map<String, Object?> toJson(int index) => {
    'index': index,
    'source_pts_ms': sourceMs,
    'pts_ms': ptsMs,
    'status': status.wireName,
    'poses_detected': switch (status) {
      FrameStatus.pose => 1,
      FrameStatus.noPose => 0,
      _ => null,
    },
    'landmarks': switch (pose) {
      final pose? => [
        for (var i = 0; i < Pose.landmarks; i++)
          [
            for (final value in pose.values.getRange(5 * i, 5 * i + 5))
              value.isFinite ? roundHalfEven(value, _decimals) : null,
          ],
      ],
      null => null,
    },
    'unusable': switch (pose) {
      final pose? => _unusable(pose),
      null => null,
    },
  };
}

Map<String, List<int>>? _unusable(Pose pose) {
  final unusable = <String, List<int>>{};
  final rest = <int>[];
  for (var i = 0; i < Pose.landmarks; i++) {
    final reason = pose.unusableReason(i);
    reason == null ? rest.add(i) : (unusable[reason] ??= []).add(i);
  }
  // A pose whose hips lie above its shoulders is the model's error far more often than a dive
  // (P17-19): nothing of it is measured. y grows downwards.
  double? height(String joint) {
    final ys = [
      for (final side in const ['left', 'right'])
        if (landmarkIndex['${side}_$joint'] case final i? when rest.contains(i))
          pose.y(i),
    ];
    return ys.isEmpty ? null : ys.reduce((a, b) => a + b) / ys.length;
  }

  if ((height('shoulder'), height('hip')) case (final shoulders?, final hips?)
      when shoulders > hips) {
    unusable['upside_down'] = rest;
  }
  return unusable.isEmpty ? null : unusable;
}
