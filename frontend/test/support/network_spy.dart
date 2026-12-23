import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// Records and refuses every connection Dart code in this isolate tries to open through `dart:io`:
/// creating an [HttpClient] (HTTP, HTTPS, WebSocket) and `Socket.connect` / `startConnect`.
///
/// Installed as the process-wide override, not only in the test's zone, so callbacks that run
/// elsewhere (platform messages, timers) are seen too. Nothing is ever sent.
///
/// It does not see native traffic (Kotlin, ExoPlayer, other platform code) or code that uses
/// `RawSocket` / `SecureSocket` directly.
class NetworkSpy extends HttpOverrides {
  final List<String> attempts = [];
  HttpOverrides? _previousHttp;
  IOOverrides? _previousIo;

  void install() {
    _previousHttp = HttpOverrides.current;
    _previousIo = IOOverrides.current;
    HttpOverrides.global = this;
    IOOverrides.global = _SocketSpy(attempts);
  }

  void uninstall() {
    HttpOverrides.global = _previousHttp;
    IOOverrides.global = _previousIo;
  }

  @override
  HttpClient createHttpClient(SecurityContext? context) {
    attempts.add('HttpClient');
    throw StateError('network refused by the test spy');
  }
}

final class _SocketSpy extends IOOverrides {
  _SocketSpy(this.attempts);

  final List<String> attempts;

  Future<T> _refuse<T>(String what) {
    attempts.add(what);
    return Future<T>.error(
      const SocketException('network refused by the test spy'),
    );
  }

  @override
  Future<Socket> socketConnect(
    dynamic host,
    int port, {
    dynamic sourceAddress,
    int sourcePort = 0,
    Duration? timeout,
  }) => _refuse('Socket.connect $host:$port');

  @override
  Future<ConnectionTask<Socket>> socketStartConnect(
    dynamic host,
    int port, {
    dynamic sourceAddress,
    int sourcePort = 0,
  }) => _refuse('Socket.startConnect $host:$port');
}

/// The control experiment of an installed [spy]: deliberate attempts from the test's zone and from
/// the root zone must all be recorded and refused. 192.0.2.1 is a documentation address that is
/// never routed. Leaves the record empty.
Future<void> proveNetworkSpy(NetworkSpy spy) async {
  expect(spy.attempts, isEmpty, reason: 'used before the control ran');
  expect(HttpClient.new, throwsStateError);
  expect(() => Zone.root.run(HttpClient.new), throwsStateError);

  // The refusal is caught inside the zone that made the attempt: an error cannot cross zones.
  Future<bool> refused() async {
    try {
      await Socket.connect('192.0.2.1', 9);
      return false;
    } on SocketException catch (error) {
      return error.message == 'network refused by the test spy';
    }
  }

  expect(await refused(), isTrue);
  expect(await Zone.root.run(refused), isTrue);
  expect(spy.attempts, [
    'HttpClient',
    'HttpClient',
    'Socket.connect 192.0.2.1:9',
    'Socket.connect 192.0.2.1:9',
  ]);
  spy.attempts.clear();
}
