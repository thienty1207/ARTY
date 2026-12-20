import 'package:arty/features/video_input/domain/video_validation.dart';

/// Who a quality statement is about, once the two clips are looked at together.
enum QualityScope {
  /// Only the user's own clip has it.
  personal,

  /// Only the reference clip has it.
  reference,

  /// Both clips have exactly the same statement (same code, severity and source).
  both,

  /// It concerns the pair, not either clip (for example the camera angles).
  session,
}

/// One statement to show, with the scope it applies to.
class QualityNotice {
  const QualityNotice(this.flag, this.scope);

  final QualityFlag flag;
  final QualityScope scope;
}

/// Groups the quality statements of the two clips and of the session for the Confirm step.
///
/// A statement is merged only when both clips carry an equal [QualityFlag]: same code, same
/// severity and same source. Text is never compared, so two statements that read alike but mean
/// different things (a measured low light and a reported one) stay apart, and a statement that
/// comes from a measurement is never merged with one the user reported. The inputs are not
/// changed and nothing is dropped: every input flag appears in exactly one notice, in the order it
/// was first seen (the user's clip, then the reference, then the session).
List<QualityNotice> groupQualityFlags({
  required Iterable<QualityFlag> personal,
  required Iterable<QualityFlag> reference,
  Iterable<QualityFlag> session = const [],
}) {
  final mine = personal.toSet();
  final theirs = reference.toSet();
  final notices = <QualityNotice>[];
  final seen = <QualityFlag>{};
  for (final flag in [...personal, ...reference]) {
    if (!seen.add(flag)) continue;
    notices.add(
      QualityNotice(flag, switch ((
        mine.contains(flag),
        theirs.contains(flag),
      )) {
        (true, true) => QualityScope.both,
        (true, false) => QualityScope.personal,
        _ => QualityScope.reference,
      }),
    );
  }
  for (final flag in session) {
    notices.add(QualityNotice(flag, QualityScope.session));
  }
  return notices;
}
