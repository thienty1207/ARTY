/// Plain values behind the proposed screens of ADR-031 part (c), which is not approved: no
/// engine, model, camera or file stands behind them, and no route of the app leads to them.
library;

import 'dart:math' as math;

import 'package:arty/features/person_selection/domain/clip_timeline.dart';

/// One person found in a frame: the box around the body, in fractions (0 to 1) of the picture.
class FoundPerson {
  const FoundPerson({
    required this.left,
    required this.top,
    required this.right,
    required this.bottom,
  });

  final double left;
  final double top;
  final double right;
  final double bottom;

  @override
  bool operator ==(Object other) =>
      other is FoundPerson &&
      other.left == left &&
      other.top == top &&
      other.right == right &&
      other.bottom == bottom;

  @override
  int get hashCode => Object.hash(left, top, right, bottom);
}

/// The people found in one real frame. Their order says nothing: a detector orders them anew.
class FramePeople {
  FramePeople({required this.moment, required List<FoundPerson> people})
    : people = List.unmodifiable(people);

  final FrameMoment moment;
  final List<FoundPerson> people;
}

/// One person in one real frame: what the user's choice means, and what a tracker starts from.
class PersonAnchor {
  const PersonAnchor({required this.moment, required this.box});

  final FrameMoment moment;
  final FoundPerson box;
}

/// Whom the user chose, on which frame, and whether the last tap met nobody.
///
/// Nobody is carried from one frame to another: no continuity is guessed.
class PersonChoice {
  const PersonChoice({this.anchor, this.missed = false});

  /// The person the user tapped, or null.
  final PersonAnchor? anchor;
  final bool missed;

  /// [index] is in the people of [frame].
  PersonChoice chose(FramePeople frame, int index) => PersonChoice(
    anchor: PersonAnchor(moment: frame.moment, box: frame.people[index]),
  );

  /// A tap on nobody keeps the choice.
  PersonChoice tappedNobody() => PersonChoice(anchor: anchor, missed: true);

  /// The user moved to another moment: the "nobody here" answer no longer applies.
  PersonChoice moved() => PersonChoice(anchor: anchor);

  /// Who is chosen in [frame], as an index in its people, or null.
  ///
  /// On the frame the user tapped, the body with that very box. Elsewhere one person alone is
  /// chosen beforehand; the user still has to confirm.
  int? chosenIn(FramePeople frame) {
    final anchor = this.anchor;
    if (anchor != null && anchor.moment == frame.moment) {
      final index = frame.people.indexOf(anchor.box);
      if (index >= 0) return index;
    }
    return frame.people.length == 1 ? 0 : null;
  }

  /// What confirming [frame] would mean, or null when nobody is chosen in it.
  PersonAnchor? personIn(FramePeople frame) {
    final index = chosenIn(frame);
    return index == null
        ? null
        : PersonAnchor(moment: frame.moment, box: frame.people[index]);
  }
}

/// The person a tap at ([x], [y]) means in a picture [width] by [height] dp, or null.
///
/// A person can be hit on the body or within [slack] of it, on an area never smaller than
/// [minTarget] on each side, so that a small figure far away can still be chosen. Where the areas
/// of several people overlap, the nearest body wins, then the nearest middle.
int? personAt(
  List<FoundPerson> people, {
  required double x,
  required double y,
  required double width,
  required double height,
  double minTarget = 48,
  double slack = 16,
}) {
  int? best;
  var bestBody = double.infinity;
  var bestMiddle = double.infinity;
  for (var i = 0; i < people.length; i++) {
    final person = people[i];
    final left = person.left * width;
    final top = person.top * height;
    final right = person.right * width;
    final bottom = person.bottom * height;
    final middleX = (left + right) / 2;
    final middleY = (top + bottom) / 2;
    final reachX = math.max(right - left, minTarget) / 2 + slack;
    final reachY = math.max(bottom - top, minTarget) / 2 + slack;
    if ((x - middleX).abs() > reachX || (y - middleY).abs() > reachY) continue;
    final body = _length(
      math.max(0, math.max(left - x, x - right)),
      math.max(0, math.max(top - y, y - bottom)),
    );
    final middle = _length(x - middleX, y - middleY);
    if (body < bestBody || (body == bestBody && middle < bestMiddle)) {
      best = i;
      bestBody = body;
      bestMiddle = middle;
    }
  }
  return best;
}

