import 'dart:io';

import 'package:integration_test/integration_test_driver_extended.dart';

/// Host side of `flutter drive`: writes each screenshot the test takes into the folder named by
/// `ARTY_SCREENSHOT_DIR`. Without it they go to the ignored `build/` folder, so a run can never
/// overwrite the screenshots kept as evidence of an earlier one. The files are real captures from
/// the device the test ran on.
Future<void> main() => integrationDriver(
  onScreenshot: (name, bytes, [args]) async {
    final dir = Directory(
      Platform.environment['ARTY_SCREENSHOT_DIR'] ??
          'build/integration_screenshots',
    );
    await dir.create(recursive: true);
    await File('${dir.path}/$name.png').writeAsBytes(bytes);
    return true;
  },
);
