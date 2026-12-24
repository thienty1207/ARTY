// Times the standalone Dart motion engine on the device it runs on (SPEC-003 I7). Run in profile
// mode (AOT, as a release would compile it):
//
//   flutter drive --profile --driver=test_driver/integration_test.dart \
//     --target=integration_test/motion_engine_benchmark_test.dart -d emulator-5554
//
// It prints one "MOTION_TIMING {json}" line. An emulator is not a phone.
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import '../tool/motion_timing.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('motion engine timings on this device', (tester) async {
    await tester.runAsync(() async {
      final report = await timeMotionEngine();
      expect(report['clips'], isNotEmpty);
      // ignore: avoid_print
      print('MOTION_TIMING ${jsonEncode(report)}');
    });
  }, timeout: const Timeout(Duration(minutes: 20)));
}
