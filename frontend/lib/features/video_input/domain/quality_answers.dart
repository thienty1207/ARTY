/// A user's answer to a guided question. `unsure` is a real answer, never treated as yes.
enum Answer { yes, no, unsure }

/// What the user reports about one clip. `null` = not answered yet.
///
/// S002 does not detect a body (no pose inference; that is S003). These are statements by the
/// user and are kept and shown as `user_reported`, never as something ARTY measured.
class QualityAnswers {
  const QualityAnswers({this.singlePerson, this.fullBody, this.lighting});

  /// Exactly one person performs the movement.
  final Answer? singlePerson;

  /// The whole body, head to feet, stays visible and nothing blocks it during the movement.
  final Answer? fullBody;

  /// There is enough light to see the body clearly.
  final Answer? lighting;

  bool get complete =>
      singlePerson != null && fullBody != null && lighting != null;

  QualityAnswers copyWith({
    Answer? singlePerson,
    Answer? fullBody,
    Answer? lighting,
  }) => QualityAnswers(
    singlePerson: singlePerson ?? this.singlePerson,
    fullBody: fullBody ?? this.fullBody,
    lighting: lighting ?? this.lighting,
  );
}
