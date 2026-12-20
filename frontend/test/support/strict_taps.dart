import 'package:flutter_test/flutter_test.dart';

/// Makes a tap that misses its target a test failure instead of a log line.
///
/// `WidgetTester.tap` normally only prints "would not hit test on the specified widget" and goes
/// on, so a test can pass without the user action it claims to check ever happening
/// (PROMPT 07 / A1). Call this once at the top of a test file's `main()`: it turns the warning
/// fatal for every test in the file and puts the previous setting back afterwards.
void failOnMissedTaps() {
  late bool previous;
  setUp(() {
    previous = WidgetController.hitTestWarningShouldBeFatal;
    WidgetController.hitTestWarningShouldBeFatal = true;
  });
  tearDown(() {
    WidgetController.hitTestWarningShouldBeFatal = previous;
  });
}
