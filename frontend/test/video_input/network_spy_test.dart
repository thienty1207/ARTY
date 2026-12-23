import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

import '../support/network_spy.dart';

/// The spy the on-device network tests rely on is checked here too, where CI runs it.
void main() {
  test(
    'records and refuses every way in, also from outside the zone',
    () async {
      final spy = NetworkSpy()..install();
      addTearDown(spy.uninstall);
      await proveNetworkSpy(spy);
    },
  );

  test('uninstall gives the process back', () {
    final before = HttpOverrides.current;
    NetworkSpy()
      ..install()
      ..uninstall();
    expect(HttpOverrides.current, same(before));
    expect(IOOverrides.current, isNull);
  });
}
