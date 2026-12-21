/// Makes the steps of the flow part of the browser's history, so that the browser's Back and
/// Forward move between steps and never drop the session. Outside the browser there is no
/// history: the system Back button goes through the navigator instead.
abstract interface class FlowHistory {
  /// The step recorded in the current history entry; 0 for an entry the flow did not add.
  int get depth;

  /// Adds an entry for [step], with the same address and router state as the current one.
  void push(int step);

  /// Moves [delta] entries; the listener of [listen] reports where it landed.
  void go(int delta);

  /// Calls [onStep] with [depth] whenever the browser moves in its history. Returns the
  /// function that stops listening.
  void Function() listen(void Function(int step) onStep);
}
