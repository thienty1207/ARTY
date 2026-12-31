import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/video_input/domain/video_role.dart';

/// Every word the person selection screens show. The screens take it as a value, so that proposed
/// copy stays out of the ARB files (and so out of release builds) until the owner approves the
/// screens. The proposal is tests/evidence/SPEC-003/ui/prompt17-person-screens.md.
class PersonSelectionTexts {
  const PersonSelectionTexts({
    required this.localeName,
    required this.videoName,
    required this.chooseTitle,
    required this.chosenHint,
    required this.nobodyHint,
    required this.follow,
    required this.chosenLabel,
    required this.personName,
    required this.moment,
    required this.seconds,
    required this.previousFrame,
    required this.nextFrame,
    required this.contactTitle,
    required this.thisMoment,
    required this.cantTell,
    required this.cantTellNote,
    required this.carryOn,
    required this.pickAgain,
    required this.measuringTitle,
    required this.staysOnPhone,
    required this.cancel,
    required this.lostTitle,
    required this.lostAlike,
    required this.lostHidden,
    required this.chooseAgain,
    required this.useMeasured,
    required this.unreadableText,
    required this.replaceVideo,
    required this.retry,
    required this.opening,
    required this.frameFailed,
  });

  /// For numbers: decimal comma in Vietnamese, point in English.
  final String localeName;
  final String Function(VideoRole role) videoName;
  final String Function(VideoRole role) chooseTitle;
  final String chosenHint;
  final String nobodyHint;
  final String follow;
  final String Function(VideoRole role) chosenLabel;
  final String Function(int number) personName;

  /// Name of the slider that moves through the video.
  final String moment;

  /// A time already written as a number, with its unit.
  final String Function(String number) seconds;
  final String previousFrame;
  final String nextFrame;
  final String contactTitle;
  final String thisMoment;
  final String cantTell;
  final String cantTellNote;

  /// The two buttons after "I can't tell": carry on, or mark a moment after all.
  final String carryOn;
  final String pickAgain;
  final String measuringTitle;
  final String staysOnPhone;
  final String cancel;
  final String Function(VideoRole role, String number) lostTitle;
  final String Function(VideoRole role) lostAlike;
  final String Function(VideoRole role) lostHidden;
  final String chooseAgain;
  final String useMeasured;

  /// What happened and what to do about it.
  final String Function(UnreadableReason reason) unreadableText;
  final String replaceVideo;
  final String retry;
  final String opening;

  /// One frame could not be shown; the others still can.
  final String frameFailed;
}
