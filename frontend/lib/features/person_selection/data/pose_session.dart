/// The lifetime of a native pose session (pigeons/pose_session.dart): one at a time, closed once,
/// and nothing that answers after that counts.
library;

import 'dart:async';

import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/services.dart';

const _cancelled = ClipReadFailure('cancelled');

/// The native error as the app keeps it: its code and proven cause, never its text, which may
/// carry a path.
ClipReadFailure readFailureOf(Object error) => switch (error) {
  ClipReadFailure() => error,
  // Pigeon's own code for "nobody answers": this build or this platform has no native engine.
  PlatformException(code: 'channel-error') => const ClipReadFailure(
    'engine_missing',
  ),
  PlatformException(:final code, :final details) => ClipReadFailure(
    code,
    cause: ReadCause.values.asNameMap()[details],
  ),
  _ => const ClipReadFailure('unknown'),
};

/// Hands out the sessions. Whoever starts one ends the one before.
class PoseSessions {
  PoseSessions(this._api);

  final PoseSessionHostApi _api;
  PoseSession? _current;
  int _count = 0;

  PoseSession start() {
    unawaited(_current?.close());
    // The native side may outlive a hot restart, so a count alone could name an old session.
    final id = 'clip-${DateTime.now().microsecondsSinceEpoch}-${_count++}';
    return _current = PoseSession._(_api, id);
  }
}

class PoseSession {
  PoseSession._(this._api, this.id);

  final PoseSessionHostApi _api;
  final String id;
  Future<void>? _closing;

  bool get isClosed => _closing != null;

  /// Sends one call. Throws [ClipReadFailure], with the code `cancelled` when the session is or
  /// gets closed, whatever the native side answered.
  Future<T> call<T>(Future<T> Function(PoseSessionHostApi api) send) async {
    if (isClosed) throw _cancelled;
    final T answer;
    try {
      answer = await send(_api);
    } on Object catch (error) {
      throw isClosed ? _cancelled : readFailureOf(error);
    }
    if (isClosed) throw _cancelled;
    return answer;
  }

  /// Cancels what is open and releases the decoder and the model. Safe to call again.
  Future<void> close() => _closing ??= _close();

  Future<void> _close() async {
    try {
      // Measured: 50 to 130 ms. Whoever waits for it has an answer to give (W48).
      await _api.close(id).timeout(const Duration(seconds: 5));
    } on Object {
      // Nothing can be done for a session that fails to close.
    }
  }
}