double _length(double x, double y) => math.sqrt(x * x + y * y);

/// Why ARTY stopped being sure whom it follows.
enum LostReason { alike, hidden }

/// Why a video, or one step about it, cannot go on. Reasons that need the same words and the same
/// advice are one value. [nobodyFound] and [lowQuality] are not reading errors: the measuring step
/// ends with them, and no code of the reader gives them.
enum UnreadableReason {
  hdr,
  tenBit,
  colours,
  format,
  damaged,
  cutOff,
  decoderBusy,
  tooSlow,
  fileGone,
  noPermission,
  pictureShape,
  tooLarge,
  tooLong,
  badLength,
  notAVideo,
  noFrames,
  appFault,
  nobodyFound,
  lowQuality,
  other;

  /// The same video may work on another try.
  bool get canRetry => switch (this) {
    damaged || decoderBusy || tooSlow || appFault => true,
    _ => false,
  };

  /// Another video may work. Not for ARTY's own fault, which is not the video's.
  bool get canReplace => this != appFault;
}

/// What a reader could prove beyond the code. It travels beside the code under these names; it is
/// never read out of an error's free text.
enum ReadCause {
  tenBit,
  hdrTransfer,
  wideColour,
  cutOff,
  decoderUnavailable,
  permission,
}

/// A reader could not read a clip or a frame of it.
class ClipReadFailure implements Exception {
  const ClipReadFailure(this.code, {this.cause});

  /// The reader's stable error code, as sent.
  final String code;
  final ReadCause? cause;

  @override
  bool operator ==(Object other) =>
      other is ClipReadFailure && other.code == code && other.cause == cause;

  @override
  int get hashCode => Object.hash(code, cause);

  @override
  String toString() =>
      'ClipReadFailure($code${cause == null ? '' : ', ${cause!.name}'})';
}

/// What to tell the user about [failure], or null when it is no error: the reading was cancelled.
///
/// A cause counts only with the code that can prove it. An unknown code is the general reason.
UnreadableReason? unreadableReasonFor(ClipReadFailure failure) => switch ((
  failure.code,
  failure.cause,
)) {
  ('cancelled', _) => null,
  ('file_missing' || 'not_a_video', ReadCause.permission) =>
    UnreadableReason.noPermission,
  ('file_missing', _) => UnreadableReason.fileGone,
  (
    'file_empty' ||
        'not_a_video' ||
        'no_video_track' ||
        'unsupported_container',
    _,
  ) =>
    UnreadableReason.notAVideo,
  ('file_too_large', _) => UnreadableReason.tooLarge,
  ('clip_too_long', _) => UnreadableReason.tooLong,
  // More frames than the length limit holds at any normal rate: recording with the camera's
  // standard settings is what helps, and "too long" might not be true.
  ('too_many_frames', _) => UnreadableReason.format,
  ('duration_invalid', _) => UnreadableReason.badLength,
  ('decode_unsupported', ReadCause.tenBit) => UnreadableReason.tenBit,
  ('decode_unsupported', ReadCause.decoderUnavailable) =>
    UnreadableReason.decoderBusy,
  ('decode_unsupported', _) => UnreadableReason.format,
  ('unsupported_pixel_format', ReadCause.hdrTransfer) => UnreadableReason.hdr,
  ('unsupported_pixel_format', _) => UnreadableReason.colours,
  (
    'unsupported_pixel_aspect' ||
        'unsupported_rotation' ||
        'unsupported_size_change',
    _,
  ) =>
    UnreadableReason.pictureShape,
  ('decode_failed', ReadCause.cutOff) => UnreadableReason.cutOff,
  ('decode_failed', ReadCause.decoderUnavailable) =>
    UnreadableReason.decoderBusy,
  ('decode_failed', _) => UnreadableReason.damaged,
  ('decode_stalled' || 'timeout', _) => UnreadableReason.tooSlow,
  ('no_frames', _) => UnreadableReason.noFrames,
  (
    'engine_missing' ||
        'convert_failed' ||
        'converter_unknown' ||
        'model_unknown' ||
        'model_missing' ||
        'model_size_mismatch' ||
        'model_checksum_mismatch' ||
        'model_load_failed' ||
        'inference_failed',
    _,
  ) =>
    UnreadableReason.appFault,
  _ => UnreadableReason.other,
};
