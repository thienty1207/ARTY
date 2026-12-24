// Times the Dart motion engine on long synthetic clips (SPEC-003 I7). Pure Dart:
//
//   dart run tool/motion_benchmark.dart --out report.json            (JIT)
//   dart compile exe tool/motion_benchmark.dart -o bench.exe && ./bench.exe --out r.json (AOT)
//
// Run from frontend/. Numbers are this machine's; they say nothing about a phone or about the
// cost of pose extraction, which is measured separately.
import 'dart:convert';
import 'dart:io';

import 'motion_timing.dart';

Future<void> main(List<String> arguments) async {
  final outAt = arguments.indexOf('--out');
  final report = await timeMotionEngine(rss: () => ProcessInfo.currentRss);
  report['dart'] = Platform.version;
  report['max_rss_mib'] = (ProcessInfo.maxRss / 1048576 * 10).round() / 10;
  final text = const JsonEncoder.withIndent(' ').convert(report);
  if (outAt >= 0) File(arguments[outAt + 1]).writeAsStringSync('$text\n');
  stdout.writeln(text);
}
