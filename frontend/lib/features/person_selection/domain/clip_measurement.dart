/// Plain values of the measuring of one clip in the trial (ADR-033).
library;

import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/motion/domain/selection/selected_subject.dart';
import 'package:arty/features/person_selection/domain/clip_timeline.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_role.dart';

/// The model variant of the trial, `lite` or `full`, for the shown people and the following.
const kTrialPoseVariant = 'full';

/// One clip and whom to follow in it.
class MeasureRequest {
  MeasureRequest({
    required this.path,
    required this.clipId,
    required this.role,
    required List<SubjectChoice> choices,
    List<BoxChoice> shown = const [],
    this.variant = kTrialPoseVariant,
  }) : choices = List.unmodifiable(choices),
       shown = List.unmodifiable(shown);

  /// Never logged: it can name the user.
  final String path;
  final String clipId;
  final VideoRole role;

  /// In the order of time, each later than the one before.
  final List<SubjectChoice> choices;

  /// The person as the app showed him, for the times of [choices]. Asked only where a choice meets
  /// more than one: the model often reports one body too many around somebody who is alone.
  final List<BoxChoice> shown;
  final String variant;
}

/// How the measuring of a clip ended.
sealed class ClipOutcome {
  const ClipOutcome();
}

/// Followed to the last frame. Frames where he was not seen for a moment have no pose.
final class ClipComplete extends ClipOutcome {
  const ClipComplete(this.followed);

  final FollowedClip followed;
}

/// ARTY stopped being sure at [at] and did not find him again. The user may choose him again from
/// there, or keep [kept]: every frame of the clip, with no pose of him from [at] on.
final class ClipLost extends ClipOutcome {
  const ClipLost(this.at, this.reason, this.kept);

  final FrameMoment at;
  final LostReason reason;
  final FollowedClip kept;
}

/// The choice of the frame [at] met nobody, or more than one. [kept] is what was measured before
/// that with an earlier choice, or null.
final class ClipNobody extends ClipOutcome {
  const ClipNobody(this.at, this.reason, this.kept);

  final FrameMoment at;
  final SubjectReason reason;
  final FollowedClip? kept;
}

/// The clip could not be read or measured.
final class ClipFailed extends ClipOutcome {
  const ClipFailed(this.failure);

  final ClipReadFailure failure;
}

/// Stopped on request. Not an error.
final class ClipCancelled extends ClipOutcome {
  const ClipCancelled();
}
