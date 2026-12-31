/// Synthetic states of the proposed person selection screens, for the debug gallery and for
/// widget tests: drawn figures with made-up positions and times. No video, file or engine.
library;

import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/preview/person_selection_figures.dart';

enum PersonScenario {
  chooseNone,
  chooseOne,
  chooseMissed,
  chooseSingle,
  chooseReference,
  contact,
  contactCantTell,
  measuring,
  lostAlike,
  lostHidden,
  lostReference,
  unreadableHdr(UnreadableReason.hdr),
  unreadable(UnreadableReason.other),
  opening,
  chooseFrameFailed,
  contactFrameFailed,
  measuringAngles,
  nobodyAtMoment,
  stoppedInBackground,
  resultBoth,
  resultPartial,
  resultOneMissing,
  resultManyMissing,
  unreadableTenBit(UnreadableReason.tenBit),
  unreadableColours(UnreadableReason.colours),
  unreadableFormat(UnreadableReason.format),
  unreadableDamaged(UnreadableReason.damaged),
  unreadableCutOff(UnreadableReason.cutOff),
  unreadableDecoderBusy(UnreadableReason.decoderBusy),
  unreadableTooSlow(UnreadableReason.tooSlow),
  unreadableFileGone(UnreadableReason.fileGone),
  unreadableNoPermission(UnreadableReason.noPermission),
  unreadablePictureShape(UnreadableReason.pictureShape),
  unreadableTooLarge(UnreadableReason.tooLarge),
  unreadableTooLong(UnreadableReason.tooLong),
  unreadableBadLength(UnreadableReason.badLength),
  unreadableNotAVideo(UnreadableReason.notAVideo),
  unreadableNoFrames(UnreadableReason.noFrames),
  unreadableAppFault(UnreadableReason.appFault),
  nobodyFound(UnreadableReason.nobodyFound),
  lowQuality(UnreadableReason.lowQuality);

  const PersonScenario([this.reason]);

  /// Why the video cannot go on, for the states that say so.
  final UnreadableReason? reason;

  /// A bar runs until the work is done: the screen never comes to rest.
  bool get moves => this == opening || this == measuringAngles;
}

/// Three people of different size; the third is small and far away.
const List<DrawnFigure> previewThreePeople = [
  DrawnFigure(
    FoundPerson(left: 0.12, top: 0.36, right: 0.38, bottom: 0.90),
    Kit.yellow,
  ),
  DrawnFigure(
    FoundPerson(left: 0.55, top: 0.40, right: 0.73, bottom: 0.78),
    Kit.white,
  ),
  DrawnFigure(
    FoundPerson(left: 0.80, top: 0.22, right: 0.85, bottom: 0.33),
    Kit.red,
  ),
];

const List<DrawnFigure> previewOnePerson = [
  DrawnFigure(
    FoundPerson(left: 0.32, top: 0.26, right: 0.64, bottom: 0.88),
    Kit.yellow,
  ),
];

/// The chosen person alone, as the measuring screen shows him.
const List<DrawnFigure> previewStill = [
  DrawnFigure(
    FoundPerson(left: 0.20, top: 0.22, right: 0.80, bottom: 0.96),
    Kit.yellow,
  ),
];

const List<DrawnFigure> previewReferenceStill = [
  DrawnFigure(
    FoundPerson(left: 0.20, top: 0.22, right: 0.80, bottom: 0.96),
    Kit.red,
  ),
];

/// The reference video, wider than it is tall.
const List<DrawnFigure> previewReferencePeople = [
  DrawnFigure(
    FoundPerson(left: 0.34, top: 0.24, right: 0.48, bottom: 0.88),
    Kit.red,
  ),
  DrawnFigure(
    FoundPerson(left: 0.68, top: 0.34, right: 0.76, bottom: 0.66),
    Kit.white,
  ),
];

/// Two people in the same kit, one passing the other.
const List<DrawnFigure> previewAlikePeople = [
  DrawnFigure(
    FoundPerson(left: 0.28, top: 0.34, right: 0.52, bottom: 0.86),
    Kit.yellow,
  ),
  DrawnFigure(
    FoundPerson(left: 0.45, top: 0.30, right: 0.67, bottom: 0.80),
    Kit.yellow,
  ),
];

/// The same in the reference video, which is wider.
const List<DrawnFigure> previewReferenceAlikePeople = [
  DrawnFigure(
    FoundPerson(left: 0.34, top: 0.24, right: 0.50, bottom: 0.92),
    Kit.red,
  ),
  DrawnFigure(
    FoundPerson(left: 0.46, top: 0.20, right: 0.60, bottom: 0.84),
    Kit.red,
  ),
];

/// Somebody stands between the camera and the player.
const List<DrawnFigure> previewHiddenPeople = [
  DrawnFigure(
    FoundPerson(left: 0.47, top: 0.38, right: 0.71, bottom: 0.80),
    Kit.yellow,
  ),
  DrawnFigure(
    FoundPerson(left: 0.26, top: 0.20, right: 0.62, bottom: 1.00),
    Kit.white,
  ),
];
